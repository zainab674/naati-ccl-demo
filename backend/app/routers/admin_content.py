"""Admin content management: dialogues (segments, meaning units) and mock tests. Courses: admin_courses.py."""
import logging
import re
import uuid
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import Response
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from ..db import get_db
from ..deps import CurrentUser, require_admin
from ..jobs import enqueue
from ..models import (ContentStatus, Dialogue, DialogueAttempt, Difficulty, LanguagePair, MeaningUnit, MockTest,
                      MockTestAttempt, Segment, Topic)
from ..services import languages, media_ingest
from ..services.imports.common import valid_url
from ..services.mock_tests import ensure_mock_tests
from ..services.plan_access import set_plan_keys
from ..services.storage import delete_after_commit, get_storage
from ..settings import scoring_config

log = logging.getLogger("admin_content")
router = APIRouter(prefix="/api/admin", tags=["admin"], dependencies=[Depends(require_admin)])


def _get(db: Session, model, obj_id: uuid.UUID):
    obj = db.get(model, obj_id)
    if not obj:
        raise HTTPException(404, f"{model.__name__} not found")
    return obj


# ------------------------------------------------------------------ topics

@router.get("/topics")
def topics(db: Session = Depends(get_db)):
    return [{"id": str(t.id), "name": t.name} for t in db.scalars(select(Topic).order_by(Topic.sort_order, Topic.name))]


# ------------------------------------------------------------------ dialogues

def publish_problems(d: Dialogue, approving: bool = False) -> list[str]:
    """approving: the AI drafts are about to be approved, so a draft is only a problem when it is empty."""
    problems = []
    active = [s for s in d.segments if s.active]
    if not active:
        problems.append("The dialogue has no active segments.")
    for s in active:
        if s.media_status != "ready":
            problems.append(f"Segment {s.segment_number}: audio is {s.media_status}.")
        if s.mu_status == "ai_pending":
            problems.append(f"Segment {s.segment_number}: the AI is still splitting the meaning units.")
        elif s.mu_status == "ai_draft" and not approving:
            problems.append(f"Segment {s.segment_number}: meaning units need a teacher's review.")
        elif s.mu_status == "ai_failed":
            problems.append(f"Segment {s.segment_number}: the AI could not split the meaning units; retry or add them.")
        elif not any(m.active for m in s.meaning_units):
            problems.append(f"Segment {s.segment_number}: no active meaning units.")
    if d.intro_source_url and d.intro_media_status != "ready":
        problems.append(f"Introduction: audio is {d.intro_media_status or 'pending'}.")
    return problems


def dialogue_summary(d: Dialogue) -> dict:
    active = [s for s in d.segments if s.active]
    return {
        "id": str(d.id), "key": d.key, "title": d.title, "topic": d.topic.name if d.topic else None,
        "topic_id": str(d.topic_id) if d.topic_id else None, "difficulty": d.difficulty.value,
        "status": d.status.value, "is_free": d.is_free, "plan_keys": d.plan_keys or [], "version": d.version,
        "language_pair": d.language_pair.display_name, "language": d.language_pair.lote.code,
        "language_name": d.language_pair.lote.name, "segments": len(active),
        "meaning_units": sum(1 for s in active for m in s.meaning_units if m.active),
        "media_ready": sum(1 for s in active if s.media_status == "ready"),
        "media_failed": sum(1 for s in active if s.media_status == "failed"),
        "mu_to_review": sum(1 for s in active if s.mu_status != "reviewed"),
        "estimated_duration": d.estimated_duration, "updated_at": d.updated_at.isoformat(),
    }


