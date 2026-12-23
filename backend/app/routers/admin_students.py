"""Admin: students, review queue, attempt review with overrides (AdminReview) and recalculation."""
import uuid
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import and_, func, or_, select
from sqlalchemy.orm import Session

from ..db import get_db
from ..db import utcnow
from ..deps import ACTIVE_PLAN_STATUSES, CurrentUser, effective_status, require_staff
from ..models import (AccuracyCompletenessEvaluation, AccuracyResult, AIScoringRun, DetectionMethod, DialogueAttempt,
                      EvaluationType, FluencyError, FluencyType, LanguageQualityError, LanguageQualityType,
                      LessonProgress, Payment, ScoringStatus, SegmentAttempt, Subscription,
                      SubscriptionStatus, User, UserRole)
from ..services import attempts as svc
from ..services import activity, enrolment, messages, teachers
from ..services.results import attempt_results, segment_result
from ..services.scoring import records
from ..services.scoring.pipeline import HELD_PREFIX, finalize, rescore_segment
from .student import _my_attempts, attempt_summary

router = APIRouter(prefix="/api/admin", tags=["admin"], dependencies=[Depends(require_staff)])


# ------------------------------------------------------------------ students

def _status_clause(status: SubscriptionStatus):
    """SQL for effective_status(): a manual grant past its end date counts as Expired."""
    now = utcnow()
    expired = and_(User.subscription_status.in_(ACTIVE_PLAN_STATUSES), User.access_expires_at <= now)
    if status == SubscriptionStatus.EXPIRED:
        return or_(User.subscription_status == status, expired)
    if status in ACTIVE_PLAN_STATUSES:
        return and_(User.subscription_status == status, or_(User.access_expires_at.is_(None), User.access_expires_at > now))
    return User.subscription_status == status


@router.get("/students")
def students(q: str = "", status: SubscriptionStatus | Literal[""] = "",
             teacher: uuid.UUID | Literal["none", ""] = "", cu: CurrentUser = Depends(require_staff),
             db: Session = Depends(get_db)):
    """A teacher gets their own students. An admin gets everyone, or one teacher's (teacher=<id>, "none" = no teacher)."""
    query = teachers.scope_students(select(User).where(User.role == UserRole.STUDENT), cu.user).order_by(User.created_at.desc())
    if teacher and cu.user.is_admin:
        query = query.where(User.teacher_id.is_(None) if teacher == "none" else User.teacher_id == teacher)
    if q:
        like = f"%{q.lower()}%"
        query = query.where(or_(func.lower(User.email).like(like), func.lower(User.first_name).like(like),
                                func.lower(User.last_name).like(like)))
    if status:
        query = query.where(_status_clause(status))
    rows = db.scalars(query.limit(500)).all()
    ids = [u.id for u in rows]
    stats = {uid: (n, avg, last) for uid, n, avg, last in db.execute(
        select(DialogueAttempt.user_id, func.count(), func.avg(DialogueAttempt.total_score),
               func.max(func.coalesce(DialogueAttempt.submitted_at, DialogueAttempt.started_at))).where(DialogueAttempt.user_id.in_(ids))
        .group_by(DialogueAttempt.user_id))}
    out = []
    for u in rows:
        n, avg, last = stats.get(u.id, (0, None, None))
        out.append({"id": str(u.id), "name": u.full_name, "email": u.email, "subscription_status": effective_status(u).value,
                    "access_expires_at": u.access_expires_at.isoformat() if u.access_expires_at else None,
                    "language": u.preferred_language.name if u.preferred_language else None,
                    "is_active": u.is_active, "manually_enrolled": u.enrolled_by_id is not None,
                    "teacher": _teacher(u),
                    "created_at": u.created_at.isoformat(), "last_login_at": u.last_login_at.isoformat() if u.last_login_at else None,
                    "dialogue_attempts": n, "average_dialogue_score": round(float(avg), 1) if avg is not None else None,
                    "last_attempt_at": last.isoformat() if last else None, "flagged": u.flagged})
    return out


def _teacher(u: User) -> dict | None:
    return {"id": str(u.teacher.id), "name": u.teacher.full_name} if u.teacher else None


def _name(db: Session, user_id) -> str | None:
    u = db.get(User, user_id) if user_id else None
    return u.full_name if u else None


