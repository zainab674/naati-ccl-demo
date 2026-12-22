"""Public (no login) content for the marketing site."""
import json
from functools import lru_cache

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..db import get_db
from ..models import SiteContent
from ..services.languages import active_lotes, offered_languages
from ..settings import BASE_DIR

router = APIRouter(prefix="/api/public", tags=["public"])

CONTENT_KEYS = ("home", "faq", "reviews", "self-study", "coaching", "terms", "privacy")


@lru_cache
def default_content() -> dict:
    return json.loads((BASE_DIR / "content" / "site_content.json").read_text(encoding="utf-8"))


def get_content(db: Session, key: str):
    row = db.scalar(select(SiteContent).where(SiteContent.key == key))
    if row is not None:
        return row.value
    return default_content().get(key)


@router.get("/languages")
def languages(offered: bool = False, keep: str = "", db: Session = Depends(get_db)):
    """Community languages (LOTEs), each paired with English. Staff screens list all of them; offered=true gives those
    a student can choose, i.e. with published dialogues. keep = the student's own language, listed in any case."""
    rows = offered_languages(db, keep) if offered else active_lotes(db)
    return [{"code": lang.code, "name": lang.name, "native_name": lang.native_name} for lang in rows]


@router.get("/content/{key}")
def content(key: str, db: Session = Depends(get_db)):
    if key not in CONTENT_KEYS:
        raise HTTPException(404, "Not found")
    value = get_content(db, key)
    if "{languages}" in json.dumps(value):  # copy that names the languages on offer (FAQ) follows the real list
        names = [lang.name for lang in offered_languages(db)]
        text = f"{', '.join(names[:-1])} and {names[-1]}" if len(names) > 1 else "".join(names)
        value = json.loads(json.dumps(value).replace("{languages}", json.dumps(text)[1:-1]))
    return {"key": key, "value": value}
