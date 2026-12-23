"""Student API: dashboard, dialogue library, mock tests, the test player, recordings."""
import json
import math
import uuid
from datetime import date
from typing import Literal

from fastapi import APIRouter, Depends, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import Response
from pydantic import BaseModel, Field
from sqlalchemy import or_, select
from sqlalchemy.orm import Session, selectinload

from ..db import get_db, utcnow
from ..deps import CurrentUser, current_user, ensure_access, has_active_plan, is_locked
from ..models import (AttemptStatus, ContentStatus, Dialogue, DialogueAttempt, Difficulty, MockTest, MockTestAttempt,
                      RecordStatus, Resource, ScoringStatus, Topic)
from ..services import attempts as svc
from ..services import languages, performance, protection, ratelimit
from ..services import score_visibility as gate
from . import announcements
from .courses import courses as course_list
from ..services.plan_access import PlanNames
from ..services.storage import get_storage
from ..settings import ccl_config, get_settings, scoring_config

router = APIRouter(prefix="/api", tags=["student"])


# ------------------------------------------------------------------ helpers

def _dialogue_progress(db: Session, user_id) -> dict:
    """dialogue_id -> {"status", "best_score", "in_progress_id"} across practice and mock attempts."""
    out: dict = {}
    rows = db.scalars(select(DialogueAttempt).where(DialogueAttempt.user_id == user_id)).all()
    for da in rows:
        p = out.setdefault(da.dialogue_id, {"status": "not_started", "best_score": None, "in_progress_id": None,
                                             "attempts": 0, "last_attempt_id": None, "_last": None})
        p["attempts"] += 1
        if da.status == AttemptStatus.COMPLETED and (p["_last"] is None or (da.started_at or utcnow()) > p["_last"]):
            p["_last"] = da.started_at or utcnow()  # for Review Performance: the latest finished attempt
            p["last_attempt_id"] = str(da.mock_test_attempt_id or da.id)
        if da.status == AttemptStatus.IN_PROGRESS:
            p["status"] = "in_progress"
            if da.mock_test_attempt_id is None:
                p["in_progress_id"] = str(da.id)
        elif da.status == AttemptStatus.COMPLETED and p["status"] != "in_progress":
            p["status"] = "completed"
        if not gate.is_validated(gate.pair_code(da.dialogue.language_pair)):
            continue  # scores for this language are not validated: no best score shown
        if da.total_score is not None and (p["best_score"] is None or da.total_score > p["best_score"]):
            p["best_score"] = da.total_score
    for p in out.values():
        del p["_last"]
    return out


def attempt_summary(db: Session, ref: svc.AttemptRef, staff: bool = False) -> dict:
    """staff=True: admin views, which show scores whether or not the language is validated."""
    das = ref.dialogue_attempts
    scored = ref.mock.total_score if ref.mock else das[0].total_score
    max_score = ref.mock.maximum_score if ref.mock else das[0].maximum_score
    result = (ref.mock.result if ref.mock else das[0].result)
    scoring = ref.mock.scoring_status if ref.mock else das[0].scoring_status
    started = ref.mock.started_at if ref.mock else das[0].started_at
    validated = gate.is_validated(gate.pair_code(das[0].dialogue.language_pair))
    if not validated and not staff:
        scored, result = None, None
    answered = sum(1 for da in das for sa in da.segment_attempts if sa.audio_user)
    total = sum(len(da.segment_attempts) for da in das)
    return {"id": str(ref.id), "kind": ref.kind, "title": ref.mock.mock_test.title if ref.mock else das[0].dialogue.title,
            "dialogues": [da.dialogue.title for da in das], "status": ref.status.value,
            "scoring_status": scoring.value, "total_score": scored, "maximum_score": max_score,
            "result": result.value if result else None, "answered": answered, "segments": total,
            "started_at": started.isoformat() if started else None, "score_validated": validated}