@router.get("/students/{user_id}")
def student(user_id: uuid.UUID, cu: CurrentUser = Depends(require_staff), db: Session = Depends(get_db)):
    u = teachers.ensure_manages(cu.user, db.get(User, user_id))
    subs = db.scalars(select(Subscription).where(Subscription.user_id == u.id).order_by(Subscription.created_at.desc())).all()
    payments = db.scalars(select(Payment).where(Payment.user_id == u.id).order_by(Payment.created_at.desc())).all()
    return {
        "id": str(u.id), "name": u.full_name, "email": u.email, "role": u.role.value,
        "subscription_status": effective_status(u).value, "stripe_customer_id": u.stripe_customer_id,
        "access_expires_at": u.access_expires_at.isoformat() if u.access_expires_at else None,
        "plan": {"key": u.plan.key, "name": u.plan.name} if u.plan else None,  # None = every plan's content
        "language": u.preferred_language.code if u.preferred_language else None,
        "is_active": u.is_active, "first_name": u.first_name, "last_name": u.last_name,
        "enrolled_by": _name(db, u.enrolled_by_id), "teacher": _teacher(u), "stripe_managed": enrolment.stripe_managed(db, u),
        "access_is_manual": enrolment.access_is_manual(db, u),
        "target_exam_date": u.target_exam_date.isoformat() if u.target_exam_date else None,
        "created_at": u.created_at.isoformat(), "last_login_at": u.last_login_at.isoformat() if u.last_login_at else None,
        "flagged": u.flagged,
        "lessons_completed": db.scalar(select(func.count()).select_from(LessonProgress).where(LessonProgress.user_id == u.id)),
        "subscriptions": [{"plan": s.plan.name if s.plan else None, "status": s.status, "source": s.source, "note": s.note,
                           "granted_by": _name(db, s.granted_by_id), "created_at": s.created_at.isoformat(),
                           "stripe_subscription_id": s.stripe_subscription_id,
                           "current_period_end": s.current_period_end.isoformat() if s.current_period_end else None,
                           "cancel_at_period_end": s.cancel_at_period_end} for s in subs],
        "payments": [{"amount": p.amount, "currency": p.currency, "status": p.status, "receipt_url": p.receipt_url,
                      "created_at": p.created_at.isoformat()} for p in payments],
        "attempts": [attempt_summary(db, r, staff=True) for r in _my_attempts(db, u.id, abandoned=True)],
    }


@router.get("/students/{user_id}/activity")
def student_activity(user_id: uuid.UUID, cu: CurrentUser = Depends(require_staff), db: Session = Depends(get_db)):
    """Sign-ups, sign-ins, attempts, lessons, resources, emails, payments and access changes, newest first."""
    teachers.ensure_manages(cu.user, db.get(User, user_id))
    return activity.timeline(db, user_id)


class MessageIn(BaseModel):
    user_ids: list[uuid.UUID] = Field(max_length=messages.MAX_RECIPIENTS)
    subject: str = Field(max_length=200)
    body: str = Field(max_length=10000)


@router.post("/students/message")
def message_students(body: MessageIn, cu: CurrentUser = Depends(require_staff), db: Session = Depends(get_db)):
    """Email one or many students. {first_name} and {name} in the subject or message are filled in per student."""
    ids = body.user_ids
    if not cu.user.is_admin:  # a teacher emails only their own students; others count as skipped
        ids = list(db.scalars(teachers.scope_students(select(User.id).where(User.id.in_(ids)), cu.user)))
    try:
        queued = messages.queue_message(db, ids, body.subject, body.body, cu.user)
    except messages.MessageError as e:
        raise HTTPException(400, str(e)) from e
    return {"queued": queued, "skipped": len(set(body.user_ids)) - queued}


# ------------------------------------------------------------------ review queue and attempt detail

def _attempt_id_for(sa: SegmentAttempt) -> uuid.UUID:
    da = sa.dialogue_attempt
    return da.mock_test_attempt_id or da.id


def _review_reason(sa: SegmentAttempt) -> str:
    """Technical failures read plainly here; the exact error stays on the attempt page."""
    if sa.scoring_status == ScoringStatus.FAILED and not sa.scoring_error.startswith(HELD_PREFIX):
        return "Scoring failed with a technical error. Open the attempt to re-score it or score it by hand."
    return sa.scoring_error


@router.get("/review-queue")
def review_queue(cu: CurrentUser = Depends(require_staff), db: Session = Depends(get_db)):
    query = select(SegmentAttempt).join(DialogueAttempt, SegmentAttempt.dialogue_attempt_id == DialogueAttempt.id).where(
        or_(SegmentAttempt.needs_review, SegmentAttempt.scoring_status == ScoringStatus.FAILED),
        ~SegmentAttempt.reviewed_by_admin)
    query = teachers.scope_by_student(query, cu.user, DialogueAttempt.user_id)
    rows = db.scalars(query.order_by(SegmentAttempt.submitted_at).limit(200)).all()
    return [{"segment_attempt_id": str(sa.id), "attempt_id": str(_attempt_id_for(sa)),
             "student": sa.dialogue_attempt.user.full_name, "dialogue": sa.dialogue_attempt.dialogue.title,
             "segment_number": sa.segment_number, "scoring_status": sa.scoring_status.value,
             "reason": _review_reason(sa) or ("Pronunciation flagged" if any(e.needs_review for e in sa.language_quality_errors)
                                            else "Needs review"),
             "submitted_at": sa.submitted_at.isoformat() if sa.submitted_at else None} for sa in rows]


