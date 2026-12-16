"""Which language and writing system a recorded answer should be transcribed in (config/stt.yaml), and a check that
the transcript really is in that script (Whisper sometimes writes Punjabi as Hindi, for example)."""
from functools import lru_cache

from ..models import Language
from ..settings import _load_yaml

# Unicode blocks per script (main block plus common extensions).
SCRIPTS: dict[str, tuple[tuple[int, int], ...]] = {
    "devanagari": ((0x0900, 0x097F), (0xA8E0, 0xA8FF)),
    "gurmukhi": ((0x0A00, 0x0A7F),),
    "gujarati": ((0x0A80, 0x0AFF),),
    "malayalam": ((0x0D00, 0x0D7F),),
    "arabic": ((0x0600, 0x06FF), (0x0750, 0x077F), (0x08A0, 0x08FF), (0xFB50, 0xFDFF), (0xFE70, 0xFEFF)),
    "han": ((0x4E00, 0x9FFF), (0x3400, 0x4DBF), (0xF900, 0xFAFF)),
    "japanese": ((0x3040, 0x30FF), (0x4E00, 0x9FFF), (0x3400, 0x4DBF)),
}
# Whisper's ISO 639-1 language codes that we may send as a hint when a language has no stt_code set.
WHISPER_CODES = {"en", "tl", "hi", "zh", "pa", "ar", "ne", "vi", "ur", "gu", "ml", "ja", "pt", "es", "bn", "ta", "te",
                 "mr", "kn", "si", "fa", "ko", "th", "id", "ms", "fr", "de", "it", "ru", "el", "tr", "pl", "uk"}


@lru_cache
def stt_config() -> dict:
    return _load_yaml("stt.yaml") or {}


def settings_for(lang: Language) -> dict:
    return (stt_config().get("languages") or {}).get(lang.code) or {}


def hint(lang: Language) -> str | None:
    """The language hint sent to the STT provider: the language's stt_code, else its code when Whisper knows it.
    Without a hint Whisper guesses the language, which is how Punjabi came back as Hindi."""
    if lang.stt_code:
        return lang.stt_code
    return lang.code if lang.code in WHISPER_CODES else None


def _script_of(ch: str) -> str | None:
    cp = ord(ch)
    for name, blocks in SCRIPTS.items():
        if any(lo <= cp <= hi for lo, hi in blocks):
            return name
    return None


def script_share(text: str, script: str) -> float | None:
    """Share of the non-Latin letters in text that are in `script`. None when there are none (an answer in English or
    romanised: not a script problem; the accuracy check deals with a wrong language)."""
    letters = [c for c in text if c.isalpha() and ord(c) > 0x024F]
    if not letters:
        return None
    blocks = SCRIPTS.get(script)
    if not blocks:
        return None
    return sum(1 for c in letters if any(lo <= ord(c) <= hi for lo, hi in blocks)) / len(letters)


def wrong_script(text: str, lang: Language) -> str | None:
    """The script the transcript is mostly in, when it is not the language's script; else None."""
    script = settings_for(lang).get("script")
    if not script or script == "latin":
        return None
    share = script_share(text, script)
    if share is None or share >= 0.5:
        return None
    found: dict[str, int] = {}
    for c in text:
        if c.isalpha() and ord(c) > 0x024F:
            s = _script_of(c) or "other"
            found[s] = found.get(s, 0) + 1
    return max(found, key=found.get) if found else "other"