def _my_attempts(db: Session, user_id, abandoned: bool = False) -> list[svc.AttemptRef]:
    """abandoned=True (admin views): also the practice attempts the student left unfinished and started over."""
    refs = [svc.AttemptRef("mock", m, list(m.dialogue_attempts)) for m in db.scalars(
        select(MockTestAttempt).where(MockTestAttempt.user_id == user_id))]
    refs += [svc.AttemptRef("practice", None, [d]) for d in db.scalars(
        select(DialogueAttempt).where(DialogueAttempt.user_id == user_id, DialogueAttempt.mock_test_attempt_id.is_(None)))
        if abandoned or d.status != AttemptStatus.ABANDONED]
    return sorted(refs, key=lambda r: (r.mock or r.dialogue_attempts[0]).started_at or utcnow(), reverse=True)


# ------------------------------------------------------------------ library

@router.get("/topics")
def topics(db: Session = Depends(get_db)):
    """Topics to filter by: only those with something to find (a dialogue or a resource that is not archived)."""
    used = or_(*(select(m.id).where(m.topic_id == Topic.id, m.status != ContentStatus.ARCHIVED).exists()
                 for m in (Dialogue, Resource)))
    rows = db.scalars(select(Topic).where(Topic.status == RecordStatus.ACTIVE, used).order_by(Topic.sort_order, Topic.name))
    return [{"id": str(t.id), "name": t.name} for t in rows]


def _pair_filter(db: Session, cu: CurrentUser, language: str):
    try:
        return languages.student_pair(db, cu.user, language)
    except languages.LanguageRuleError as e:
        raise HTTPException(400, str(e)) from e


@router.get("/dialogues")
def dialogues(topic: str = "", difficulty: Difficulty | Literal[""] = "", language: str = "", cu: CurrentUser = Depends(current_user),
              db: Session = Depends(get_db)):
    """language: "" = the student's own language (all if not chosen), "all", or a language code."""
    query = (select(Dialogue).options(selectinload(Dialogue.segments)).where(Dialogue.status == ContentStatus.PUBLISHED)
             .order_by(Dialogue.sort_order, Dialogue.title))
    pair = _pair_filter(db, cu, language)
    if pair:
        query = query.where(Dialogue.language_pair_id == pair.id)
    if topic:
        query = query.join(Topic).where(Topic.name == topic)
    if difficulty:
        query = query.where(Dialogue.difficulty == difficulty)
    progress = _dialogue_progress(db, cu.id)
    names = PlanNames(db)
    out = []
    for d in db.scalars(query):
        p = progress.get(d.id, {"status": "not_started", "best_score": None, "in_progress_id": None, "attempts": 0,
                                "last_attempt_id": None})
        out.append({"id": str(d.id), "title": d.title, "description": d.description,
                    "topic": d.topic.name if d.topic else None, "difficulty": d.difficulty.value,
                    "language": d.language_pair.lote.code, "language_name": d.language_pair.lote.name,
                    "segments": sum(1 for s in d.segments if s.active), "estimated_duration": d.estimated_duration,
                    "maximum_score": d.maximum_score, "is_free": d.is_free, "plans": names(d.is_free, d.plan_keys),
                    "locked": is_locked(cu.user, d.is_free, d.plan_keys), **p})
    return out


