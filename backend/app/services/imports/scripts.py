"""Script + audio import: the files Venie keeps in Google Drive, downloaded by an admin and uploaded as they are.

- Script workbook (.xlsx, Google Sheets > Download > Microsoft Excel), one per dialogue, named after it (D00001).
  One tab per language, "FIL-D00001": Segment # (FIL-D00001-S01), Language (ENG/LOTE), Audio Transcript, Model
  Answer. S00 is the English introduction; S01.. are the segments, ENG = English speaker (EN>LOTE).
- Audio (.zip of the Drive language folder, or the .mp3 files): FIL-D00001-S00.mp3 .. S14.mp3. The .json waveform
  peaks next to them are ignored; the waveform is drawn from the audio.
- Optional: the "CCL Dialogue Master File" (.xlsx or .csv) for title, topic (Domain), description and difficulty.

Each segment's Meaning Units are split by the AI from the transcript and the model answer (a background job) and
wait for a teacher's review; the dialogue cannot be published before that. Re-importing updates in place: audio is
reprocessed only when the file changed, and meaning units are re-split only when the text changed.
"""
import csv
import hashlib
import io
import re
import zipfile
from collections import OrderedDict
from dataclasses import dataclass, field

from sqlalchemy import select
from sqlalchemy.orm import Session

from ...models import ContentStatus, Dialogue, Difficulty, Direction, Segment, Topic
from ...settings import ccl_config, get_settings, scoring_config
from ..languages import english, get_or_create_pair, lotes_by_code
from ..storage import get_storage
from .common import Report

AUDIO_EXT = (".mp3", ".m4a", ".wav")
SEGMENT_ID = re.compile(r"^([A-Za-z]{3})-(D\d{5})-S(\d{2})$")
AUDIO_NAME = re.compile(r"(?:^|/)([A-Za-z]{3})-(D\d{5})-S(\d{2})\.(mp3|m4a|wav)$")
MAX_ZIP_ENTRIES = 20_000


class ScriptFileError(ValueError):
    pass


def cfg() -> dict:
    return ccl_config().get("script_import", {})


def max_upload_bytes() -> int:
    return int(cfg().get("max_upload_mb", 100)) * 1024 * 1024


@dataclass
class ScriptSeg:
    number: int
    direction: Direction
    transcript: str
    model_answer: str
    audio: str = ""  # name of the audio file in the upload


@dataclass
class ScriptDlg:
    drive_id: str          # D00001
    key: str               # d00001-fil
    file_name: str
    title: str = ""
    topic: str = ""
    difficulty: Difficulty | None = None
    description: str = ""
    intro_text: str = ""
    intro_audio: str = ""
    segments: dict[int, ScriptSeg] = field(default_factory=OrderedDict)


# ------------------------------------------------------------------ reading the files

def _norm(v) -> str:
    return "" if v is None else str(v).strip()


def _sheets(data: bytes) -> dict[str, list[list[str]]]:
    from openpyxl import load_workbook

    try:
        wb = load_workbook(io.BytesIO(data), read_only=True, data_only=True)
    except Exception as e:  # noqa: BLE001 - openpyxl raises many types for a bad file
        raise ScriptFileError("is not an Excel workbook (.xlsx)") from e
    try:
        return {ws.title: [[_norm(c) for c in row] for row in ws.iter_rows(values_only=True)] for ws in wb.worksheets}
    finally:
        wb.close()


def _table(rows: list[list[str]]) -> list[dict]:
    """First non-empty row is the header; returns dicts keyed by lowercase header."""
    rows = [r for r in rows if any(r)]
    if not rows:
        return []
    header = [h.lower() for h in rows[0]]
    return [dict(zip(header, r + [""] * (len(header) - len(r)), strict=False)) for r in rows[1:]]


def _is_master(rows: list[dict]) -> bool:
    return bool(rows) and {"id", "title"} <= set(rows[0])


