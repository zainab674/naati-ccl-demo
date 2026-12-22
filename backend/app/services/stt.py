"""Speech-to-text behind one interface. Groq Whisper Large V3 Turbo by default (word timestamps), with a fallback
model from env; "mock" for development without keys (clearly labelled as such in results)."""
import logging
import math
import time
from dataclasses import dataclass, field
from pathlib import Path

from ..settings import get_settings
from .media_pipeline import run_ffmpeg

log = logging.getLogger("stt")


class STTError(RuntimeError):
    def __init__(self, message: str, retryable: bool = True):
        super().__init__(message)
        self.retryable = retryable


@dataclass
class Transcript:
    text: str
    words: list[dict] = field(default_factory=list)  # [{"word", "start", "end"}] seconds from recording start
    language: str | None = None
    confidence: float | None = None                  # 0..1 from Whisper avg_logprob
    no_speech_prob: float | None = None
    provider: str = ""
    model: str = ""
    raw: dict = field(default_factory=dict)
    fallback_reason: str | None = None               # set when the backup provider answered instead of the main one
    wrong_script: str | None = None                  # the script it came out in, when no try gave the language's own


def normalise_audio(src: Path, dest: Path) -> Path:
    """Any browser recording -> 16 kHz mono FLAC (small, exact duration, what Whisper resamples to anyway)."""
    run_ffmpeg(["-i", str(src), "-vn", "-ac", "1", "-ar", "16000", "-c:a", "flac", str(dest)])
    return dest


class STTProvider:
    name = "base"

    def transcribe(self, audio: Path, language: str | None, prompt: str = "", model: str | None = None) -> Transcript:
        """model: a per-language model to try first (config/stt.yaml); providers without model choice ignore it."""
        raise NotImplementedError

    def model_name(self) -> str:
        return "mock"


class GroqProvider(STTProvider):
    """Whisper over an OpenAI-compatible API. Groq by default; OpenAIProvider reuses it with OpenAI's endpoint."""
    name = "groq"
    label = "Groq"
    base_url: str | None = "https://api.groq.com/openai/v1"

    def _api_key(self) -> str:
        return get_settings().groq_api_key

    def _models(self) -> tuple[str, str]:
        s = get_settings()
        return s.stt_model, s.stt_fallback_model

    def model_name(self) -> str:
        return self._models()[0]

    def _call(self, model: str, audio: Path, language: str | None, prompt: str) -> Transcript:
        import openai

        client = openai.OpenAI(api_key=self._api_key(), base_url=self.base_url, max_retries=1, timeout=120)
        kwargs = {"model": model, "response_format": "verbose_json", "timestamp_granularities": ["word", "segment"],
                  "temperature": 0}
        if language:
            kwargs["language"] = language
        if prompt:
            kwargs["prompt"] = prompt[:800]  # vocabulary hint only (names, terms); never the expected answer
        try:
            with audio.open("rb") as f:
                result = client.audio.transcriptions.create(file=(audio.name, f), **kwargs)
        except openai.RateLimitError as e:
            raise STTError(f"{self.label} rate limited: {e}") from e
        except openai.APIStatusError as e:
            raise STTError(f"{self.label} error {e.status_code}: {e.message}", retryable=e.status_code >= 500) from e
        except openai.APIConnectionError as e:
            raise STTError(f"Could not reach {self.label}: {e}") from e
        data = result.model_dump() if hasattr(result, "model_dump") else dict(result)
        return parse_verbose_json(data, self.name, model)

    def transcribe(self, audio, language, prompt="", model=None):
        default, fallback = self._models()
        model = model or default
        if fallback == model:
            # A language set to use the fallback model first (config/stt.yaml, e.g. Punjabi on whisper-large-v3)
            # falls back to the default model instead.
            fallback = default
        try:
            return self._call(model, audio, language, prompt)
        except STTError as e:
            if not fallback or fallback == model:
                raise
            log.warning("STT model %s failed (%s); trying fallback %s", model, e, fallback)
            return self._call(fallback, audio, language, prompt)


class OpenAIProvider(GroqProvider):
    """OpenAI's hosted Whisper. Only whisper-1 returns word timestamps (verbose_json), which the timing checks need,
    so the gpt-4o-transcribe models are not suitable here."""
    name = "openai"
    label = "OpenAI"
    base_url = None

    def _api_key(self) -> str:
        return get_settings().openai_api_key

    def _models(self) -> tuple[str, str]:
        s = get_settings()
        return s.openai_stt_model, s.openai_stt_fallback_model


# Whisper's verbose_json reports a language name; store the ISO code we send as the hint (Language.stt_code).
WHISPER_LANGUAGE_CODES = {"english": "en", "tagalog": "tl", "filipino": "tl", "hindi": "hi", "chinese": "zh",
                          "mandarin": "zh", "punjabi": "pa", "panjabi": "pa", "arabic": "ar", "nepali": "ne",
                          "vietnamese": "vi", "urdu": "ur", "gujarati": "gu", "malayalam": "ml", "japanese": "ja",
                          "portuguese": "pt", "spanish": "es", "castilian": "es"}