@router.get("/mock-tests")
def mock_tests(language: str = "", cu: CurrentUser = Depends(current_user), db: Session = Depends(get_db)):
    """Each mock test draws its dialogues at random when it starts, so the list shows how many are left, not which."""
    out, pools = [], {}
    names = PlanNames(db)
    need = ccl_config()["mock_test"]["dialogues_per_test"]
    query = select(MockTest).where(MockTest.status == ContentStatus.PUBLISHED).order_by(MockTest.sort_order)
    pair = _pair_filter(db, cu, language)
    if pair:
        query = query.where(MockTest.language_pair_id == pair.id)
    for m in db.scalars(query):
        attempts = db.scalars(select(MockTestAttempt).where(MockTestAttempt.user_id == cu.id,
                                                            MockTestAttempt.mock_test_id == m.id)
                              .order_by(MockTestAttempt.started_at.desc())).all()
        in_progress = next((a for a in attempts if a.status == AttemptStatus.IN_PROGRESS), None)
        finished = next((a for a in attempts if a.status == AttemptStatus.COMPLETED), None)  # newest first
        lote = m.language_pair.lote
        if m.language_pair_id not in pools:
            pools[m.language_pair_id] = svc.mock_pool(db, cu.user, m.language_pair_id)
        fresh, used = pools[m.language_pair_id]
        best = None
        if gate.is_validated(lote.code):
            best = max((a.total_score for a in attempts if a.total_score is not None), default=None)
        out.append({"id": str(m.id), "title": m.title, "is_free": m.is_free, "plans": names(m.is_free, m.plan_keys),
                    "locked": is_locked(cu.user, m.is_free, m.plan_keys),
                    "language": lote.code, "language_name": lote.name,
                    "unattempted": len(fresh), "ready": len(fresh) + len(used) >= need,
                    "attempts": len(attempts), "best_score": best,
                    "status": "in_progress" if in_progress else "completed" if finished else "not_started",
                    "last_attempt_id": str(finished.id) if finished else None,
                    "in_progress_id": str(in_progress.id) if in_progress else None})
    return out


# ------------------------------------------------------------------ dashboard

@router.get("/dashboard")
def dashboard(cu: CurrentUser = Depends(current_user), db: Session = Depends(get_db)):
    refs = _my_attempts(db, cu.id)
    # Staff in the student view see scores whether or not the language is validated, labelled (as on results pages).
    staff = cu.user.is_staff
    summaries = [attempt_summary(db, r, staff=staff) for r in refs]
    for s in summaries:
        s["outcome"] = performance.outcome(s)
    # refs are newest first, so the first N scores are the last N attempts (ccl.yaml dashboard.average_last_attempts).
    last_n = int(ccl_config().get("dashboard", {}).get("average_last_attempts", 3)) or None
    mock_scores = [s["total_score"] for s in summaries if s["kind"] == "mock" and s["total_score"] is not None][:last_n]
    dialogue_scores = [da.total_score for r in refs for da in r.dialogue_attempts if da.total_score is not None
                       and (staff or gate.is_validated(gate.pair_code(da.dialogue.language_pair)))][:last_n]
    unfinished = [s for s in summaries if s["status"] == AttemptStatus.IN_PROGRESS.value]
    library = dialogues("", "", "", cu, db)  # in the student's own language
    available = [d for d in library if not d["locked"]]
    quick = next((d for d in available if d["status"] == "not_started"), available[0] if available else None)
    exam = cu.user.target_exam_date
    validated = (gate.is_validated(cu.user.preferred_language.code) if cu.user.preferred_language
                 else bool(gate.validated_languages()))
    offered = course_list("", cu, db)
    course = next((c for c in offered if 0 < c["completed"] < c["lessons"]),
                  next((c for c in offered if c["lessons"] and c["completed"] < c["lessons"]), None))
    return {
        "user": {"first_name": cu.user.first_name, "has_active_plan": has_active_plan(cu.user),
                 "target_exam_date": exam.isoformat() if exam else None,
                 "days_to_exam": (exam - date.today()).days if exam else None},
        "average_mock_score": round(sum(mock_scores) / len(mock_scores), 1) if mock_scores else None,
        "average_dialogue_score": round(sum(dialogue_scores) / len(dialogue_scores), 1) if dialogue_scores else None,
        # False: averages stay empty because the student's language is not validated yet (score gate).
        "scores_shown": staff or validated, "scores_validated": validated,
        "performance": performance.summary(db, refs, staff, last_n),
        "recommended_course": course,
        "average_over": last_n, "mock_scores_counted": len(mock_scores), "dialogue_scores_counted": len(dialogue_scores),
        "mock_max": scoring_config()["total_max"], "dialogue_max": scoring_config()["dialogue_max"],
        "dialogues_available": len(available), "dialogues_total": len(library),
        "mock_tests_available": sum(1 for m in mock_tests("", cu, db) if not m["locked"]),
        "unfinished": unfinished[:3],
        "recent": [s for s in summaries if s["status"] != AttemptStatus.IN_PROGRESS.value][:12],
        "quick_start": quick,
        "announcements": announcements.for_student(db, cu.user),
        "upcoming_webinars": [],  # later phase
    }