def _master_rows(rows: list[dict]) -> dict[str, dict]:
    return {r["id"].upper(): r for r in rows if re.fullmatch(r"D\d{5}", (r.get("id") or "").upper())}


def read_upload(files: list[tuple[str, bytes]], lang: str, report: Report):
    """Sort the uploaded files into script tabs, master metadata and audio. Returns (scripts, master, audio) where
    scripts is [(file name, drive id, table rows)], master {D00001: row} and audio {(drive id, number): (name, bytes)}."""
    lang = lang.upper()
    scripts, master, audio = [], {}, {}
    max_audio = get_settings().media_download_max_mb * 1024 * 1024

    def add_audio(name: str, data: bytes) -> None:
        m = AUDIO_NAME.search(name)
        if not m:
            return
        if m.group(1).upper() != lang:
            return  # another language's audio in the same zip
        if len(data) > max_audio:
            report.error(None, name, f"Audio file is larger than {max_audio // (1024 * 1024)} MB")
            return
        k = (m.group(2).upper(), int(m.group(3)))
        if k in audio:
            report.warn(None, name, f"Uploaded twice; using {audio[k][0]}")
            return
        audio[k] = (name.rsplit("/", 1)[-1], data)

    for name, data in files:
        low = name.lower()
        if low.endswith(".xlsx"):
            try:
                sheets = _sheets(data)
            except ScriptFileError as e:
                report.error(None, name, f"File {e}")
                continue
            tabs = {t.upper(): t for t in sheets}
            found = False
            for upper, title in tabs.items():
                m = re.fullmatch(rf"{lang}-(D\d{{5}})", upper)
                if m:
                    scripts.append((name, m.group(1), _table(sheets[title])))
                    found = True
            if not found:
                table = next((_table(r) for r in sheets.values() if _is_master(_table(r))), None)
                if table:
                    master.update(_master_rows(table))
                elif any(re.fullmatch(r"[A-Z]{3}-D\d{5}", t) for t in tabs):
                    report.error(None, name, f"No {lang} tab in this script (tabs: {', '.join(sheets)})")
                else:
                    report.error(None, name, "Not a dialogue script or the CCL Dialogue Master File")
        elif low.endswith(".csv"):
            try:
                table = list(csv.DictReader(io.StringIO(data.decode("utf-8-sig"))))
                table = [{(k or "").strip().lower(): (v or "").strip() for k, v in r.items()} for r in table]
            except (UnicodeDecodeError, csv.Error):
                table = []
            if _is_master(table):
                master.update(_master_rows(table))
            else:
                report.error(None, name, "A .csv must be the CCL Dialogue Master File (columns ID, Title, ...). "
                                         "Upload scripts as .xlsx")
        elif low.endswith(".zip"):
            try:
                with zipfile.ZipFile(io.BytesIO(data)) as z:
                    entries = z.infolist()
                    if len(entries) > MAX_ZIP_ENTRIES:
                        report.error(None, name, "Too many files in this zip")
                        continue
                    for info in entries:
                        if info.is_dir() or not AUDIO_NAME.search(info.filename):
                            continue
                        if info.file_size > max_audio:
                            report.error(None, info.filename,
                                         f"Audio file is larger than {max_audio // (1024 * 1024)} MB")
                        else:
                            add_audio(info.filename, z.read(info))
            except zipfile.BadZipFile:
                report.error(None, name, "File is not a valid .zip")
        elif low.endswith(AUDIO_EXT):
            add_audio(name, data)
            if not AUDIO_NAME.search(name):
                report.warn(None, name, "Audio name is not like FIL-D00001-S01.mp3; ignored")
        else:
            report.warn(None, name, "Ignored: upload .xlsx scripts, .zip or .mp3 audio and the master file")
    return scripts, master, audio


# ------------------------------------------------------------------ validation (dry run)