def parse_verbose_json(data: dict, provider: str, model: str) -> Transcript:
    words = [{"word": (w.get("word") or "").strip(), "start": float(w.get("start") or 0), "end": float(w.get("end") or 0)}
             for w in (data.get("words") or [])]
    segs = data.get("segments") or []
    logprobs = [s["avg_logprob"] for s in segs if s.get("avg_logprob") is not None]
    no_speech = [s["no_speech_prob"] for s in segs if s.get("no_speech_prob") is not None]
    lang = (data.get("language") or "").lower() or None
    lang = WHISPER_LANGUAGE_CODES.get(lang, lang)
    return Transcript(text=(data.get("text") or "").strip(), words=words, language=lang,
                      confidence=round(math.exp(sum(logprobs) / len(logprobs)), 3) if logprobs else None,
                      no_speech_prob=round(max(no_speech), 3) if no_speech else None,
                      provider=provider, model=model, raw=data)


class AssemblyAIProvider(STTProvider):
    """AssemblyAI: upload the file, submit a transcript job, poll until it finishes. Word times come back in ms."""
    name = "assemblyai"
    base_url = "https://api.assemblyai.com"

    def model_name(self) -> str:
        return get_settings().assemblyai_speech_model or "assemblyai-default"

    def transcribe(self, audio, language, prompt="", model=None):
        import httpx

        s = get_settings()
        body: dict = {"punctuate": True, "format_text": True}
        if language:
            body["language_code"] = language
        else:
            body["language_detection"] = True
        if s.assemblyai_speech_model:
            body["speech_model"] = s.assemblyai_speech_model
        try:
            with httpx.Client(base_url=self.base_url, headers={"authorization": s.assemblyai_api_key}, timeout=60) as c:
                up = c.post("/v2/upload", content=audio.read_bytes())
                self._check(up)
                body["audio_url"] = up.json()["upload_url"]
                job = c.post("/v2/transcript", json=body)
                self._check(job)
                tid = job.json()["id"]
                deadline = time.monotonic() + s.assemblyai_timeout_seconds
                while True:
                    res = c.get(f"/v2/transcript/{tid}")
                    self._check(res)
                    data = res.json()
                    if data.get("status") == "completed":
                        break
                    if data.get("status") == "error":
                        raise STTError(f"AssemblyAI could not transcribe: {data.get('error')}", retryable=False)
                    if time.monotonic() > deadline:
                        raise STTError(f"AssemblyAI took longer than {s.assemblyai_timeout_seconds} s")
                    time.sleep(s.assemblyai_poll_seconds)
        except httpx.HTTPError as e:
            raise STTError(f"Could not reach AssemblyAI: {e}") from e
        return parse_assemblyai(data, language)

    @staticmethod
    def _check(resp) -> None:
        if resp.status_code == 429:
            raise STTError("AssemblyAI rate limited")
        if resp.status_code >= 400:
            raise STTError(f"AssemblyAI error {resp.status_code}: {resp.text[:300]}", retryable=resp.status_code >= 500)


def parse_assemblyai(data: dict, language: str | None) -> Transcript:
    words = [{"word": (w.get("text") or "").strip(), "start": round((w.get("start") or 0) / 1000, 3),
              "end": round((w.get("end") or 0) / 1000, 3)} for w in (data.get("words") or [])]
    conf = data.get("confidence")
    return Transcript(text=(data.get("text") or "").strip(), words=words,
                      language=(data.get("language_code") or language or None),
                      confidence=round(conf, 3) if conf is not None else None, provider="assemblyai",
                      model=data.get("speech_model_used") or data.get("speech_model") or "assemblyai-default", raw=data)


class FallbackProvider(STTProvider):
    """Tries the main provider; if it fails, the backup transcribes the same audio. Raises only if both fail."""

    def __init__(self, main: STTProvider, backup: STTProvider):
        self.main, self.backup = main, backup
        self.name = main.name

    def model_name(self) -> str:
        return self.main.model_name()

    def transcribe(self, audio, language, prompt="", model=None):
        try:
            return self.main.transcribe(audio, language, prompt, model)
        except STTError as e:
            log.warning("STT %s failed (%s); trying backup %s", self.main.name, e, self.backup.name)
            try:
                t = self.backup.transcribe(audio, language, prompt)
            except STTError as e2:
                raise STTError(f"{e} | backup {self.backup.name}: {e2}",
                               retryable=e.retryable or e2.retryable) from e2
            t.fallback_reason = str(e)[:500]
            return t


class MockProvider(STTProvider):
    """No network. Returns a fixed text set by the caller (dev: the reference interpretation) with even word timings
    starting 1 s into the recording. Results produced this way are labelled "mock" everywhere."""
    name = "mock"
    override: str | None = None  # tests set this to simulate what the student said

    def __init__(self, text: str = ""):
        self.text = text

    def transcribe(self, audio, language, prompt="", model=None):
        text = MockProvider.override if MockProvider.override is not None else self.text
        words, t = [], 1.0
        for w in text.split():
            words.append({"word": w, "start": round(t, 2), "end": round(t + 0.35, 2)})
            t += 0.45
        return Transcript(text=text, words=words, language=language, confidence=0.9 if text else None,
                          provider=self.name, model="mock")


def get_stt(mock_text: str = "") -> STTProvider:
    s = get_settings()
    main = _provider(s.resolved_stt)
    if main is None:
        return MockProvider(mock_text)
    backup = _provider(s.resolved_stt_backup)
    return FallbackProvider(main, backup) if backup is not None and backup.name != main.name else main


def _provider(name: str) -> STTProvider | None:
    return {"groq": GroqProvider, "openai": OpenAIProvider, "assemblyai": AssemblyAIProvider}.get(name, lambda: None)()
