"""Import media ingest (background job per segment): download the audio from its CSV URL, package it as encrypted
HLS, store the package and a waveform image in object storage, and report progress on the ImportJob."""
import hashlib
import logging
import shutil
import uuid
from pathlib import Path

import httpx
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..db import SessionLocal
from ..jobs import enqueue, handler, on_failure
from ..models import Dialogue, ImportJob, ImportStatus, Segment
from ..settings import get_settings
from . import media_pipeline
from .storage import get_storage

log = logging.getLogger("media_ingest")
JOB_KIND = "ingest_segment_media"
INTRO_JOB_KIND = "ingest_dialogue_intro"
INTRO_WAVEFORM_JOB_KIND = "draw_intro_waveform"
STORAGE_PREFIX = "storage:"
CONTENT_TYPES = {".m3u8": "application/vnd.apple.mpegurl", ".ts": "video/mp2t", ".key": "application/octet-stream"}


class DownloadError(RuntimeError):
    pass


def download(url: str, dest: Path) -> str:
    """Stream a URL to dest with a size cap. Returns the sha256 of the content. A "storage:<key>" URL is a file an
    admin uploaded (script import), read from object storage."""
    if url.startswith(STORAGE_PREFIX):
        data = get_storage().get(url[len(STORAGE_PREFIX):])
        if not data:
            raise DownloadError(f"Uploaded file {url[len(STORAGE_PREFIX):]} is missing from storage")
        dest.write_bytes(data)
        return hashlib.sha256(data).hexdigest()
    max_bytes = get_settings().media_download_max_mb * 1024 * 1024
    digest, size = hashlib.sha256(), 0
    with httpx.stream("GET", url, follow_redirects=True, timeout=60) as r:
        if r.status_code >= 400:
            raise DownloadError(f"GET {url} returned HTTP {r.status_code}")
        with dest.open("wb") as f:
            for chunk in r.iter_bytes(64 * 1024):
                size += len(chunk)
                if size > max_bytes:
                    raise DownloadError(f"File is larger than {max_bytes // (1024 * 1024)} MB")
                digest.update(chunk)
                f.write(chunk)
    if size == 0:
        raise DownloadError("Downloaded file is empty")
    return digest.hexdigest()


def enqueue_for_import(db: Session, job: ImportJob, segment_ids: list[str], intro_dialogue_ids: list[str] = ()) -> None:
    for sid in segment_ids:
        enqueue(db, JOB_KIND, {"segment_id": sid, "import_job_id": str(job.id)})
    for did in intro_dialogue_ids:
        enqueue(db, INTRO_JOB_KIND, {"dialogue_id": did, "import_job_id": str(job.id)})
    total = len(segment_ids) + len(intro_dialogue_ids)
    job.progress = {"media_total": total, "media_done": 0, "media_failed": 0, "failures": []}
    job.status = ImportStatus.PROCESSING_MEDIA if total else ImportStatus.COMPLETED


def _report(import_job_id: str | None, ok: bool, segment_label: str = "", error: str = "") -> None:
    if not import_job_id:
        return
    with SessionLocal() as db:
        job = db.scalar(select(ImportJob).where(ImportJob.id == uuid.UUID(import_job_id)).with_for_update())
        if not job:
            return
        p = dict(job.progress or {})
        p["media_done" if ok else "media_failed"] = p.get("media_done" if ok else "media_failed", 0) + 1
        if not ok:
            p["failures"] = [*p.get("failures", []), {"segment": segment_label, "error": error[:300]}][:100]
        job.progress = p
        if p.get("media_done", 0) + p.get("media_failed", 0) >= p.get("media_total", 0):
            job.status = ImportStatus.COMPLETED_WITH_ERRORS if p.get("media_failed") else ImportStatus.COMPLETED
            if p.get("media_failed"):
                job.error = (f"{p['media_failed']} segment(s) failed audio processing; see the reasons below. Those "
                             "dialogues cannot be published until their audio is processed.")
        db.commit()


def _label(seg: Segment) -> str:
    return f"{seg.dialogue.key} segment {seg.segment_number}"