@router.get("/attempts/{attempt_id}")
def attempt_detail(attempt_id: uuid.UUID, cu: CurrentUser = Depends(require_staff), db: Session = Depends(get_db)):
    ref = svc.resolve(db, attempt_id, cu.user, allow_admin=True)
    owner = db.get(User, ref.user_id)
    data = attempt_results(db, ref, admin=True) if ref.status.value != "In Progress" else {
        "id": str(ref.id), "kind": ref.kind, "status": ref.status.value, "dialogues": []}
    data["student"] = {"id": str(owner.id), "name": owner.full_name, "email": owner.email,
                       "subscription_status": owner.subscription_status.value, "flagged": owner.flagged}
    data["integrity_events"] = [e for da in ref.dialogue_attempts for e in (da.integrity_events or [])]
    data["script_warnings"] = _script_warnings(db, [sa.id for da in ref.dialogue_attempts for sa in da.segment_attempts])
    return data


def _script_warnings(db: Session, sa_ids: list[uuid.UUID]) -> dict[str, str]:
    """Segments whose latest transcript is still in the wrong writing system after the retry (e.g. Punjabi heard as
    Hindi): segment attempt id -> the script it came out in. The score of such a segment should be checked by ear."""
    if not sa_ids:
        return {}
    latest: dict[uuid.UUID, AIScoringRun] = {}
    for r in db.scalars(select(AIScoringRun).where(AIScoringRun.segment_attempt_id.in_(sa_ids),
                                                   AIScoringRun.kind == "stt").order_by(AIScoringRun.created_at)):
        latest[r.segment_attempt_id] = r
    out = {}
    for sa_id, r in latest.items():
        check = (r.processed_result or {}).get("script_check") or {}
        if check.get("script_mismatch"):
            out[str(sa_id)] = str(check.get("first_try_script") or "another script")
    return out


@router.get("/segment-attempts/{sa_id}/runs")
def runs(sa_id: uuid.UUID, cu: CurrentUser = Depends(require_staff), db: Session = Depends(get_db)):
    _segment_or_404(db, sa_id, cu)
    rows = db.scalars(select(AIScoringRun).where(AIScoringRun.segment_attempt_id == sa_id).order_by(AIScoringRun.created_at)).all()
    return [{"id": str(r.id), "kind": r.kind, "provider": r.provider, "model": r.model, "prompt_version": r.prompt_version,
             "status": r.status.value, "error_message": r.error_message, "request_data": r.request_data,
             "raw_response": r.raw_response, "processed_result": r.processed_result,
             "created_at": r.created_at.isoformat(), "completed_at": r.completed_at.isoformat() if r.completed_at else None}
            for r in rows]


def _segment_or_404(db: Session, sa_id: uuid.UUID, cu: CurrentUser) -> SegmentAttempt:
    sa = db.get(SegmentAttempt, sa_id)
    if not sa or not teachers.manages(cu.user, sa.dialogue_attempt.user):
        raise HTTPException(404, "Segment attempt not found")
    return sa


ITEM_MODELS = {"accuracy": AccuracyCompletenessEvaluation, "language": LanguageQualityError, "fluency": FluencyError}


class OverrideIn(BaseModel):
    target_type: str = Field(pattern="^(accuracy|language|fluency)$")
    target_id: uuid.UUID
    revised_deduction: float = Field(ge=0, le=10)
    notes: str = Field(min_length=3, max_length=2000)


@router.post("/segment-attempts/{sa_id}/override")
def override(sa_id: uuid.UUID, body: OverrideIn, cu: CurrentUser = Depends(require_staff), db: Session = Depends(get_db)):
    sa = _segment_or_404(db, sa_id, cu)
    item = db.get(ITEM_MODELS[body.target_type], body.target_id)
    if not item or item.segment_attempt_id != sa.id:
        raise HTTPException(404, "Item not found in this segment")
    records.add_review(db, sa, cu.id, body.target_type, item.id, item.deduction, body.revised_deduction, body.notes.strip())
    records.recalc_all(db, sa)
    db.commit()
    return segment_result(sa, admin=True)


class ManualItemIn(BaseModel):
    criterion: str = Field(pattern="^(insertion|language|fluency)$")
    type: str = ""
    student_text: str = ""
    suggested_version: str = ""
    explanation: str = Field(min_length=3, max_length=2000)
    notes: str = Field(default="", max_length=2000)