@router.get("/dialogues")
def list_dialogues(q: str = "", status: ContentStatus | Literal[""] = "", language: str = "",
                   page: int = Query(default=1, ge=1), page_size: int = Query(default=50, ge=1, le=100),
                   db: Session = Depends(get_db)):
    """One page of dialogues; the library has hundreds."""
    query = select(Dialogue)
    if language:
        query = query.where(Dialogue.language_pair_id == _pair(db, language).id)
    if status:
        query = query.where(Dialogue.status == status)
    if q:
        like = f"%{q.lower()}%"
        query = query.where(func.lower(Dialogue.title).like(like) | func.lower(Dialogue.key).like(like))
    total = db.scalar(select(func.count()).select_from(query.with_only_columns(Dialogue.id).subquery())) or 0
    # Load segments and meaning units in two queries, not one per dialogue and segment.
    rows = db.scalars(query.options(selectinload(Dialogue.segments).selectinload(Segment.meaning_units))
                      .order_by(Dialogue.sort_order, Dialogue.title, Dialogue.id)
                      .offset((page - 1) * page_size).limit(page_size))
    return {"items": [dialogue_summary(d) for d in rows], "total": total, "page": page, "page_size": page_size}


@router.get("/dialogues/{dialogue_id}")
def get_dialogue(dialogue_id: uuid.UUID, db: Session = Depends(get_db)):
    d = _get(db, Dialogue, dialogue_id)
    return {
        **dialogue_summary(d), "description": d.description, "instructions": d.instructions,
        "maximum_score": d.maximum_score, "passing_score": d.passing_score, "sort_order": d.sort_order,
        "publish_problems": publish_problems(d),
        "intro_audio_url": d.intro_source_url, "intro_media_status": d.intro_media_status,
        "intro_media_error": d.intro_media_error, "intro_duration_seconds": d.intro_duration_seconds,
        "segments": [{
            "id": str(s.id), "segment_number": s.segment_number, "direction": s.direction.value,
            "source_language": s.source_language.name, "target_language": s.target_language.name,
            "speaker_label": s.speaker_label, "speaker_role": s.speaker_role, "transcript": s.transcript,
            "model_answer": s.model_answer, "mu_status": s.mu_status, "mu_error": s.mu_error,
            "active": s.active, "media_status": s.media_status, "media_error": s.media_error,
            "duration_seconds": s.duration_seconds, "source_audio_url": s.source_audio_url,
            "has_waveform": bool(s.waveform_image),
            "meaning_units": [{"id": str(m.id), "meaning_unit_number": m.meaning_unit_number, "meaning": m.meaning,
                               "reference_interpretation": m.reference_interpretation, "weight": m.weight,
                               "active": m.active} for m in s.meaning_units],
        } for s in d.segments],
    }


class DialogueIn(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=200)
    description: str | None = None
    instructions: str | None = None
    topic_id: uuid.UUID | None = None
    difficulty: Difficulty | None = None
    status: ContentStatus | None = None
    is_free: bool | None = None
    plan_keys: list[str] | None = None  # plans that unlock it when not free; [] = any paid plan
    maximum_score: float | None = Field(default=None, gt=0)
    passing_score: float | None = Field(default=None, ge=0)
    sort_order: int | None = None
    # Introduction audio played before Segment 1: a direct link to an audio file; "" removes it.
    intro_audio_url: str | None = Field(default=None, max_length=1000)


@router.patch("/dialogues/{dialogue_id}")
def update_dialogue(dialogue_id: uuid.UUID, body: DialogueIn, db: Session = Depends(get_db)):
    d = _get(db, Dialogue, dialogue_id)
    if body.status == ContentStatus.PUBLISHED and d.status != ContentStatus.PUBLISHED:
        problems = publish_problems(d)
        if problems:
            raise HTTPException(400, "Cannot publish yet: " + " ".join(problems))
    for field in body.model_fields_set - {"intro_audio_url", "plan_keys"}:
        setattr(d, field, getattr(body, field))
    if "plan_keys" in body.model_fields_set:
        set_plan_keys(db, d, body.plan_keys)
    if "intro_audio_url" in body.model_fields_set:
        url = (body.intro_audio_url or "").strip()
        if url and not valid_url(url) and url != d.intro_source_url:  # an uploaded (storage:) intro stays as is
            raise HTTPException(400, "The introduction audio must be a full http(s) link to an audio file")
        # Re-run only for a new link or one that failed: a save while it is queued or running would start a second
        # job packaging into the same folder.
        if url != d.intro_source_url or (url and d.intro_media_status not in ("ready", "pending", "processing")):
            d.intro_source_url, d.intro_audio_hash = url, ""
            media_ingest.enqueue_intro(db, d)
    if body.status == ContentStatus.PUBLISHED:
        ensure_mock_tests(db, {d.language_pair_id})
    db.commit()
    return get_dialogue(dialogue_id, db)


