"""Attempt lifecycle for the mock test player.

A practice attempt is one DialogueAttempt; a mock test is a MockTestAttempt grouping one DialogueAttempt per
dialogue. The player addresses both by one id. Segment attempts are created up front (one per active segment) so
progress, plays and recordings are always saved server-side and a reload resumes in place.
"""
import random
import re
import uuid
from dataclasses import dataclass

from fastapi import HTTPException
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..db import utcnow
from ..deps import can_open
from ..models import (AttemptStatus, ContentStatus, Dialogue, DialogueAttempt, MockTest, MockTestAttempt, RepeatEvent,
                      ScoringStatus, Segment, SegmentAttempt, User)
from ..settings import ccl_config, scoring_config
from . import activity
from .storage import get_storage

STEPS = ("info1", "info2", "segment", "summary")
MIME_EXT = {"audio/webm": "webm", "audio/ogg": "ogg", "audio/mp4": "m4a", "audio/mpeg": "mp3", "audio/wav": "wav",
            "audio/x-wav": "wav"}


@dataclass
class AttemptRef:
    kind: str  # "mock" | "practice"
    mock: MockTestAttempt | None
    dialogue_attempts: list[DialogueAttempt]

    @property
    def id(self) -> uuid.UUID:
        return self.mock.id if self.mock else self.dialogue_attempts[0].id

    @property
    def status(self) -> AttemptStatus:
        return self.mock.status if self.mock else self.dialogue_attempts[0].status

    @property
    def step(self) -> str:
        return self.mock.current_step if self.mock else self.dialogue_attempts[0].current_step

    @property
    def active_seconds(self) -> int:
        return (self.mock or self.dialogue_attempts[0]).active_seconds

    def add_time(self, seconds: int | None) -> None:
        """The player's clock: time with the test open, so a break between two sittings is not counted. It only goes
        up, and never past the time since the attempt began."""
        row = self.mock or self.dialogue_attempts[0]
        if seconds is not None and row.started_at:
            limit = int((utcnow() - row.started_at).total_seconds()) + 5
            row.active_seconds = max(row.active_seconds, min(seconds, limit))

    def set_step(self, step: str) -> None:
        if self.mock:
            self.mock.current_step = step
        else:
            self.dialogue_attempts[0].current_step = step

    @property
    def user_id(self) -> uuid.UUID:
        return self.mock.user_id if self.mock else self.dialogue_attempts[0].user_id


# ------------------------------------------------------------------ start / resume

def _new_dialogue_attempt(db: Session, user: User, dialogue: Dialogue, mock_attempt: MockTestAttempt | None = None,
                          position: int = 1) -> DialogueAttempt:
    previous = db.scalar(select(func.count()).select_from(DialogueAttempt).where(
        DialogueAttempt.user_id == user.id, DialogueAttempt.dialogue_id == dialogue.id))
    da = DialogueAttempt(id=uuid.uuid4(), user_id=user.id, dialogue_id=dialogue.id,
                         language_pair_id=dialogue.language_pair_id,
                         mock_test_attempt_id=mock_attempt.id if mock_attempt else None,
                         position=position, attempt_number=previous + 1, dialogue_version=dialogue.version,
                         maximum_score=dialogue.maximum_score, passing_score=dialogue.passing_score,
                         started_at=utcnow(), current_step="info1")
    db.add(da)
    segments = [s for s in dialogue.segments if s.active]
    if not segments or any(s.media_status != "ready" for s in segments):
        raise HTTPException(409, "This dialogue is not ready yet")
    for s in segments:
        db.add(SegmentAttempt(dialogue_attempt_id=da.id, segment_id=s.id, segment_number=s.segment_number,
                              source_language_id=s.source_language_id, target_language_id=s.target_language_id))
    return da


def start_practice(db: Session, user: User, dialogue: Dialogue) -> AttemptRef:
    """Practice always starts from the beginning (client, 2026-12-23): an unfinished attempt is set aside, not resumed."""
    db.execute(select(User.id).where(User.id == user.id).with_for_update())  # one start at a time per student
    for unfinished in db.scalars(select(DialogueAttempt).where(
            DialogueAttempt.user_id == user.id, DialogueAttempt.dialogue_id == dialogue.id,
            DialogueAttempt.mock_test_attempt_id.is_(None), DialogueAttempt.status == AttemptStatus.IN_PROGRESS)):
        unfinished.status = AttemptStatus.ABANDONED
    da = _new_dialogue_attempt(db, user, dialogue)
    activity.record(db, user, "attempt_started", f"Started practice dialogue: {dialogue.title}", attempt_id=da.id)
    db.commit()
    return AttemptRef("practice", None, [db.get(DialogueAttempt, da.id)])