@router.post("/segment-attempts/{sa_id}/items")
def add_item(sa_id: uuid.UUID, body: ManualItemIn, cu: CurrentUser = Depends(require_staff), db: Session = Depends(get_db)):
    """A teacher adds an error the AI missed. Its deduction comes from config like any other item."""
    sa = _segment_or_404(db, sa_id, cu)
    try:
        if body.criterion == "insertion":
            row = AccuracyCompletenessEvaluation(segment_attempt_id=sa.id, evaluation_type=EvaluationType.INSERTION,
                                                 result=AccuracyResult.INSERTION, student_meaning=body.student_text,
                                                 explanation=body.explanation, confidence=1.0,
                                                 detection_method=DetectionMethod.MANUAL)
        elif body.criterion == "language":
            row = LanguageQualityError(segment_attempt_id=sa.id, language_id=sa.target_language_id,
                                       error_type=LanguageQualityType(body.type), student_text=body.student_text,
                                       suggested_version=body.suggested_version, explanation=body.explanation,
                                       detection_method=DetectionMethod.MANUAL, confidence=1.0)
        else:
            row = FluencyError(segment_attempt_id=sa.id, language_id=sa.target_language_id, error_type=FluencyType(body.type),
                               transcript_excerpt=body.student_text, explanation=body.explanation,
                               detection_method=DetectionMethod.MANUAL, confidence=1.0)
    except ValueError as e:
        raise HTTPException(400, f"Unknown type {body.type!r}") from e
    db.add(row)
    db.flush()
    records.add_review(db, sa, cu.id, body.criterion if body.criterion != "insertion" else "accuracy", None, 0, 0,
                       body.notes or f"Added {body.criterion} item: {body.explanation}")
    records.recalc_all(db, sa)
    db.commit()
    return segment_result(sa, admin=True)


class InvalidIn(BaseModel):
    invalid: bool
    notes: str = Field(default="", max_length=2000)


@router.post("/segment-attempts/{sa_id}/invalid")
def set_invalid(sa_id: uuid.UUID, body: InvalidIn, cu: CurrentUser = Depends(require_staff), db: Session = Depends(get_db)):
    """Tag an answer as invalid (indirect speech), or clear the tag the AI set. The marks follow from it."""
    sa = _segment_or_404(db, sa_id, cu)
    if not sa.audio_user:
        raise HTTPException(409, "This segment was not answered")
    before = sa.total_deduction
    sa.invalid_reason = (sa.invalid_reason or records.INDIRECT_SPEECH_RULE) if body.invalid else ""
    review = records.add_review(db, sa, cu.id, "invalid", None, before, before, body.notes.strip()
                                or ("Marked invalid (indirect speech)" if body.invalid else "Invalid tag removed"))
    records.recalc_all(db, sa)
    review.revised_deduction = sa.total_deduction
    db.commit()
    return segment_result(sa, admin=True)


class ReviewedIn(BaseModel):
    notes: str = Field(default="", max_length=2000)


@router.post("/segment-attempts/{sa_id}/reviewed")
def mark_reviewed(sa_id: uuid.UUID, body: ReviewedIn, cu: CurrentUser = Depends(require_staff), db: Session = Depends(get_db)):
    sa = _segment_or_404(db, sa_id, cu)
    records.add_review(db, sa, cu.id, "segment", None, sa.total_deduction, sa.total_deduction, body.notes or "Reviewed")
    for e in sa.language_quality_errors:
        e.needs_review = False
    if sa.scoring_status == ScoringStatus.FAILED:
        # The teacher has scored this segment by hand (items added/overridden): count it as scored and re-total.
        sa.scoring_status = ScoringStatus.COMPLETED
        records.recalc_segment(db, sa)
        sa.dialogue_attempt.finished_at = None
        if sa.dialogue_attempt.mock_test_attempt:
            sa.dialogue_attempt.mock_test_attempt.finished_at = None
        db.commit()
        finalize(sa.id)
        db.refresh(sa)
        return segment_result(sa, admin=True)
    records.recalc_all(db, sa)
    db.commit()
    return segment_result(sa, admin=True)


@router.post("/segment-attempts/{sa_id}/rescore")
def rescore(sa_id: uuid.UUID, cu: CurrentUser = Depends(require_staff), db: Session = Depends(get_db)):
    sa = _segment_or_404(db, sa_id, cu)
    if sa.dialogue_attempt.status.value == "In Progress":
        raise HTTPException(409, "The attempt has not been submitted")
    rescore_segment(db, sa)
    db.commit()
    return {"ok": True}