@router.delete("/dialogues/{dialogue_id}")
def delete_dialogue(dialogue_id: uuid.UUID, db: Session = Depends(get_db)):
    """Deletes a dialogue with its segments, meaning units and audio. Refused once students have attempted
    it: their results point at it, so it can only be hidden (Archived)."""
    d = _get(db, Dialogue, dialogue_id)
    attempts = db.scalar(select(func.count()).select_from(DialogueAttempt).where(DialogueAttempt.dialogue_id == d.id))
    if attempts:
        raise HTTPException(409, f"Students have {attempts} attempt{'s' if attempts != 1 else ''} on this dialogue, "
                                 "so it can't be deleted. Hide it instead.")
    for prefix in [d.intro_audio_file] + [s.audio_file for s in d.segments]:
        if prefix:
            delete_after_commit(d, prefix, prefix=True)
    for key in [d.intro_waveform_image] + [s.waveform_image for s in d.segments]:
        if key:
            delete_after_commit(d, key)
    db.delete(d)
    db.commit()
    return {"ok": True}


class SegmentIn(BaseModel):
    transcript: str | None = None
    model_answer: str | None = None
    speaker_label: str | None = None
    speaker_role: str | None = None
    active: bool | None = None


@router.patch("/segments/{segment_id}")
def update_segment(segment_id: uuid.UUID, body: SegmentIn, db: Session = Depends(get_db)):
    s = _get(db, Segment, segment_id)
    changed = False
    for field in body.model_fields_set:
        value = getattr(body, field)
        if value is not None and getattr(s, field) != value:
            setattr(s, field, value)
            changed = True
    if changed:
        s.word_count = len(s.transcript.split())
        s.dialogue.version += 1
    db.commit()
    return get_dialogue(s.dialogue_id, db)


class MeaningUnitIn(BaseModel):
    id: uuid.UUID | None = None
    meaning_unit_number: int = Field(ge=1)
    meaning: str = Field(min_length=1)
    reference_interpretation: str = ""
    weight: float = Field(default=1, gt=0)
    active: bool = True


def _save_meaning_units(db: Session, s: Segment, body: list[MeaningUnitIn]) -> None:
    """Replace the segment's MU list and mark it reviewed. MUs left out are deactivated, not deleted (attempts
    reference them)."""
    if not any(m.active for m in body):
        raise HTTPException(400, "A segment needs at least one meaning unit")
    numbers = [m.meaning_unit_number for m in body]
    if len(numbers) != len(set(numbers)):
        raise HTTPException(400, "Meaning unit numbers must be unique")
    max_weight = float(scoring_config()["max_meaning_unit_weight"])
    if any(not m.weight <= max_weight for m in body):
        raise HTTPException(400, f"A Meaning Unit weight cannot be above {max_weight:g}")
    existing = {m.id: m for m in s.meaning_units}
    original = {m.id: m.meaning_unit_number for m in s.meaning_units}
    unclaimed_by_number = {m.meaning_unit_number: m for m in s.meaning_units
                           if m.id not in {i.id for i in body if i.id}}
    # Park every current number out of the way so renumbering cannot hit the unique constraint.
    for m in s.meaning_units:
        m.meaning_unit_number += 100_000
    db.flush()
    kept = set()
    for item in body:
        mu = existing.get(item.id) if item.id else unclaimed_by_number.pop(item.meaning_unit_number, None)
        if mu is None:
            mu = MeaningUnit(segment_id=s.id, meaning_unit_number=item.meaning_unit_number, meaning=item.meaning)
            db.add(mu)
            s.meaning_units.append(mu)
        mu.meaning_unit_number, mu.meaning = item.meaning_unit_number, item.meaning
        mu.reference_interpretation, mu.weight, mu.active = item.reference_interpretation, item.weight, item.active
        mu.reference_language_id = s.target_language_id
        kept.add(id(mu))
    s.mu_status, s.mu_error = "reviewed", ""  # a teacher saved them: reviewed
    used = set(numbers)
    for mu in s.meaning_units:
        if id(mu) not in kept:
            mu.active = False
            if original.get(mu.id) not in used:
                mu.meaning_unit_number = original[mu.id]