def find_existing(db: Session, drive_id: str, lote_code: str) -> Dialogue | None:
    """The dialogue an earlier import made for this script: key d00001-fil, or fil-d00001[-slug] from the first
    hand-made test import."""
    did = drive_id.lower()
    return db.scalar(select(Dialogue).where(
        (Dialogue.key == f"{did}-{lote_code}") | (Dialogue.key == f"{lote_code}-{did}")
        | Dialogue.key.like(f"{lote_code}-{did}-%")).order_by(Dialogue.created_at).limit(1))


def _text_changes(dialogue: Dialogue, d: "ScriptDlg") -> bool:
    """Would this import send any of the dialogue's segments back to the AI?"""
    current = {s.segment_number: s for s in dialogue.segments}
    return any(n not in current or current[n].transcript != s.transcript or current[n].model_answer != s.model_answer
               for n, s in d.segments.items())


def parse(db: Session, files: list[tuple[str, bytes]], lang: str) -> tuple[Report, list[ScriptDlg], dict]:
    report = Report()
    lang = (lang or "").upper()
    codes = {k.upper(): v for k, v in (cfg().get("language_codes") or {}).items()}
    lotes = lotes_by_code(db)
    lote_code = codes.get(lang)
    if not lote_code or lote_code not in lotes:
        report.error(None, "language", f"Language {lang or '(none)'} is not set up for import "
                                       f"(available: {', '.join(c for c, v in codes.items() if v in lotes)})")
        return report, [], {}

    scripts, master, audio = read_upload(files, lang, report)
    if not scripts:
        report.error(None, "", "No script workbook (.xlsx with a " + lang + "-D00001 tab) was uploaded")
    difficulties = {k.lower(): Difficulty(v) for k, v in (cfg().get("difficulty") or {}).items()}
    topics = {t.name.lower() for t in db.scalars(select(Topic))}
    existing = {did: find_existing(db, did, lote_code) for _, did, _ in scripts}

    dialogues: dict[str, ScriptDlg] = OrderedDict()
    used_audio = set()
    for name, did, rows in scripts:
        found = existing.get(did)
        key = found.key if found else f"{did.lower()}-{lote_code}"
        if key in dialogues:
            report.error(None, name, f"{did} was uploaded twice")
            continue
        d = ScriptDlg(drive_id=did, key=key, file_name=name)
        if rows and not {"segment #", "language", "audio transcript"} <= set(rows[0]):
            report.error(None, name, f"Tab {lang}-{did} needs the columns Segment #, Language, Audio Transcript, "
                                     "Model Answer")
            continue
        for i, r in enumerate(rows, start=2):
            sid = r.get("segment #", "")
            if not sid:
                continue
            m = SEGMENT_ID.match(sid)
            if not m or m.group(1).upper() != lang or m.group(2).upper() != did:
                report.error(i, f"{name} Segment #", f"'{sid}' is not a {lang}-{did}-S00 style id")
                continue
            number = int(m.group(3))
            text, answer = r.get("audio transcript", ""), r.get("model answer", "")
            side = r.get("language", "").upper()
            if number == 0:
                d.intro_text = text
                continue
            if side not in ("ENG", "LOTE"):
                report.error(i, f"{name} Language", f"{sid}: Language must be ENG or LOTE, not '{side}'")
                continue
            if not text:
                report.error(i, f"{name} Audio Transcript", f"{sid}: the transcript is empty")
                continue
            if number in d.segments:
                report.error(i, f"{name} Segment #", f"{sid} appears twice")
                continue
            if not answer:
                report.warn(i, f"{name} Model Answer", f"{sid}: no model answer; the AI will write the references")
            d.segments[number] = ScriptSeg(number, Direction.EN_TO_LOTE if side == "ENG" else Direction.LOTE_TO_EN,
                                           text, answer)
        if not d.segments:
            report.error(None, name, f"{lang}-{did} has no segments")
            continue
        numbers = sorted(d.segments)
        if numbers != list(range(1, len(numbers) + 1)):
            report.error(None, name, f"{did}: segments are not S01..S{len(numbers):02d} ({numbers})")
        for n, seg in d.segments.items():
            if (did, n) in audio:
                seg.audio = audio[(did, n)][0]
                used_audio.add((did, n))
            else:
                report.error(None, name, f"No audio for {lang}-{did}-S{n:02d}")
        if (did, 0) in audio:
            d.intro_audio = audio[(did, 0)][0]
            used_audio.add((did, 0))
        elif d.intro_text:
            report.warn(None, name, f"No introduction audio ({lang}-{did}-S00); the dialogue starts at Segment 1")

        meta = master.get(did)
        if meta:
            d.title, d.topic, d.description = meta.get("title", ""), meta.get("domain", ""), meta.get("description", "")
            diff = meta.get("difficulty", "")
            d.difficulty = difficulties.get(diff.lower()) if diff else None
            if diff and not d.difficulty:
                report.error(None, "Master File", f"{did}: unknown difficulty '{diff}' (add it to ccl.yaml "
                                                  "script_import.difficulty)")
            if not d.title:
                report.error(None, "Master File", f"{did}: the Title is empty")
            if d.topic and d.topic.lower() not in topics:
                report.warn(None, "Master File", f"New topic '{d.topic}' will be created")
                topics.add(d.topic.lower())
        elif not found:
            report.error(None, name, f"{did} is new: also upload the CCL Dialogue Master File for its title, topic "
                                     "and difficulty")
        if found and found.status == ContentStatus.PUBLISHED and _text_changes(found, d):
            report.warn(None, name, f"{did} ({found.key}) is published and its script changed: it goes back to Draft "
                                    "until a teacher approves the new meaning units")
        dialogues[key] = d

    for (did, n) in sorted(set(audio) - used_audio):
        report.warn(None, audio[(did, n)][0], "Audio without a matching script segment; ignored")

    report.summary = {
        "dialogues": len(dialogues),
        "new_dialogues": len([d for d in dialogues.values() if not existing.get(d.drive_id)]),
        "updated_dialogues": len([d for d in dialogues.values() if existing.get(d.drive_id)]),
        "segments": sum(len(d.segments) for d in dialogues.values()),
        "audio_files": len(used_audio),
    }
    return report, list(dialogues.values()), {k: v[1] for k, v in audio.items()}


