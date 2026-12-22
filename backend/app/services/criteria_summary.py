"""One- or two-sentence summary per criterion (Accuracy, Language Quality, Fluency, Repeats) for the results page.

Built by code from the errors already found and the marks already taken off, so it always agrees with the
detailed feedback. Wording and band limits are in config/feedback.yaml.
"""
from collections import Counter

from ..models import DialogueAttempt, ScoringStatus
from ..settings import feedback_config, scoring_config
from .scoring.engine import penalised_repeats

# (summary key, dialogue deduction field, segment error lists and how to read each record's type)
_CRITERIA = (
    ("accuracy", "accuracy_completeness_deduction", (("accuracy_evaluations", lambda r: r.result.value),)),
    ("language", "language_quality_deduction", (("language_quality_errors", lambda r: r.error_type.value),)),
    ("fluency", "fluency_deduction", (("fluency_errors", lambda r: r.error_type.value),)),
)


def _fill(text: str, count: int, **extra) -> str:
    return text.format(count=count, s="" if count == 1 else "s", **extra)


def _band(per_dialogue: float, bands: dict) -> str:
    for name in ("strong", "good", "fair"):
        if per_dialogue <= float(bands[name]) + 1e-9:
            return name
    return "weak"


def shown_deduction(da: DialogueAttempt, field: str) -> float:
    """Marks lost in one criterion, without segments still waiting for a teacher: what the AI made of those may be wrong."""
    if any(sa.scoring_status == ScoringStatus.FAILED for sa in da.segment_attempts):
        return round(sum(getattr(sa, field) or 0 for sa in da.segment_attempts
                         if sa.scoring_status != ScoringStatus.FAILED), 2)
    return getattr(da, field) or 0


def criteria_summary(das: list[DialogueAttempt]) -> dict:
    """Summary text per criterion over the given dialogue attempts (one for practice, two for a mock test)."""
    cfg = feedback_config()
    n = max(1, len(das))
    out = {}
    # A segment waiting for a teacher has no result to comment on yet.
    segments = [sa for d in das for sa in d.segment_attempts if sa.scoring_status != ScoringStatus.FAILED]
    invalid = sum(1 for sa in segments if sa.invalid_reason)
    answered = sum(1 for sa in segments if sa.audio_user and (sa.transcript_user or "").strip())
    too_little = bool(segments) and answered / len(segments) < float(cfg["min_answered_share"])
    for key, field, sources in _CRITERIA:
        text = cfg[key]
        deduction = sum(shown_deduction(d, field) for d in das)
        kinds = Counter(kind(r) for sa in segments if not sa.invalid_reason for attr, kind in sources
                        for r in getattr(sa, attr) if (r.deduction or 0) > 0)
        if too_little and key in ("language", "fluency"):
            out[key] = {"band": "not_enough", "error_count": sum(kinds.values()),
                        "text": text["not_enough"].format(answered=answered, total=len(segments))}
            continue
        band = _band(deduction / n, cfg["bands"])
        tip = text["strong_tip"]
        if kinds:
            # Most frequent kind of error; ties go to the order the tips are listed in the config.
            order = list(text["tips"])
            top, count = max(kinds.items(), key=lambda kv: (kv[1], -order.index(kv[0]) if kv[0] in order else -99))
            if top in text["tips"]:
                tip = _fill(text["tips"][top], count)
        if key == "accuracy" and invalid:
            tip = _fill(text["invalid_tip"], invalid)
        out[key] = {"band": band, "error_count": sum(kinds.values()),
                    "text": f"{text[band]} {tip}"}

    repeats = sum(d.total_repeats for d in das)
    penalised = sum(penalised_repeats(d.total_repeats, scoring_config()) for d in das)
    rt = cfg["repeats"]
    key = "none" if repeats == 0 else "penalised" if penalised else "free"
    out["repeats"] = {"count": repeats, "penalised": penalised, "text": _fill(rt[key], repeats, penalised=penalised)}
    return out