@router.get("/attempts")
def my_attempts(cu: CurrentUser = Depends(current_user), db: Session = Depends(get_db)):
    return [attempt_summary(db, r) for r in _my_attempts(db, cu.id)]


# ------------------------------------------------------------------ player

class StartIn(BaseModel):
    dialogue_id: uuid.UUID | None = None
    mock_test_id: uuid.UUID | None = None


@router.post("/attempts")
def start(body: StartIn, cu: CurrentUser = Depends(current_user), db: Session = Depends(get_db)):
    if bool(body.dialogue_id) == bool(body.mock_test_id):
        raise HTTPException(400, "Give either dialogue_id or mock_test_id")
    if body.dialogue_id:
        d = db.get(Dialogue, body.dialogue_id)
        if not d or d.status != ContentStatus.PUBLISHED:
            raise HTTPException(404, "Dialogue not found")
        ensure_access(cu.user, d.is_free, d.plan_keys)
        ref = svc.start_practice(db, cu.user, d)
    else:
        m = db.get(MockTest, body.mock_test_id)
        if not m or m.status != ContentStatus.PUBLISHED:
            raise HTTPException(404, "Mock test not found")
        ensure_access(cu.user, m.is_free, m.plan_keys)
        ref = svc.start_mock(db, cu.user, m)
    return {"id": str(ref.id), "kind": ref.kind}


@router.get("/attempts/{attempt_id}/state")
def attempt_state(attempt_id: uuid.UUID, cu: CurrentUser = Depends(current_user), db: Session = Depends(get_db)):
    return svc.state(svc.resolve(db, attempt_id, cu.user))


class StepIn(BaseModel):
    step: str
    elapsed_seconds: int | None = Field(default=None, ge=0)


class ClockIn(BaseModel):
    elapsed_seconds: int = Field(ge=0)


@router.post("/attempts/{attempt_id}/clock")
def save_clock(attempt_id: uuid.UUID, body: ClockIn, cu: CurrentUser = Depends(current_user),
               db: Session = Depends(get_db)):
    """The player reports its clock now and then, so the timer goes on from there after a break."""
    ref = svc.resolve(db, attempt_id, cu.user)
    svc.require_in_progress(ref)
    ref.add_time(body.elapsed_seconds)
    db.commit()
    return {"ok": True}


@router.post("/attempts/{attempt_id}/step")
def save_step(attempt_id: uuid.UUID, body: StepIn, cu: CurrentUser = Depends(current_user),
              db: Session = Depends(get_db)):
    ref = svc.resolve(db, attempt_id, cu.user)
    svc.require_in_progress(ref)
    if body.step not in svc.STEPS:
        raise HTTPException(400, "Unknown step")
    ref.set_step(body.step)
    ref.add_time(body.elapsed_seconds)
    db.commit()
    return {"ok": True}


