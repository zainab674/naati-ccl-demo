"""Pipeline step 1: transcribe a recorded answer and store transcript, word timestamps and the STT run."""
import shutil
import uuid
from pathlib import Path

from sqlalchemy.orm import Session

from ...db import utcnow
from ...models import AIScoringRun, RunStatus, SegmentAttempt
from ...settings import get_settings
from .. import stt_language
from ..storage import get_storage
from ..stt import STTError, Transcript, get_stt, normalise_audio


def mock_answer(sa: SegmentAttempt) -> str:
    """Dev without keys: pretend the student said the reference interpretation (results are labelled mock)."""
    return " ".join(m.reference_interpretation for m in sa.segment.meaning_units if m.active and m.reference_interpretation)


def transcribe_segment(db: Session, sa: SegmentAttempt, work_dir: Path | None = None) -> tuple[Transcript, Path]:
    """Returns the transcript and the normalised FLAC path (kept for timing analysis; caller removes work_dir)."""
    work = work_dir or get_settings().scratch_dir / f"score-{sa.id.hex[:12]}-{uuid.uuid4().hex[:6]}"
    work.mkdir(parents=True, exist_ok=True)
    raw = get_storage().get(sa.audio_user)
    if raw is None:
        raise STTError(f"Recording {sa.audio_user} is missing from storage", retryable=False)
    src = work / f"answer{Path(sa.audio_user).suffix or '.webm'}"
    src.write_bytes(raw)
    flac = normalise_audio(src, work / "answer.flac")

    target = sa.segment.target_language
    hint = stt_language.hint(target)
    lang_cfg = stt_language.settings_for(target)
    provider = get_stt(mock_answer(sa))
    # The model names in config/stt.yaml and STT_FALLBACK_MODEL are Groq's; other providers use their own default.
    groq = provider.name == "groq"
    model = lang_cfg.get("model") if groq else None
    retry_model = (lang_cfg.get("retry_model") or get_settings().stt_fallback_model) if groq else None
    run = AIScoringRun(segment_attempt_id=sa.id, source_language_id=sa.source_language_id,
                       target_language_id=sa.target_language_id, kind="stt", provider=provider.name,
                       model=model or provider.model_name(),
                       request_data={"language": hint, "audio_key": sa.audio_user, "bytes": len(raw)})
    db.add(run)
    script_note = None
    try:
        t = provider.transcribe(flac, hint, model=model)
        wrong = stt_language.wrong_script(t.text, target)
        if wrong:
            # Wrong writing system (e.g. Punjabi written as Hindi): once more with the retry model and a priming prompt.
            script_note = {"first_try_script": wrong, "retried": True, "script_mismatch": True}
            try:
                retry = provider.transcribe(flac, hint, prompt=lang_cfg.get("prompt", ""), model=retry_model)
            except STTError as e:  # keep the first transcript, flagged
                script_note["retry_error"] = str(e)[:300]
            else:
                if not stt_language.wrong_script(retry.text, target):
                    t, script_note["script_mismatch"] = retry, False
            backup = getattr(provider, "backup", None)
            if script_note["script_mismatch"] and backup is not None:
                # The main provider cannot write this language's script: ask the backup provider before giving up.
                script_note["backup"] = backup.name
                try:
                    other = backup.transcribe(flac, hint)
                except STTError as e:
                    script_note["backup_error"] = str(e)[:300]
                else:
                    if other.text.strip() and not stt_language.wrong_script(other.text, target):
                        t, script_note["script_mismatch"] = other, False
    except STTError as e:
        run.status, run.error_message, run.completed_at = RunStatus.FAILED, str(e)[:2000], utcnow()
        db.commit()
        raise
    run.provider, run.model, run.raw_response = t.provider, t.model, t.raw or None
    run.status, run.completed_at = RunStatus.SUCCESS, utcnow()
    run.processed_result = {"text": t.text, "language": t.language, "confidence": t.confidence, "words": len(t.words)}
    if t.fallback_reason:
        run.processed_result["fallback_reason"] = t.fallback_reason
    if script_note:
        run.processed_result["script_check"] = script_note
    sa.transcript_user, sa.stt_words, sa.stt_provider, sa.stt_model = t.text, t.words, t.provider, t.model
    db.commit()
    t.wrong_script = script_note["first_try_script"] if script_note and script_note["script_mismatch"] else None
    return t, flac


def cleanup(path: Path) -> None:
    shutil.rmtree(path, ignore_errors=True)