@router.put("/segments/{segment_id}/meaning-units")
def replace_meaning_units(segment_id: uuid.UUID, body: list[MeaningUnitIn], db: Session = Depends(get_db)):
    """Save (and so approve) the whole MU list of one segment."""
    s = _get(db, Segment, segment_id)
    _save_meaning_units(db, s, body)
    s.dialogue.version += 1
    db.commit()
    return get_dialogue(s.dialogue_id, db)


class SegmentUnitsIn(BaseModel):
    segment_id: uuid.UUID
    meaning_units: list[MeaningUnitIn]


class DialogueUnitsIn(BaseModel):
    version: int  # the version the editor was showing: a save never overwrites someone else's newer changes
    segments: list[SegmentUnitsIn] = Field(min_length=1)


@router.put("/dialogues/{dialogue_id}/meaning-units")
def save_dialogue_meaning_units(dialogue_id: uuid.UUID, body: DialogueUnitsIn, db: Session = Depends(get_db)):
    """Save and approve the meaning units of several segments together: all of them or, on any problem, none."""
    d = db.get(Dialogue, dialogue_id, with_for_update={"of": Dialogue})
    if not d:
        raise HTTPException(404, "Dialogue not found")
    if d.version != body.version:
        raise HTTPException(409, "This dialogue changed since you opened it. Reload the page, then make your changes again.")
    segments = {s.id: s for s in d.segments}
    for item in body.segments:
        s = segments.get(item.segment_id)
        if not s:
            raise HTTPException(400, "A segment does not belong to this dialogue")
        if s.mu_status == "ai_pending":
            raise HTTPException(409, f"Segment {s.segment_number}: the AI is still splitting the meaning units.")
        try:
            _save_meaning_units(db, s, item.meaning_units)
        except HTTPException as e:
            db.rollback()
            raise HTTPException(e.status_code, f"Segment {s.segment_number}: {e.detail}") from e
    d.version += 1
    db.commit()
    return get_dialogue(d.id, db)


class BulkPublishIn(BaseModel):
    ids: list[uuid.UUID] = Field(min_length=1, max_length=2000)


@router.post("/dialogues/bulk-publish")
def bulk_publish(body: BulkPublishIn, db: Session = Depends(get_db), admin: CurrentUser = Depends(require_admin)):
    """Approve the AI-drafted meaning units of many draft dialogues and publish them. A dialogue with any other
    problem (audio not ready, failed AI split...) is left exactly as it was and reported back."""
    dialogues = db.scalars(select(Dialogue).where(Dialogue.id.in_(body.ids))
                           .options(selectinload(Dialogue.segments).selectinload(Segment.meaning_units))
                           .order_by(Dialogue.sort_order, Dialogue.title)).all()
    published, pairs, approved, skipped = [], set(), 0, []
    for d in dialogues:
        problems = ([f"It is {d.status.value}, not Draft."] if d.status != ContentStatus.DRAFT
                    else publish_problems(d, approving=True))
        if problems:
            skipped.append({"id": str(d.id), "key": d.key, "title": d.title, "problems": problems})
            continue
        drafts = [s for s in d.segments if s.active and s.mu_status == "ai_draft"]
        for s in drafts:
            s.mu_status, s.mu_error = "reviewed", ""
        approved += len(drafts)
        d.status = ContentStatus.PUBLISHED
        published.append(d.key)
        pairs.add(d.language_pair_id)
    ensure_mock_tests(db, pairs)
    db.commit()
    log.info("bulk publish by %s: %d published, %d segments approved without individual review, %d skipped: %s",
             admin.user.id, len(published), approved, len(skipped), ", ".join(published))
    return {"published": len(published), "segments_approved": approved, "skipped": skipped}