@router.post("/attempts/{attempt_id}/segments/{segment_attempt_id}/play")
def play(attempt_id: uuid.UUID, segment_attempt_id: uuid.UUID, cu: CurrentUser = Depends(current_user),
         db: Session = Depends(get_db)):
    ratelimit.enforce(f"play:{cu.id}", 30)
    ref = svc.resolve(db, attempt_id, cu.user)
    sa = svc.segment_attempt(ref, segment_attempt_id)
    is_repeat = svc.register_play(db, ref, sa)
    # The introduction and Segment 1 are one recording to the student, so a repeat of Segment 1 plays both.
    intro_url, intro_seconds = None, 0
    dialogue = sa.segment.dialogue
    if svc.plays_intro(sa):
        intro, intro_exp = protection.new_grant(db, sa.id, cu.id, cu.sid, part="intro")
        intro_url = protection.signed_url(str(intro.id), "index.m3u8", intro_exp)
        intro_seconds = math.ceil(dialogue.intro_duration_seconds or 0)
    # The segment's link must still work once the introduction has finished, however long it is.
    grant, exp = protection.new_grant(db, sa.id, cu.id, cu.sid, extra_seconds=intro_seconds)
    db.commit()
    return {"url": protection.signed_url(str(grant.id), "index.m3u8", exp), "intro_url": intro_url, "is_repeat": is_repeat,
            "attempts": sa.play_count, "repeats_used": sa.dialogue_attempt.total_repeats,
            "max_repeats_per_dialogue": ccl_config()["segment"].get("max_repeats_per_dialogue"),
            "expires_in": get_settings().signed_url_ttl_seconds}


@router.get("/attempts/{attempt_id}/segments/{segment_attempt_id}/waveform")
def waveform(attempt_id: uuid.UUID, segment_attempt_id: uuid.UUID, part: Literal["segment", "intro"] = "segment",
             cu: CurrentUser = Depends(current_user), db: Session = Depends(get_db)):
    """part=intro: the dialogue introduction, drawn in front of the first segment's waveform."""
    sa = svc.segment_attempt(svc.resolve(db, attempt_id, cu.user, allow_admin=True), segment_attempt_id)
    key = sa.segment.dialogue.intro_waveform_image if part == "intro" else sa.segment.waveform_image
    data = get_storage().get(key) if key else None
    if not data:
        raise HTTPException(404, "No waveform")
    return Response(data, media_type="image/png", headers={"Cache-Control": "private, max-age=600"})


@router.put("/attempts/{attempt_id}/segments/{segment_attempt_id}/recording/parts/{index}")
async def upload_part(attempt_id: uuid.UUID, segment_attempt_id: uuid.UUID, index: int, request: Request,
                      recording: str = "default", cu: CurrentUser = Depends(current_user), db: Session = Depends(get_db)):
    ratelimit.enforce(f"upload:{cu.id}", 240)
    ref = svc.resolve(db, attempt_id, cu.user)
    sa = svc.segment_attempt(ref, segment_attempt_id)
    max_bytes = ccl_config()["recording"]["max_upload_mb"] * 1024 * 1024
    body = bytearray()
    async for chunk in request.stream():
        body += chunk
        if len(body) > max_bytes:
            raise HTTPException(413, "Recording part too large")
    svc.save_part(ref, sa, index, bytes(body), recording)
    return {"ok": True, "index": index, "bytes": len(body)}


class CompleteIn(BaseModel):
    parts: int
    mime: str = "audio/webm"
    duration_seconds: float | None = None
    timing: dict = {}
    recording: str = "default"  # the client's id for this take (see services/attempts._parts_prefix)


@router.post("/attempts/{attempt_id}/segments/{segment_attempt_id}/recording/complete")
def complete(attempt_id: uuid.UUID, segment_attempt_id: uuid.UUID, body: CompleteIn,
             cu: CurrentUser = Depends(current_user), db: Session = Depends(get_db)):
    ref = svc.resolve(db, attempt_id, cu.user)
    sa = svc.segment_attempt(ref, segment_attempt_id)
    if body.parts < 1 or body.parts > 10000:
        raise HTTPException(400, "parts must be at least 1")
    svc.complete_recording(db, ref, sa, body.parts, body.mime, body.timing, body.duration_seconds, body.recording)
    db.commit()
    return {"ok": True, "record_count": sa.record_count}


