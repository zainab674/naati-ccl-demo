import pytest

from app.services import stt
from app.services.media_pipeline import probe_duration, run_ffmpeg
from app.settings import get_settings

VERBOSE = {
    "text": " Ang appointment mo ay sa Martes. ", "language": "tagalog",
    "words": [{"word": "Ang", "start": 0.8, "end": 1.0}, {"word": "appointment", "start": 1.0, "end": 1.6}],
    "segments": [{"avg_logprob": -0.2, "no_speech_prob": 0.01}, {"avg_logprob": -0.4, "no_speech_prob": 0.05}],
}


def test_parse_verbose_json():
    t = stt.parse_verbose_json(VERBOSE, "groq", "whisper-large-v3-turbo")
    assert t.text == "Ang appointment mo ay sa Martes." and t.language == "tl"
    assert t.words[1] == {"word": "appointment", "start": 1.0, "end": 1.6}
    assert 0.7 < t.confidence < 0.8 and t.no_speech_prob == 0.05


def test_normalise_audio(tmp_path):
    src = tmp_path / "in.webm"
    run_ffmpeg(["-f", "lavfi", "-i", "sine=frequency=500:duration=1.5", "-c:a", "libopus", str(src)])
    out = stt.normalise_audio(src, tmp_path / "out.flac")
    assert abs(probe_duration(out) - 1.5) < 0.1


@pytest.fixture
def groq_settings():
    s = get_settings()
    saved = (s.stt_provider, s.groq_api_key, s.stt_model, s.stt_fallback_model)
    s.stt_provider, s.groq_api_key = "groq", "gsk_test"
    yield s
    s.stt_provider, s.groq_api_key, s.stt_model, s.stt_fallback_model = saved


def test_groq_uses_turbo_then_fallback(groq_settings, monkeypatch, tmp_path):
    calls = []

    def fake_call(self, model, audio, language, prompt):
        calls.append((model, language))
        if model == "whisper-large-v3-turbo":
            raise stt.STTError("Groq error 503: overloaded")
        return stt.parse_verbose_json(VERBOSE, "groq", model)

    monkeypatch.setattr(stt.GroqProvider, "_call", fake_call)
    provider = stt.get_stt()
    assert isinstance(provider, stt.GroqProvider)
    t = provider.transcribe(tmp_path / "a.flac", "tl")
    assert calls == [("whisper-large-v3-turbo", "tl"), ("whisper-large-v3", "tl")] and t.model == "whisper-large-v3"


def test_groq_request_shape(groq_settings, monkeypatch, tmp_path):
    import openai

    captured = {}

    class FakeTranscriptions:
        def create(self, **kwargs):
            captured.update(kwargs)
            return type("R", (), {"model_dump": lambda self: VERBOSE})()

    class FakeClient:
        def __init__(self, **kw):
            captured["base_url"] = kw["base_url"]
            self.audio = type("A", (), {"transcriptions": FakeTranscriptions()})()

    monkeypatch.setattr(openai, "OpenAI", FakeClient)
    audio = tmp_path / "a.flac"
    audio.write_bytes(b"fLaC")
    t = stt.GroqProvider().transcribe(audio, "tl", prompt="Martes")
    assert captured["model"] == "whisper-large-v3-turbo" and captured["language"] == "tl"
    assert captured["timestamp_granularities"] == ["word", "segment"] and captured["response_format"] == "verbose_json"
    assert "groq.com" in captured["base_url"] and t.words


@pytest.fixture
def openai_settings():
    s = get_settings()
    saved = (s.stt_provider, s.groq_api_key, s.openai_api_key)
    s.stt_provider, s.groq_api_key, s.openai_api_key = "auto", "", "sk-test"
    yield s
    s.stt_provider, s.groq_api_key, s.openai_api_key = saved