@router.post("/segments/{segment_id}/reprocess-media")
def reprocess_media(segment_id: uuid.UUID, db: Session = Depends(get_db)):
    s = _get(db, Segment, segment_id)
    if not s.source_audio_url:
        raise HTTPException(400, "This segment has no source audio URL")
    s.media_status, s.source_audio_hash = "pending", ""
    enqueue(db, media_ingest.JOB_KIND, {"segment_id": str(s.id)})
    db.commit()
    return {"ok": True}


@router.get("/segments/{segment_id}/waveform")
def segment_waveform(segment_id: uuid.UUID, db: Session = Depends(get_db)):
    s = _get(db, Segment, segment_id)
    data = get_storage().get(s.waveform_image) if s.waveform_image else None
    if not data:
        raise HTTPException(404, "No waveform")
    return Response(data, media_type="image/png", headers={"Cache-Control": "private, max-age=300"})


# ------------------------------------------------------------------ mock tests

def _pair(db: Session, code: str) -> LanguagePair:
    lote = languages.lote_by_code(db, code)
    pair = languages.pair_for(db, lote) if lote else None
    if not pair:
        raise HTTPException(400, f"Unknown language '{code}'")
    return pair


def _lang(pair: LanguagePair | None) -> dict:
    return {"language": pair.lote.code if pair else None, "language_name": pair.lote.name if pair else None}


def _drawable(db: Session) -> dict:
    """language_pair_id -> how many published dialogues its mock tests can draw from."""
    return dict(db.execute(select(Dialogue.language_pair_id, func.count()).where(
        Dialogue.status == ContentStatus.PUBLISHED).group_by(Dialogue.language_pair_id)).all())


def mock_dict(m: MockTest, drawable: dict) -> dict:
    return {"id": str(m.id), "key": m.key, "title": m.title, "status": m.status.value, "is_free": m.is_free,
            "plan_keys": m.plan_keys or [], "sort_order": m.sort_order, **_lang(m.language_pair),
            "published_dialogues": drawable.get(m.language_pair_id, 0)}


@router.get("/mock-tests")
def list_mock_tests(db: Session = Depends(get_db)):
    drawable = _drawable(db)
    return [mock_dict(m, drawable) for m in db.scalars(select(MockTest).order_by(MockTest.sort_order, MockTest.title))]


class MockTestIn(BaseModel):
    key: str = Field(pattern=r"^[a-z0-9][a-z0-9_-]{1,118}$")
    title: str = Field(min_length=1, max_length=200)
    language: str  # LOTE code; the dialogues are drawn at random per sitting from this language
    is_free: bool = False
    plan_keys: list[str] = Field(default_factory=list)  # plans that unlock it when not free; [] = any paid plan
    sort_order: int = 0
    status: ContentStatus = ContentStatus.DRAFT


def _apply_mock(db: Session, m: MockTest, body: MockTestIn) -> None:
    m.language_pair = _pair(db, body.language)
    m.key, m.title, m.is_free, m.sort_order, m.status = body.key, body.title, body.is_free, body.sort_order, body.status
    set_plan_keys(db, m, body.plan_keys)


@router.post("/mock-tests", status_code=201)
def create_mock_test(body: MockTestIn, db: Session = Depends(get_db)):
    if db.scalar(select(MockTest).where(MockTest.key == body.key)):
        raise HTTPException(409, "A mock test with this key already exists")
    m = MockTest()
    _apply_mock(db, m, body)
    db.add(m)
    db.commit()
    return mock_dict(m, _drawable(db))


@router.put("/mock-tests/{mock_id}")
def update_mock_test(mock_id: uuid.UUID, body: MockTestIn, db: Session = Depends(get_db)):
    m = _get(db, MockTest, mock_id)
    other = db.scalar(select(MockTest).where(MockTest.key == body.key, MockTest.id != m.id))
    if other:
        raise HTTPException(409, "A mock test with this key already exists")
    _apply_mock(db, m, body)
    db.commit()
    return mock_dict(m, _drawable(db))