def mock_pool(db: Session, user: User, pair_id: uuid.UUID) -> tuple[list[Dialogue], list[Dialogue]]:
    """Dialogues a mock test in this language can draw from: published, audio ready, open to the student's plan.
    Returns (never attempted, already attempted with the longest-ago first)."""
    active = select(Segment.id).where(Segment.dialogue_id == Dialogue.id, Segment.active)
    rows = [d for d in db.scalars(select(Dialogue).where(
        Dialogue.language_pair_id == pair_id, Dialogue.status == ContentStatus.PUBLISHED,
        active.exists(), ~active.where(Segment.media_status != "ready").exists()))
        if can_open(user, d.is_free, d.plan_keys)]
    last = dict(db.execute(select(DialogueAttempt.dialogue_id, func.max(DialogueAttempt.created_at)).where(
        DialogueAttempt.user_id == user.id).group_by(DialogueAttempt.dialogue_id)).all())
    return [d for d in rows if d.id not in last], sorted((d for d in rows if d.id in last), key=lambda d: last[d.id])


def _draw(db: Session, user: User, mock: MockTest) -> list[Dialogue]:
    """The dialogues of one sitting: random unattempted ones. Only when too few are left is the gap filled with the
    ones attempted longest ago, so a student who has done them all can still sit a mock test."""
    need = ccl_config()["mock_test"]["dialogues_per_test"]
    fresh, used = mock_pool(db, user, mock.language_pair_id)
    if len(fresh) + len(used) < need:
        raise HTTPException(409, "There are not enough dialogues in this language for a mock test yet")
    picked = random.sample(fresh, min(need, len(fresh)))
    picked += used[:need - len(picked)]
    random.shuffle(picked)
    return picked


def start_mock(db: Session, user: User, mock: MockTest) -> AttemptRef:
    # One start at a time per student: a double click must not draw two tests.
    db.execute(select(User.id).where(User.id == user.id).with_for_update())
    existing = db.scalar(select(MockTestAttempt).where(
        MockTestAttempt.user_id == user.id, MockTestAttempt.mock_test_id == mock.id,
        MockTestAttempt.status == AttemptStatus.IN_PROGRESS))
    if existing:
        return AttemptRef("mock", existing, list(existing.dialogue_attempts))
    dialogues = _draw(db, user, mock)
    cfg = scoring_config()
    ma = MockTestAttempt(id=uuid.uuid4(), user_id=user.id, mock_test_id=mock.id, started_at=utcnow(),
                         maximum_score=sum(d.maximum_score for d in dialogues),
                         passing_score=cfg["pass_total"])
    db.add(ma)
    db.flush()
    for position, d in enumerate(dialogues, start=1):
        _new_dialogue_attempt(db, user, d, ma, position)
    activity.record(db, user, "attempt_started", f"Started mock test: {mock.title}", attempt_id=ma.id)
    db.commit()
    ma = db.get(MockTestAttempt, ma.id)
    return AttemptRef("mock", ma, list(ma.dialogue_attempts))


def _manages(db: Session, staff: User, student_id: uuid.UUID) -> bool:
    from .teachers import manages
    return manages(staff, db.get(User, student_id))


def resolve(db: Session, attempt_id: uuid.UUID, user: User, allow_admin: bool = False) -> AttemptRef:
    ref = None
    mock = db.get(MockTestAttempt, attempt_id)
    if mock:
        ref = AttemptRef("mock", mock, list(mock.dialogue_attempts))
    else:
        da = db.get(DialogueAttempt, attempt_id)
        if da and da.mock_test_attempt_id is None:
            ref = AttemptRef("practice", None, [da])
    if not ref or (ref.user_id != user.id and not (allow_admin and user.is_staff and _manages(db, user, ref.user_id))):
        raise HTTPException(404, "Attempt not found")
    return ref


def segment_attempt(ref: AttemptRef, segment_attempt_id: uuid.UUID) -> SegmentAttempt:
    for da in ref.dialogue_attempts:
        for sa in da.segment_attempts:
            if sa.id == segment_attempt_id:
                return sa
    raise HTTPException(404, "Segment not found")


def require_in_progress(ref: AttemptRef) -> None:
    if ref.status != AttemptStatus.IN_PROGRESS:
        raise HTTPException(409, "This attempt has been submitted")


def plays_intro(sa: SegmentAttempt) -> bool:
    """The dialogue's introduction belongs to its first segment: one recording to the student, as in the real test."""
    d = sa.segment.dialogue
    return (d.intro_media_status == "ready" and bool(d.intro_audio_file)
            and sa.segment_number == min(s.segment_number for s in sa.dialogue_attempt.segment_attempts))


def _intro(sa: SegmentAttempt) -> dict | None:
    if not plays_intro(sa):
        return None
    d = sa.segment.dialogue
    return {"duration_seconds": d.intro_duration_seconds or 0, "has_waveform": bool(d.intro_waveform_image)}