@router.post("/attempts/{attempt_id}/segments/{segment_attempt_id}/recording")
async def upload_recording(attempt_id: uuid.UUID, segment_attempt_id: uuid.UUID, audio: UploadFile = File(...),
                           timing: str = Form("{}"), duration_seconds: float | None = Form(None),
                           cu: CurrentUser = Depends(current_user), db: Session = Depends(get_db)):
    """Single-request upload (small recordings, or a fallback when chunked upload is not possible)."""
    ref = svc.resolve(db, attempt_id, cu.user)
    sa = svc.segment_attempt(ref, segment_attempt_id)
    max_bytes = ccl_config()["recording"]["max_upload_mb"] * 1024 * 1024
    data = await audio.read(max_bytes + 1)
    if len(data) > max_bytes:
        raise HTTPException(413, "Recording too large")
    take = uuid.uuid4().hex
    svc.save_part(ref, sa, 0, data, take)
    try:
        timing_dict = json.loads(timing or "{}")
    except json.JSONDecodeError:
        timing_dict = {}
    svc.complete_recording(db, ref, sa, 1, audio.content_type or "audio/webm", timing_dict, duration_seconds, take)
    db.commit()
    return {"ok": True, "record_count": sa.record_count}


@router.get("/attempts/{attempt_id}/segments/{segment_attempt_id}/recording")
def recording(attempt_id: uuid.UUID, segment_attempt_id: uuid.UUID, cu: CurrentUser = Depends(current_user),
              db: Session = Depends(get_db)):
    """Protected playback of the student's own answer (student who owns it, or an admin)."""
    sa = svc.segment_attempt(svc.resolve(db, attempt_id, cu.user, allow_admin=True), segment_attempt_id)
    data = get_storage().get(sa.audio_user) if sa.audio_user else None
    if not data:
        raise HTTPException(404, "No recording")
    return Response(data, media_type=sa.audio_mime or "audio/webm",
                    headers={"Cache-Control": "private, no-store", "Content-Disposition": "inline"})


@router.post("/attempts/{attempt_id}/segments/{segment_attempt_id}/skip")
def skip_segment(attempt_id: uuid.UUID, segment_attempt_id: uuid.UUID, cu: CurrentUser = Depends(current_user),
                 db: Session = Depends(get_db)):
    ref = svc.resolve(db, attempt_id, cu.user)
    svc.skip(ref, svc.segment_attempt(ref, segment_attempt_id))
    db.commit()
    return {"ok": True}


class IntegrityIn(BaseModel):
    type: str
    detail: str = ""


@router.post("/attempts/{attempt_id}/integrity")
def integrity(attempt_id: uuid.UUID, body: IntegrityIn, cu: CurrentUser = Depends(current_user),
              db: Session = Depends(get_db)):
    ref = svc.resolve(db, attempt_id, cu.user)
    if body.type not in ("tab_blur", "reload", "mic_denied", "camera_unavailable", "audio_error"):
        raise HTTPException(400, "Unknown event")
    da = ref.dialogue_attempts[0]
    da.integrity_events = [*(da.integrity_events or []),
                           {"type": body.type, "detail": body.detail[:200], "at": utcnow().isoformat()}][-200:]
    db.commit()
    return {"ok": True}


@router.get("/attempts/{attempt_id}/results")
def results(attempt_id: uuid.UUID, cu: CurrentUser = Depends(current_user), db: Session = Depends(get_db)):
    from ..services.results import attempt_results

    ref = svc.resolve(db, attempt_id, cu.user, allow_admin=True)
    if ref.status != AttemptStatus.COMPLETED:
        raise HTTPException(409, "This attempt has not been submitted yet")
    payload = attempt_results(db, ref)
    payload["score_validated"] = gate.is_validated(gate.pair_code(ref.dialogue_attempts[0].dialogue.language_pair))
    if not payload["score_validated"] and not cu.user.is_staff:
        gate.redact_results(payload)
    return payload


@router.post("/attempts/{attempt_id}/submit")
def submit(attempt_id: uuid.UUID, cu: CurrentUser = Depends(current_user), db: Session = Depends(get_db)):
    ref = svc.resolve(db, attempt_id, cu.user)
    svc.submit(db, ref)
    db.commit()
    return {"ok": True, "scoring_status": ScoringStatus.PENDING.value}
