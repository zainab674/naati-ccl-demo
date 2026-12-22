"""Per-criterion summaries on the results page: band from marks lost, tip from the most frequent error."""
from types import SimpleNamespace as NS

from app.models import ScoringStatus
from app.services.criteria_summary import criteria_summary


def _err(kind: str, deduction: float = 1.0, field: str = "error_type"):
    return NS(**{field: NS(value=kind), "deduction": deduction})


def _seg(answered=True, **kw):
    return NS(**{"accuracy_evaluations": [], "language_quality_errors": [], "fluency_errors": [], "invalid_reason": "",
                 "scoring_status": ScoringStatus.COMPLETED, "audio_user": "a.webm" if answered else "",
                 "transcript_user": "hello" if answered else "", **kw})


def _dialogue(acc=0.0, lang=0.0, flu=0.0, repeats=0, accuracy=(), language=(), fluency=()):
    seg = _seg(accuracy_evaluations=list(accuracy), language_quality_errors=list(language), fluency_errors=list(fluency))
    return NS(accuracy_completeness_deduction=acc, language_quality_deduction=lang, fluency_deduction=flu,
              total_repeats=repeats, segment_attempts=[seg])


def test_clean_attempt_gets_strong_summaries():
    s = criteria_summary([_dialogue(accuracy=[_err("Correct", 0, "result")])])
    assert {s[k]["band"] for k in ("accuracy", "language", "fluency")} == {"strong"}
    assert s["accuracy"]["error_count"] == 0 and s["accuracy"]["text"].startswith("You transferred all")
    assert s["repeats"]["count"] == 0 and s["repeats"]["text"].startswith("No repeat requests")


def test_tip_names_most_frequent_error_and_ignores_zeroed_ones():
    d = _dialogue(acc=2, lang=7, flu=1, repeats=3,
                  accuracy=[_err("Distortion", 1, "result"), _err("Distortion", 1, "result"), _err("Omission", 0, "result")],
                  language=[_err("Grammar"), _err("Grammar"), _err("Register")],
                  fluency=[_err("Hesitation", 0.5), _err("Pause", 0.5), _err("Pause", 0)])
    s = criteria_summary([d])
    assert s["accuracy"]["band"] == "good" and "2 distortions" in s["accuracy"]["text"]
    assert s["language"]["band"] == "weak" and "2 grammar errors" in s["language"]["text"]
    # Tie between Pause and Hesitation (one costly each): the order in feedback.yaml decides.
    assert s["fluency"]["band"] == "good" and "(1 long pause)" in s["fluency"]["text"]
    assert s["repeats"] == {"count": 3, "penalised": 2, "text": s["repeats"]["text"]}
    assert s["repeats"]["text"].startswith("3 repeat requests, 2 beyond the free allowance")


def test_mock_test_bands_average_over_dialogues():
    s = criteria_summary([_dialogue(acc=4, repeats=1), _dialogue(acc=0, repeats=0)])
    assert s["accuracy"]["band"] == "good"  # 4 marks over two dialogues is 2 per dialogue
    assert s["repeats"]["text"].startswith("1 repeat request,") and "within the free allowance" in s["repeats"]["text"]


def test_too_few_answers_to_judge_language_and_fluency():
    """Client bug list, item 8: "smooth and clear" was shown with 9 of 14 segments unanswered."""
    d = _dialogue()
    d.segment_attempts = [_seg() for _ in range(5)] + [_seg(answered=False) for _ in range(9)]
    s = criteria_summary([d])
    assert s["fluency"]["band"] == s["language"]["band"] == "not_enough"
    assert "5" in s["fluency"]["text"] and "14" in s["fluency"]["text"] and "smooth" not in s["fluency"]["text"].lower()
    d.segment_attempts = [_seg() for _ in range(7)] + [_seg(answered=False) for _ in range(7)]
    assert criteria_summary([d])["fluency"]["band"] == "strong"