# ------------------------------------------------------------------ state (never includes transcripts or answers)

def state(ref: AttemptRef) -> dict:
    cfg = ccl_config()
    seg_cfg = cfg["segment"]
    title = ref.mock.mock_test.title if ref.mock else ref.dialogue_attempts[0].dialogue.title
    timer = cfg.get("timer", {})
    current = None
    for da in ref.dialogue_attempts:
        for sa in da.segment_attempts:
            if not sa.audio_user and not sa.skipped:
                current = {"dialogue_attempt_id": str(da.id), "segment_attempt_id": str(sa.id)}
                break
        if current:
            break
    return {
        "id": str(ref.id), "kind": ref.kind, "title": title, "status": ref.status.value, "step": ref.step,
        "current": current,
        # Seconds spent in the player so far, across every sitting of this attempt.
        "elapsed_seconds": ref.active_seconds,
        "config": {"show_timer": bool(timer.get("show", True)),
                   "time_limit_minutes": timer.get("mock_minutes" if ref.mock else "practice_minutes", 0),
                   "max_repeats_per_dialogue": seg_cfg.get("max_repeats_per_dialogue"),
                   "free_repeats_per_dialogue": scoring_config().get("free_repeats_per_dialogue", 0),
                   "repeat_penalty": scoring_config()["penalties"].get("repeat", 0),
                   "response_window_seconds": seg_cfg.get("response_window_seconds"),  # None: no limit
                   "safety_stop_seconds": cfg["recording"].get("safety_stop_seconds", 600),
                   "chime_seconds": seg_cfg.get("chime_seconds", 0.6),
                   "chime_gap_seconds": seg_cfg.get("chime_gap_seconds", 0.35),
                   "intro_gap_seconds": seg_cfg.get("intro_gap_seconds", 1), "camera": cfg.get("camera", {}),
                   "information_1": cfg["information_1"].strip(), "information_2": cfg["information_2"].strip(),
                   "information_1_practice": cfg.get("information_1_practice", cfg["information_1"]).strip(),
                   "max_upload_mb": cfg["recording"]["max_upload_mb"]},
        "dialogues": [{
            "dialogue_attempt_id": str(da.id), "position": da.position, "title": da.dialogue.title,
            "description": da.dialogue.description, "instructions": da.dialogue.instructions,
            "topic": da.dialogue.topic.name if da.dialogue.topic else None,
            "lote": da.dialogue.language_pair.lote.name, "repeats_used": da.total_repeats,
            "segments": [{
                "segment_attempt_id": str(sa.id), "number": sa.segment_number,
                "direction": sa.segment.direction.value, "source_language": sa.segment.source_language.name,
                "target_language": sa.segment.target_language.name, "speaker_role": sa.segment.speaker_role,
                "attempts": sa.play_count, "record_count": sa.record_count, "answered": bool(sa.audio_user),
                "skipped": sa.skipped, "has_waveform": bool(sa.segment.waveform_image),
                "duration_seconds": sa.segment.duration_seconds, "intro": _intro(sa),
            } for sa in da.segment_attempts],
        } for da in ref.dialogue_attempts],
    }


# ------------------------------------------------------------------ playing

def register_play(db: Session, ref: AttemptRef, sa: SegmentAttempt) -> bool:
    """Start one attempt: count it server-side before any audio URL exists. Returns True when it is a repeat.

    The first Start on a segment is its attempt; every later Start (before or after Finish attempt) repeats the
    segment. Repeats are unlimited unless ccl.yaml max_repeats_per_dialogue caps them; those beyond
    scoring.yaml free_repeats_per_dialogue cost marks when the dialogue is scored."""
    require_in_progress(ref)
    if sa.skipped:
        raise HTTPException(409, "This segment was skipped")
    da = sa.dialogue_attempt
    is_repeat = sa.play_count > 0
    cap = ccl_config()["segment"].get("max_repeats_per_dialogue")
    if is_repeat and cap is not None and da.total_repeats >= cap:
        raise HTTPException(409, "You have used the segment repeats allowed for this dialogue")
    sa.play_count += 1
    if is_repeat:
        da.total_repeats += 1
        db.add(RepeatEvent(dialogue_attempt_id=da.id, segment_attempt_id=sa.id, repeat_number=sa.play_count - 1))
    return is_repeat


# ------------------------------------------------------------------ recording upload (chunked, retry-safe)

RECORDING_ID = re.compile(r"^[A-Za-z0-9_-]{1,40}$")


def _parts_prefix(sa: SegmentAttempt, recording: str) -> str:
    """Parts live under the client's id for one take, so a late retry from a discarded take (the student pressed
    Repeat) can never overwrite a part of the take that is finally submitted."""
    if not RECORDING_ID.match(recording):
        raise HTTPException(400, "Invalid recording id")
    return f"recordings/{sa.id}/try{sa.record_count + 1}/parts/{recording}"


