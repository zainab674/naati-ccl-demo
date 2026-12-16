"""Transcripts in the wrong writing system (client: Punjabi came back as Hindi) are retried and flagged."""
from types import SimpleNamespace

from sqlalchemy import select

from app.models import AIScoringRun, SegmentAttempt
from app.services import stt, stt_language
from app.services.scoring import transcribe as transcribe_mod
from app.services.scoring.transcribe import transcribe_segment

from .factories import make_dialogue
from app.services.media_pipeline import run_ffmpeg

PUNJABI = "ਮੈਨੂੰ ਸਿਰ ਦਰਦ ਹੈ"
HINDI = "मुझे सिर दर्द है"


def _lang(code, stt_code=""):
    return SimpleNamespace(code=code, stt_code=stt_code)


def test_hint_falls_back_to_a_known_code():
    assert stt_language.hint(_lang("pa", "pa")) == "pa"
    assert stt_language.hint(_lang("pa")) == "pa"        # no stt_code set in the admin: still a hint
    assert stt_language.hint(_lang("fil")) is None        # not a Whisper code: let Whisper detect


def test_wrong_script_detection():
    pa = _lang("pa", "pa")
    assert stt_language.wrong_script(PUNJABI, pa) is None
    assert stt_language.wrong_script(HINDI, pa) == "devanagari"
    assert stt_language.wrong_script("I have a headache", pa) is None   # English: not a script question
    assert stt_language.wrong_script(f"{PUNJABI} appointment", pa) is None
    assert stt_language.wrong_script(HINDI, _lang("hi", "hi")) is None
    assert stt_language.wrong_script(HINDI, _lang("fil", "tl")) is None  # not configured: no check


class FakeSTT(stt.STTProvider):
    name = "groq"  # stands in for Groq: the per-language model names in config/stt.yaml are Groq's

    def __init__(self, texts):
        self.texts, self.calls = list(texts), []

    def transcribe(self, audio, language, prompt="", model=None):
        self.calls.append({"language": language, "prompt": prompt, "model": model})
        text = self.texts.pop(0)
        return stt.Transcript(text=text, words=[], language=language, provider="fake", model=model or "default")


def _recorded_segment(student_client, db, tmp_path):
    d = make_dialogue(db, is_free=True, segments=1)
    aid = student_client.post("/api/attempts", json={"dialogue_id": str(d.id)}).json()["id"]
    sid = student_client.get(f"/api/attempts/{aid}/state").json()["dialogues"][0]["segments"][0]["segment_attempt_id"]
    student_client.post(f"/api/attempts/{aid}/segments/{sid}/play")
    webm = tmp_path / "a.webm"
    run_ffmpeg(["-f", "lavfi", "-i", "sine=frequency=500:duration=1", "-c:a", "libopus", str(webm)])
    student_client.post(f"/api/attempts/{aid}/segments/{sid}/recording",
                        files={"audio": ("a.webm", webm.read_bytes(), "audio/webm")})
    return db.scalar(select(SegmentAttempt).where(SegmentAttempt.id == sid))


def _as_punjabi(monkeypatch, fake):
    """The factory dialogue is English <-> Filipino; treat its target language as configured like Punjabi."""
    cfg = {"script": "gurmukhi", "model": "whisper-large-v3", "prompt": "ਇਹ ਪੰਜਾਬੀ ਵਿੱਚ ਗੱਲਬਾਤ ਹੈ।"}
    monkeypatch.setattr(stt_language, "settings_for", lambda lang: cfg)
    monkeypatch.setattr(transcribe_mod, "get_stt", lambda mock_text="": fake)


def test_wrong_script_is_retried_with_the_priming_prompt(student_client, db, tmp_path, monkeypatch):
    sa = _recorded_segment(student_client, db, tmp_path)
    fake = FakeSTT([HINDI, PUNJABI])
    _as_punjabi(monkeypatch, fake)
    t, _ = transcribe_segment(db, sa, tmp_path / "work")
    assert t.text == PUNJABI
    assert fake.calls[0] == {"language": "tl", "prompt": "", "model": "whisper-large-v3"}
    assert fake.calls[1]["prompt"].startswith("ਇਹ")
    run = db.scalar(select(AIScoringRun).where(AIScoringRun.kind == "stt"))
    assert run.processed_result["script_check"] == {"first_try_script": "devanagari", "retried": True,
                                                    "script_mismatch": False}


def test_still_wrong_after_retry_is_flagged(student_client, db, tmp_path, monkeypatch):
    sa = _recorded_segment(student_client, db, tmp_path)
    _as_punjabi(monkeypatch, FakeSTT([HINDI, HINDI]))
    t, _ = transcribe_segment(db, sa, tmp_path / "work")
    assert t.text == HINDI
    run = db.scalar(select(AIScoringRun).where(AIScoringRun.kind == "stt"))
    assert run.processed_result["script_check"]["script_mismatch"] is True