def test_openai_stt_request_shape(openai_settings, monkeypatch, tmp_path):
    import openai

    captured = {}

    class FakeTranscriptions:
        def create(self, **kwargs):
            captured.update(kwargs)
            return type("R", (), {"model_dump": lambda self: VERBOSE})()

    class FakeClient:
        def __init__(self, **kw):
            captured["base_url"], captured["api_key"] = kw["base_url"], kw["api_key"]
            self.audio = type("A", (), {"transcriptions": FakeTranscriptions()})()

    monkeypatch.setattr(openai, "OpenAI", FakeClient)
    audio = tmp_path / "a.flac"
    audio.write_bytes(b"fLaC")
    provider = stt.get_stt()  # auto picks OpenAI when only the OpenAI key is set
    assert isinstance(provider, stt.OpenAIProvider) and provider.model_name() == "whisper-1"
    t = provider.transcribe(audio, "tl")
    assert captured["model"] == "whisper-1" and captured["base_url"] is None and captured["api_key"] == "sk-test"
    assert captured["timestamp_granularities"] == ["word", "segment"]
    assert t.provider == "openai" and t.model == "whisper-1" and t.words


AAI_DONE = {"id": "t1", "status": "completed", "text": "Pakidala po ang inyong Medicare Card.", "language_code": "tl",
            "confidence": 0.8598, "speech_model_used": "universal-2",
            "words": [{"text": "Pakidala", "start": 31, "end": 571, "confidence": 0.85},
                      {"text": "po", "start": 571, "end": 731, "confidence": 0.96}]}


def test_parse_assemblyai_converts_ms_to_seconds():
    t = stt.parse_assemblyai(AAI_DONE, "tl")
    assert t.provider == "assemblyai" and t.model == "universal-2" and t.language == "tl" and t.confidence == 0.86
    assert t.words[0] == {"word": "Pakidala", "start": 0.031, "end": 0.571}


@pytest.fixture
def aai_settings():
    s = get_settings()
    saved = (s.stt_provider, s.stt_backup_provider, s.groq_api_key, s.openai_api_key, s.assemblyai_api_key,
             s.assemblyai_poll_seconds)
    s.stt_provider, s.stt_backup_provider, s.groq_api_key = "auto", "auto", ""
    s.openai_api_key, s.assemblyai_api_key, s.assemblyai_poll_seconds = "sk-test", "aai-test", 0
    yield s
    (s.stt_provider, s.stt_backup_provider, s.groq_api_key, s.openai_api_key, s.assemblyai_api_key,
     s.assemblyai_poll_seconds) = saved


def fake_assemblyai(monkeypatch, final: dict, seen: list):
    import httpx

    def handler(request: httpx.Request):
        seen.append((request.method, request.url.path, request.headers.get("authorization")))
        if request.url.path == "/v2/upload":
            return httpx.Response(200, json={"upload_url": "https://cdn.example/u1"})
        if request.method == "POST":
            seen.append(("body", __import__("json").loads(request.content)))
            return httpx.Response(200, json={"id": "t1", "status": "queued"})
        polls = sum(1 for s in seen if s[:2] == ("GET", "/v2/transcript/t1"))
        return httpx.Response(200, json=final if polls > 1 else {"id": "t1", "status": "processing"})

    real = httpx.Client
    monkeypatch.setattr(httpx, "Client", lambda **kw: real(transport=httpx.MockTransport(handler), **kw))


def test_assemblyai_upload_submit_poll(aai_settings, monkeypatch, tmp_path):
    seen = []
    fake_assemblyai(monkeypatch, AAI_DONE, seen)
    audio = tmp_path / "a.flac"
    audio.write_bytes(b"fLaC")
    t = stt.AssemblyAIProvider().transcribe(audio, "tl")
    assert t.text.startswith("Pakidala") and t.words[1]["start"] == 0.571
    assert seen[0] == ("POST", "/v2/upload", "aai-test")
    body = next(s[1] for s in seen if s[0] == "body")
    assert body["language_code"] == "tl" and body["audio_url"] == "https://cdn.example/u1"


def test_assemblyai_job_error_is_not_retryable(aai_settings, monkeypatch, tmp_path):
    fake_assemblyai(monkeypatch, {"id": "t1", "status": "error", "error": "no spoken audio"}, [])
    audio = tmp_path / "a.flac"
    audio.write_bytes(b"fLaC")
    with pytest.raises(stt.STTError) as e:
        stt.AssemblyAIProvider().transcribe(audio, "tl")
    assert "no spoken audio" in str(e.value) and not e.value.retryable