def save_part(ref: AttemptRef, sa: SegmentAttempt, index: int, data: bytes, recording: str = "default") -> None:
    require_in_progress(ref)
    _check_can_record(sa)
    max_bytes = ccl_config()["recording"]["max_upload_mb"] * 1024 * 1024
    if index < 0 or index > 9999 or len(data) > max_bytes:
        raise HTTPException(413, "Recording part too large")
    # Same index uploaded twice (a retry) simply overwrites: idempotent.
    get_storage().put(f"{_parts_prefix(sa, recording)}/{index:04d}", data, "application/octet-stream")


def skip(ref: AttemptRef, sa: SegmentAttempt) -> None:
    """Move on without answering. Like the real test, a skipped segment cannot be reopened."""
    require_in_progress(ref)
    if sa.audio_user:
        raise HTTPException(409, "This segment has already been answered")
    sa.skipped, sa.submitted_at = True, utcnow()
    sa.dialogue_attempt.current_segment_number = sa.segment_number + 1


def _check_can_record(sa: SegmentAttempt) -> None:
    if sa.skipped:
        raise HTTPException(409, "This segment was skipped")
    if sa.play_count < 1:
        raise HTTPException(409, "Click Start to hear the segment before recording")
    if sa.record_count >= sa.play_count:
        # One recording per attempt: a new answer needs a new Start (a repeat).
        raise HTTPException(409, "This attempt is already saved. Click Start to repeat the segment")


def complete_recording(db: Session, ref: AttemptRef, sa: SegmentAttempt, parts: int, mime: str,
                       timing: dict, duration: float | None, recording: str = "default") -> None:
    require_in_progress(ref)
    _check_can_record(sa)
    rec_cfg = ccl_config()["recording"]
    mime = (mime or "audio/webm").split(";")[0].strip().lower()
    if mime not in rec_cfg["allowed_mime_types"]:
        raise HTTPException(415, f"Unsupported audio type {mime}")
    storage = get_storage()
    prefix = _parts_prefix(sa, recording)
    chunks = []
    for i in range(parts):
        chunk = storage.get(f"{prefix}/{i:04d}")
        if chunk is None:
            raise HTTPException(409, f"Recording part {i} is missing; upload it again")
        chunks.append(chunk)
    data = b"".join(chunks)
    if len(data) > rec_cfg["max_upload_mb"] * 1024 * 1024:
        raise HTTPException(413, "Recording too large")
    sa.record_count += 1
    key = f"recordings/{sa.id}/try{sa.record_count}.{MIME_EXT.get(mime, 'webm')}"
    storage.put(key, data, mime)
    if sa.audio_user and sa.audio_user != key:
        storage.delete(sa.audio_user)  # only the last attempt is kept and scored
    storage.delete_prefix(prefix.rsplit("/parts/", 1)[0] + "/parts")  # this take and any discarded ones
    sa.audio_user, sa.audio_mime, sa.submitted_at, sa.skipped = key, mime, utcnow(), False
    sa.audio_duration_seconds = duration
    # Client clock values (ms since epoch) only; the delay itself is measured from the audio in scoring.
    sa.timing = {k: timing.get(k) for k in ("chime_end_ms", "record_start_ms", "record_stop_ms", "speech_start_ms")
                 if isinstance(timing.get(k), int | float)}
    da = sa.dialogue_attempt
    da.current_segment_number = sa.segment_number + 1


# ------------------------------------------------------------------ submit

def submit(db: Session, ref: AttemptRef) -> None:
    require_in_progress(ref)
    now = utcnow()
    for da in ref.dialogue_attempts:
        for sa in da.segment_attempts:
            if not sa.audio_user:
                sa.skipped = True
                sa.submitted_at = now
            sa.scoring_status = ScoringStatus.PENDING
        da.status, da.submitted_at, da.scoring_status = AttemptStatus.COMPLETED, now, ScoringStatus.PENDING
        da.current_step = "summary"
    if ref.mock:
        ref.mock.status, ref.mock.submitted_at = AttemptStatus.COMPLETED, now
        ref.mock.scoring_status, ref.mock.current_step = ScoringStatus.PENDING, "summary"
    answered = sum(1 for da in ref.dialogue_attempts for sa in da.segment_attempts if not sa.skipped)
    total = sum(len(da.segment_attempts) for da in ref.dialogue_attempts)
    title = ref.mock.mock_test.title if ref.mock else ref.dialogue_attempts[0].dialogue.title
    activity.record(db, ref.user_id, "attempt_submitted", f"Submitted {title} ({answered} of {total} segments answered)",
                    attempt_id=ref.id)
    from .scoring_jobs import enqueue_attempt  # scoring runs in the worker
    enqueue_attempt(db, ref)
