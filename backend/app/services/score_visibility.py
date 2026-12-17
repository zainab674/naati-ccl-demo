"""Per-language score gate (docs/SCORING_VALIDATION.md). A language's estimated scores (totals, criterion deductions,
per-error deductions, Pass/Fail) are shown to students when it is listed in config/validated_languages.yaml (written by
`python -m validation approve` after a held-out report passes the agreed bar), or when the admin has chosen to show
scores for it in Admin > Settings (the client's teachers checked the AI marking). Otherwise students get the errors
found, explanations and suggested versions as practice feedback, without numbers. Staff always see everything.

The admin setting (PlatformSetting "score_display"): {"mode": "all"} shows scores for every language, {"mode":
"chosen", "languages": [codes]} only for the listed ones (plus the YAML list). With no setting saved, scores are shown
for every language: the client approved this after their teachers checked the AI evaluation (Dec 2026).
"""
import time
from pathlib import Path

import yaml

from ..settings import CONFIG_DIR

NOTICE = ("Practice feedback, score not validated. The errors below are what the AI found; we do not show an "
          "estimated score until this language's scoring has been checked against NAATI examiners' marking.")

_cache: dict[str, tuple[float, frozenset[str]]] = {}
SETTING_KEY = "score_display"
DEFAULT_SETTING = {"mode": "all", "languages": []}
_admin_cache: dict[str, tuple[float, dict]] = {}
_ADMIN_TTL = 15.0  # seconds; a save clears it at once on this process


class _Every(frozenset):
    """Every language code counts as shown."""

    def __contains__(self, item):
        return True

    def __bool__(self):
        return True


def admin_setting() -> dict:
    hit = _admin_cache.get("v")
    if hit and time.monotonic() - hit[0] < _ADMIN_TTL:
        return hit[1]
    from ..db import SessionLocal
    from . import platform

    with SessionLocal() as db:
        value = {**DEFAULT_SETTING, **platform.get_value(db, SETTING_KEY)}
    _admin_cache["v"] = (time.monotonic(), value)
    return value


def forget_admin_setting() -> None:
    _admin_cache.clear()


def validated_languages() -> frozenset[str]:
    """The language codes whose scores students see: the YAML list plus the admin's choice."""
    admin = admin_setting()
    if admin.get("mode") == "all":
        return _Every()
    return yaml_languages() | frozenset(admin.get("languages") or [])


def yaml_languages() -> frozenset[str]:
    path: Path = CONFIG_DIR / "validated_languages.yaml"
    mtime = path.stat().st_mtime if path.exists() else 0.0
    hit = _cache.get("gate")
    if hit and hit[0] == mtime:
        return hit[1]
    doc = yaml.safe_load(path.read_text(encoding="utf-8")) if path.exists() else None
    codes = frozenset(((doc or {}).get("languages") or {}).keys())
    _cache["gate"] = (mtime, codes)
    return codes


def is_validated(language_code: str | None) -> bool:
    return bool(language_code) and language_code in validated_languages()


def pair_code(language_pair) -> str | None:
    return language_pair.lote.code if language_pair is not None else None


def _blank(d: dict | None) -> None:
    if d:
        for k in d:
            d[k] = None


def redact_results(payload: dict) -> dict:
    """The student results payload with every number that is, or adds up to, a score removed."""
    payload.update(total_score=None, result=None, reasons=[], score_validated=False, score_notice=NOTICE)
    _blank(payload.get("deductions"))
    for h in payload.get("history", []):
        h.update(total_score=None, result=None)
    for d in payload.get("dialogues", []):
        d.update(score=None, result=None)
        _blank(d.get("deductions"))
        for s in d.get("segments", []):
            _blank(s.get("deductions"))
            for group in ("accuracy", "insertions", "language", "fluency"):
                for item in s.get(group, []):
                    item["deduction"] = None
    return payload