@router.delete("/mock-tests/{mock_id}", status_code=204)
def delete_mock_test(mock_id: uuid.UUID, db: Session = Depends(get_db)):
    """Deletes a mock test. Refused once students have sat it: their results point at it,
    so it can only be hidden (Archived)."""
    m = _get(db, MockTest, mock_id)
    sittings = db.scalar(select(func.count()).select_from(MockTestAttempt).where(MockTestAttempt.mock_test_id == m.id))
    if sittings:
        raise HTTPException(409, f"Students have {sittings} attempt{'s' if sittings != 1 else ''} on this mock test, "
                                 "so it can't be deleted. Set its status to Archived to hide it instead.")
    db.delete(m)
    db.commit()


_AUDIO_FILE_RE = re.compile(r"^(index\.m3u8|key|s\d{3}\.ts)$")
NO_STORE = {"Cache-Control": "no-store, private", "X-Content-Type-Options": "nosniff"}


def _admin_audio(base: str, filename: str) -> Response:
    """Serves a processed (encrypted HLS) audio package to staff for checking, without a student play grant."""
    if not base or not _AUDIO_FILE_RE.match(filename):
        raise HTTPException(404, "Not found")
    storage = get_storage()
    if filename == "index.m3u8":
        playlist = (storage.get(f"{base}/index.m3u8") or b"").decode("utf-8")
        if not playlist:
            raise HTTPException(404, "Not found")
        # The key and the parts sit next to the playlist, so relative links resolve to the routes below.
        return Response(playlist.replace("__KEY_URI__", "key"), media_type="application/vnd.apple.mpegurl", headers=NO_STORE)
    data = storage.get(f"{base}/enc.key" if filename == "key" else f"{base}/{filename}")
    if data is None:
        raise HTTPException(404, "Not found")
    return Response(data, media_type="application/octet-stream" if filename == "key" else "video/mp2t", headers=NO_STORE)


@router.get("/segments/{segment_id}/audio/{filename}")
def segment_audio(segment_id: uuid.UUID, filename: str, db: Session = Depends(get_db)):
    s = _get(db, Segment, segment_id)
    return _admin_audio(s.audio_file if s.media_status == "ready" else "", filename)


@router.get("/dialogues/{dialogue_id}/intro-audio/{filename}")
def intro_audio(dialogue_id: uuid.UUID, filename: str, db: Session = Depends(get_db)):
    d = _get(db, Dialogue, dialogue_id)
    return _admin_audio(d.intro_audio_file if d.intro_media_status == "ready" else "", filename)


@router.post("/segments/{segment_id}/suggest-meaning-units")
def suggest_meaning_units(segment_id: uuid.UUID, db: Session = Depends(get_db)):
    """AI suggestion only: the admin reviews, edits and saves. Nothing is stored here."""
    from ..services.ai import meaning_units
    from ..services.ai.llm import LLMError

    from ..services import ratelimit

    ratelimit.enforce("suggest-mus", 30)  # each call is a paid model request
    s = _get(db, Segment, segment_id)
    if not s.transcript.strip():
        raise HTTPException(400, "The segment has no transcript")
    try:
        return meaning_units.split(s)  # uses the script's model answer for the references when there is one
    except LLMError as e:
        raise HTTPException(502, f"Suggestion failed: {e}") from e


@router.post("/segments/{segment_id}/split-meaning-units")
def split_meaning_units(segment_id: uuid.UUID, db: Session = Depends(get_db)):
    """Let the AI split the segment again in the background (replacing its meaning units with a draft to review)."""
    from ..services import mu_split, ratelimit

    ratelimit.enforce("suggest-mus", 30)
    s = _get(db, Segment, segment_id)
    if not s.transcript.strip():
        raise HTTPException(400, "The segment has no transcript")
    mu_split.enqueue_split(db, s)
    db.commit()
    return get_dialogue(s.dialogue_id, db)
