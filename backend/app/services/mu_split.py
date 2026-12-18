"""Background job: the AI splits an imported segment into Meaning Units, using the script's model answer for the
references. The result is a draft (mu_status "ai_draft") until a teacher reviews and saves it in the dialogue editor;
a dialogue cannot be published while any active segment is not reviewed."""
import logging
import uuid

from sqlalchemy.orm import Session, object_session

from ..db import SessionLocal
from ..jobs import enqueue, handler, on_failure
from ..models import MeaningUnit, Segment
from .ai import meaning_units

log = logging.getLogger("mu_split")
JOB_KIND = "split_meaning_units"


def enqueue_split(db: Session, seg: Segment) -> None:
    seg.mu_status, seg.mu_error = "ai_pending", ""
    enqueue(db, JOB_KIND, {"segment_id": str(seg.id), "transcript": seg.transcript,
                           "model_answer": seg.model_answer})


def replace_with(seg: Segment, items: list[dict]) -> None:
    """Deactivate the segment's meaning units (attempts reference them) and add the new ones, numbered 1..n."""
    # Old units keep their rows; any whose number the new list needs moves above the highest number in use.
    free = max([m.meaning_unit_number for m in seg.meaning_units] + [len(items)]) + 1
    for mu in seg.meaning_units:
        mu.active = False
        if mu.meaning_unit_number <= len(items):
            mu.meaning_unit_number, free = free, free + 1
    object_session(seg).flush()
    for i, item in enumerate(items, start=1):
        mu = MeaningUnit(segment_id=seg.id, meaning_unit_number=i, meaning=item["meaning"],
                         reference_interpretation=item.get("reference_interpretation", ""),
                         reference_language_id=seg.target_language_id, weight=1, active=True)
        seg.meaning_units.append(mu)


@handler(JOB_KIND)
def split_segment(payload: dict) -> None:
    with SessionLocal() as db:
        seg = db.get(Segment, uuid.UUID(payload["segment_id"]))
        # Skip when a teacher already took over, or the text changed again (a newer job does that version).
        if not seg or seg.mu_status != "ai_pending" or seg.transcript != payload.get("transcript", seg.transcript) \
                or seg.model_answer != payload.get("model_answer", seg.model_answer):
            return
        result = meaning_units.split(seg)  # raises on a model error; the job queue retries
        db.refresh(seg)
        if seg.mu_status != "ai_pending":
            return
        replace_with(seg, result["meaning_units"])
        seg.mu_status, seg.mu_error = "ai_draft", ""
        seg.dialogue.version += 1
        db.commit()
        log.info("meaning units drafted: %s segment %s (%s)", seg.dialogue.key, seg.segment_number, result["model"])


@on_failure(JOB_KIND)
def split_failed(payload: dict, error: str) -> None:
    with SessionLocal() as db:
        seg = db.get(Segment, uuid.UUID(payload["segment_id"]))
        if seg and seg.mu_status == "ai_pending":
            seg.mu_status, seg.mu_error = "ai_failed", error.splitlines()[0][:500]
            db.commit()