def test_assemblyai_is_backup_when_openai_fails(aai_settings, monkeypatch, tmp_path):
    def openai_down(self, model, audio, language, prompt):
        raise stt.STTError("OpenAI error 503: overloaded")

    monkeypatch.setattr(stt.OpenAIProvider, "_call", openai_down)
    monkeypatch.setattr(stt.AssemblyAIProvider, "transcribe",
                        lambda self, audio, language, prompt="": stt.parse_assemblyai(AAI_DONE, language))
    provider = stt.get_stt()
    assert isinstance(provider, stt.FallbackProvider) and provider.name == "openai"
    assert provider.model_name() == "whisper-1"
    t = provider.transcribe(tmp_path / "a.flac", "tl")
    assert t.provider == "assemblyai" and "503" in t.fallback_reason


def test_backup_not_used_when_main_works(aai_settings, monkeypatch, tmp_path):
    monkeypatch.setattr(stt.OpenAIProvider, "_call",
                        lambda self, model, audio, language, prompt: stt.parse_verbose_json(VERBOSE, "openai", model))

    def must_not_run(*a, **k):
        raise AssertionError("backup called")

    monkeypatch.setattr(stt.AssemblyAIProvider, "transcribe", must_not_run)
    t = stt.get_stt().transcribe(tmp_path / "a.flac", "tl")
    assert t.provider == "openai" and t.fallback_reason is None


def test_both_providers_fail(aai_settings, monkeypatch, tmp_path):
    def down(name, retryable):
        def f(*a, **k):
            raise stt.STTError(f"{name} down", retryable=retryable)
        return f

    monkeypatch.setattr(stt.OpenAIProvider, "_call", down("OpenAI", False))
    monkeypatch.setattr(stt.AssemblyAIProvider, "transcribe", down("AssemblyAI", True))
    with pytest.raises(stt.STTError) as e:
        stt.get_stt().transcribe(tmp_path / "a.flac", "tl")
    assert "OpenAI down" in str(e.value) and "AssemblyAI down" in str(e.value) and e.value.retryable


def test_backup_can_be_turned_off(aai_settings):
    aai_settings.stt_backup_provider = "none"
    assert isinstance(stt.get_stt(), stt.OpenAIProvider)


def test_mock_provider():
    t = stt.MockProvider("one two three").transcribe(None, "tl")
    assert t.provider == "mock" and t.words[0]["start"] == 1.0 and len(t.words) == 3


def test_transcribe_segment_stores_transcript_and_run(student_client, db, tmp_path):
    from sqlalchemy import select

    from app.models import AIScoringRun, SegmentAttempt
    from app.services.scoring.transcribe import transcribe_segment

    from .factories import make_dialogue

    d = make_dialogue(db, is_free=True, segments=1)
    aid = student_client.post("/api/attempts", json={"dialogue_id": str(d.id)}).json()["id"]
    sid = student_client.get(f"/api/attempts/{aid}/state").json()["dialogues"][0]["segments"][0]["segment_attempt_id"]
    student_client.post(f"/api/attempts/{aid}/segments/{sid}/play")
    webm = tmp_path / "a.webm"
    run_ffmpeg(["-f", "lavfi", "-i", "sine=frequency=500:duration=1", "-c:a", "libopus", str(webm)])
    student_client.post(f"/api/attempts/{aid}/segments/{sid}/recording", files={"audio": ("a.webm", webm.read_bytes(), "audio/webm")})
    sa = db.scalar(select(SegmentAttempt).where(SegmentAttempt.id == sid))
    t, flac = transcribe_segment(db, sa, tmp_path / "work")
    assert flac.exists() and t.provider == "mock" and t.text == "Reference 1.1 Reference 1.2"
    db.refresh(sa)
    assert sa.transcript_user == t.text and sa.stt_words and sa.stt_provider == "mock"
    run = db.scalar(select(AIScoringRun).where(AIScoringRun.kind == "stt"))
    assert run.status.value == "Success" and run.request_data["language"] == "tl"