@handler(JOB_KIND)
def ingest_segment(payload: dict) -> None:
    settings = get_settings()
    storage = get_storage()
    with SessionLocal() as db:
        seg = db.get(Segment, uuid.UUID(payload["segment_id"]))
        if not seg:
            return
        seg.media_status, seg.media_error = "processing", ""
        db.commit()
        work = settings.scratch_dir / f"ingest-{seg.id.hex[:12]}-{uuid.uuid4().hex[:6]}"
        work.mkdir(parents=True, exist_ok=True)
        try:
            src = work / "source"
            audio_hash = download(seg.source_audio_url, src)
            unchanged = audio_hash == seg.source_audio_hash and seg.audio_file and storage.exists(
                f"{seg.audio_file}/index.m3u8")
            if not unchanged:
                prefix = f"media/{seg.id}/{audio_hash[:12]}"
                out = work / "hls"
                duration = media_pipeline.package_hls(src, out)
                for f in sorted(out.iterdir()):
                    storage.put(f"{prefix}/{f.name}", f.read_bytes(), CONTENT_TYPES.get(f.suffix))
                old = seg.audio_file
                seg.audio_file, seg.source_audio_hash, seg.duration_seconds = prefix, audio_hash, duration
                if old and old != prefix:
                    storage.delete_prefix(old)

            # Waveform: the image from the CSV when given, else drawn from the audio.
            png = work / "waveform.png"
            if seg.waveform_source_url:
                download(seg.waveform_source_url, png)
            else:
                media_pipeline.waveform_png(src, png)
            waveform_key = f"waveforms/{seg.id}.png"
            storage.put(waveform_key, png.read_bytes(), "image/png")
            seg.waveform_image = waveform_key
            seg.media_status = "ready"
            dialogue = seg.dialogue
            dialogue.estimated_duration = int(sum(s.duration_seconds or 0 for s in dialogue.segments if s.active))
            db.commit()
            label = _label(seg)
        finally:
            shutil.rmtree(work, ignore_errors=True)
    log.info("media ready: %s", label)
    _report(payload.get("import_job_id"), ok=True)


@on_failure(JOB_KIND)
def ingest_failed(payload: dict, error: str) -> None:
    with SessionLocal() as db:
        seg = db.get(Segment, uuid.UUID(payload["segment_id"]))
        if not seg:
            return
        seg.media_status, seg.media_error = "failed", error.splitlines()[0][:500]
        label = _label(seg)
        db.commit()
    _report(payload.get("import_job_id"), ok=False, segment_label=label, error=error.splitlines()[0])


# ------------------------------------------------------------------ dialogue introduction

def enqueue_intro(db: Session, dialogue: Dialogue) -> None:
    """(Re)process a dialogue's introduction audio in the background, or clear it when the URL was removed."""
    if not dialogue.intro_source_url:
        clear_intro(dialogue)
        return
    dialogue.intro_media_status, dialogue.intro_media_error = "pending", ""
    enqueue(db, INTRO_JOB_KIND, {"dialogue_id": str(dialogue.id)})


def clear_intro(dialogue: Dialogue) -> None:
    """The introduction was removed: forget it and delete its stored audio."""
    old = dialogue.intro_audio_file
    dialogue.intro_audio_file = dialogue.intro_audio_hash = dialogue.intro_media_error = ""
    dialogue.intro_media_status, dialogue.intro_duration_seconds = "", None
    if old:
        get_storage().delete_prefix(old)
    if dialogue.intro_waveform_image:
        get_storage().delete(dialogue.intro_waveform_image)
        dialogue.intro_waveform_image = ""