# ------------------------------------------------------------------ commit

def _store_audio(data: bytes, name: str) -> str:
    """Content-addressed, so re-importing the same file keeps the same link and the audio is not reprocessed."""
    from ..media_ingest import STORAGE_PREFIX

    ext = name.rsplit(".", 1)[-1].lower()
    key = f"uploads/audio/{hashlib.sha256(data).hexdigest()}.{ext}"
    storage = get_storage()
    if not storage.exists(key):
        storage.put(key, data, "audio/mpeg" if ext == "mp3" else f"audio/{ext}")
    return STORAGE_PREFIX + key


def _set(obj, changes: list, **values) -> None:
    for k, v in values.items():
        if getattr(obj, k) != v:
            setattr(obj, k, v)
            changes.append(k)


def commit(db: Session, lang: str, dialogues: list[ScriptDlg], audio: dict, created_by=None) -> dict:
    from .. import mu_split

    en = english(db)
    lote = lotes_by_code(db)[{k.upper(): v for k, v in cfg()["language_codes"].items()}[lang.upper()]]
    pair = get_or_create_pair(db, en, lote)
    topics = {t.name.lower(): t for t in db.scalars(select(Topic))}
    sc = scoring_config()
    counts = {"dialogues_created": 0, "dialogues_updated": 0, "segments_created": 0, "segments_updated": 0,
              "segments_deactivated": 0, "segments_sent_to_ai": 0}
    media_ids, intro_ids = [], []

    for d in dialogues:
        topic = None
        if d.topic:
            topic = topics.get(d.topic.lower())
            if not topic:
                topic = Topic(name=d.topic[:Topic.__table__.c.name.type.length], sort_order=len(topics))
                db.add(topic)
                db.flush()
                topics[d.topic.lower()] = topic
        dialogue = db.scalar(select(Dialogue).where(Dialogue.key == d.key))
        changes: list[str] = []
        if dialogue and dialogue.status == ContentStatus.PUBLISHED and _text_changes(dialogue, d):
            dialogue.status = ContentStatus.DRAFT  # its new meaning units must be reviewed before students see it
            counts["dialogues_unpublished"] = counts.get("dialogues_unpublished", 0) + 1
        is_new = dialogue is None
        if is_new:
            dialogue = Dialogue(key=d.key, title=d.title[:200], language_pair_id=pair.id, status=ContentStatus.DRAFT,
                                maximum_score=sc["dialogue_max"], passing_score=sc["pass_min_per_dialogue"],
                                created_by=created_by, difficulty=d.difficulty or Difficulty.INTERMEDIATE,
                                topic_id=topic.id if topic else None, description=d.description)
            db.add(dialogue)
            db.flush()
            counts["dialogues_created"] += 1
        elif d.title:  # master file given: it is the source of the details
            _set(dialogue, changes, title=d.title[:200], description=d.description)
            if topic:
                _set(dialogue, changes, topic_id=topic.id)
            if d.difficulty:
                _set(dialogue, changes, difficulty=d.difficulty)

        if d.intro_audio:
            url = _store_audio(audio[(d.drive_id, 0)], d.intro_audio)
            if dialogue.intro_source_url != url:
                dialogue.intro_source_url, dialogue.intro_audio_hash = url, ""
                changes.append("intro")
            if "intro" in changes or dialogue.intro_media_status != "ready":
                dialogue.intro_media_status, dialogue.intro_media_error = "pending", ""
                db.flush()
                intro_ids.append(str(dialogue.id))

        existing = {s.segment_number: s for s in dialogue.segments}
        for s in d.segments.values():
            src, tgt = (en, lote) if s.direction == Direction.EN_TO_LOTE else (lote, en)
            url = _store_audio(audio[(d.drive_id, s.number)], s.audio)
            seg = existing.get(s.number)
            seg_changes: list[str] = []
            if not seg:
                seg = Segment(dialogue_id=dialogue.id, segment_number=s.number, source_language_id=src.id,
                              target_language_id=tgt.id, source_audio_url=url, mu_status="ai_pending")
                db.add(seg)
                dialogue.segments.append(seg)
                counts["segments_created"] += 1
                seg_changes.append("new")
            _set(seg, seg_changes, source_language_id=src.id, target_language_id=tgt.id, active=True,
                 word_count=len(s.transcript.split()))
            text_changed = seg.transcript != s.transcript or seg.model_answer != s.model_answer
            _set(seg, seg_changes, transcript=s.transcript, model_answer=s.model_answer)
            if seg.source_audio_url != url:
                seg.source_audio_url, seg.source_audio_hash = url, ""
                seg_changes.append("audio")
            if "audio" in seg_changes or seg.media_status != "ready":
                seg.media_status = "pending"
            db.flush()
            if seg.media_status == "pending":
                media_ids.append(str(seg.id))
            if "new" in seg_changes or text_changed or not any(m.active for m in seg.meaning_units):
                mu_split.enqueue_split(db, seg)
                counts["segments_sent_to_ai"] += 1
            if seg_changes and "new" not in seg_changes:
                counts["segments_updated"] += 1
            if seg_changes:
                changes.append("segments")
        for number, seg in existing.items():
            if number not in d.segments and seg.active:
                seg.active = False
                counts["segments_deactivated"] += 1
                changes.append("segments")
        if not is_new and changes:
            counts["dialogues_updated"] += 1
            dialogue.version += 1
    db.commit()
    counts["media_segment_ids"] = media_ids
    counts["intro_dialogue_ids"] = intro_ids
    return counts