@handler(INTRO_JOB_KIND)
def ingest_intro(payload: dict) -> None:
    """Same protected HLS package as a segment, without the end chime (the segment that follows has its own)."""
    settings = get_settings()
    storage = get_storage()
    with SessionLocal() as db:
        d = db.get(Dialogue, uuid.UUID(payload["dialogue_id"]))
        if not d or not d.intro_source_url:
            _report(payload.get("import_job_id"), ok=True)
            return
        d.intro_media_status, d.intro_media_error = "processing", ""
        db.commit()
        work = settings.scratch_dir / f"intro-{d.id.hex[:12]}-{uuid.uuid4().hex[:6]}"
        work.mkdir(parents=True, exist_ok=True)
        source_url = d.intro_source_url
        try:
            src = work / "source"
            audio_hash = download(source_url, src)
            if not (audio_hash == d.intro_audio_hash and d.intro_audio_file
                    and storage.exists(f"{d.intro_audio_file}/index.m3u8")):
                prefix = f"media/intro/{d.id}/{audio_hash[:12]}"
                out = work / "hls"
                duration = media_pipeline.package_hls(src, out, append_chime=False)
                for f in sorted(out.iterdir()):
                    storage.put(f"{prefix}/{f.name}", f.read_bytes(), CONTENT_TYPES.get(f.suffix))
                db.refresh(d)
                if d.intro_source_url != source_url:
                    # The admin changed or removed the intro while this ran: drop this result (a newer job, if any,
                    # does the new one).
                    if prefix != d.intro_audio_file:
                        storage.delete_prefix(prefix)
                    _report(payload.get("import_job_id"), ok=True)
                    return
                old = d.intro_audio_file
                d.intro_audio_file, d.intro_audio_hash, d.intro_duration_seconds = prefix, audio_hash, duration
                if old and old != prefix:
                    storage.delete_prefix(old)
            _save_intro_waveform(d, src, work)
            d.intro_media_status = "ready"
            db.commit()
        finally:
            shutil.rmtree(work, ignore_errors=True)
    _report(payload.get("import_job_id"), ok=True)


def _save_intro_waveform(d: Dialogue, src: Path, work: Path) -> None:
    png = work / "waveform.png"
    media_pipeline.waveform_png(src, png)
    key = f"waveforms/intro-{d.id}.png"
    get_storage().put(key, png.read_bytes(), "image/png")
    d.intro_waveform_image = key


@handler(INTRO_WAVEFORM_JOB_KIND)
def draw_intro_waveform(payload: dict) -> None:
    """Introductions packaged before their waveform was shown (queued once by migration b8e2d5f1c947): draw it from the
    stored HLS package. The introduction stays playable throughout, and if this fails the player shows a flat line."""
    storage = get_storage()
    with SessionLocal() as db:
        d = db.get(Dialogue, uuid.UUID(payload["dialogue_id"]))
        if not d or d.intro_media_status != "ready" or d.intro_waveform_image:
            return
        base = d.intro_audio_file
        work = get_settings().scratch_dir / f"introwave-{d.id.hex[:12]}-{uuid.uuid4().hex[:6]}"
        work.mkdir(parents=True, exist_ok=True)
        try:
            playlist = (storage.get(f"{base}/index.m3u8") or b"").decode("utf-8")
            files = [line for line in playlist.splitlines() if line and not line.startswith("#")]
            if not files:
                raise RuntimeError(f"No audio package at {base}")
            for name in ["enc.key", *files]:
                (work / name).write_bytes(storage.get(f"{base}/{name}") or b"")
            (work / "index.m3u8").write_text(playlist.replace(media_pipeline.KEY_URI_PLACEHOLDER, "enc.key"), encoding="utf-8")
            wav = work / "intro.wav"
            media_pipeline.run_ffmpeg(["-allowed_extensions", "ALL", "-i", str(work / "index.m3u8"), "-ac", "1", str(wav)])
            _save_intro_waveform(d, wav, work)
            db.commit()
        finally:
            shutil.rmtree(work, ignore_errors=True)


@on_failure(INTRO_JOB_KIND)
def ingest_intro_failed(payload: dict, error: str) -> None:
    with SessionLocal() as db:
        d = db.get(Dialogue, uuid.UUID(payload["dialogue_id"]))
        if not d:
            return
        d.intro_media_status, d.intro_media_error = "failed", error.splitlines()[0][:500]
        label = f"{d.title}: introduction"
        db.commit()
    _report(payload.get("import_job_id"), ok=False, segment_label=label, error=error.splitlines()[0])
