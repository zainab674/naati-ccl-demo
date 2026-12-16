"""A lesson's "Links and Downloads": stored files (PDF, Word, slides, audio...) and web addresses. Files are added in the
course editor or fetched from courses.csv pdf_url by a background job; they are stored privately and served only as
downloads, with the lesson's own access checks."""
import logging
import shutil
import uuid
from pathlib import PurePath
from urllib.parse import quote

from fastapi import HTTPException
from fastapi.responses import Response
from sqlalchemy.orm import Session

from ..db import SessionLocal
from ..jobs import enqueue, handler
from ..models import Lesson, LessonLink
from ..settings import get_settings
from .media_ingest import DownloadError, download
from .resources import FILE_TYPES, ResourceError, check_file
from .storage import delete_after_commit, get_storage

log = logging.getLogger(__name__)

FETCH_LESSON_FILE = "fetch_lesson_pdf"  # job name kept so jobs queued before the rename still run


class LessonLinkError(ValueError):
    pass


def _next_order(lesson: Lesson) -> int:
    return max([x.sort_order for x in lesson.links] or [-1]) + 1


def add_file(lesson: Lesson, name: str, data: bytes, label: str = "", source_url: str = "") -> LessonLink:
    try:
        clean, ctype = check_file(name, data)
    except ResourceError as e:
        raise LessonLinkError(str(e)) from e
    link = LessonLink(id=uuid.uuid4(), sort_order=_next_order(lesson), label=label.strip()[:200], file_name=clean,
                      file_size=len(data), content_type=ctype, source_url=source_url)
    link.file_key = f"lessons/{lesson.id}/{uuid.uuid4().hex}/{clean}"
    get_storage().put(link.file_key, data, ctype)
    lesson.links.append(link)
    return link


def add_url(lesson: Lesson, url: str, label: str = "") -> LessonLink:
    url = url.strip()
    if not url.startswith(("https://", "http://")) or len(url) > 1000:
        raise LessonLinkError("The link must be a web address starting with https://")
    link = LessonLink(sort_order=_next_order(lesson), label=label.strip()[:200], url=url)
    lesson.links.append(link)
    return link


def delete_file(link: LessonLink) -> None:
    """Removes the stored file (if any) from storage once the caller's deletion of the row is committed."""
    if link.file_key:
        delete_after_commit(link, link.file_key.rsplit("/", 1)[0], prefix=True)


def move(lesson: Lesson, link: LessonLink, direction: str) -> None:
    order = list(lesson.links)
    i = order.index(link)
    j = i - 1 if direction == "up" else i + 1
    if 0 <= j < len(order):
        order[i], order[j] = order[j], order[i]
    for n, x in enumerate(order):
        x.sort_order = n


def as_list(lesson: Lesson, file_url) -> list[dict]:
    """file_url(link) -> the address a stored file is downloaded from (student or editor route)."""
    return [{"id": str(x.id), "label": x.label, "kind": "file" if x.file_key else "url",
             "title": x.label or x.file_name or x.url,
             "url": file_url(x) if x.file_key else x.url,
             "file_name": x.file_name or None, "size": x.file_size or None}
            for x in lesson.links]


def response(link: LessonLink) -> Response:
    """Always a download (never shown inside the page), never cached."""
    data = get_storage().get(link.file_key) if link.file_key else None
    if data is None:
        raise HTTPException(404, "File not found")
    return Response(data, media_type=link.content_type or "application/octet-stream", headers={
        "Content-Disposition": f"attachment; filename=\"{link.file_name}\"; filename*=UTF-8''{quote(link.file_name)}",
        "Cache-Control": "private, no-store", "X-Content-Type-Options": "nosniff"})


def enqueue_fetch(db: Session, lesson: Lesson, url: str) -> None:
    enqueue(db, FETCH_LESSON_FILE, {"lesson_id": str(lesson.id), "url": url})


def has_source(lesson: Lesson, url: str) -> bool:
    return any(x.source_url == url for x in lesson.links)


@handler(FETCH_LESSON_FILE)
def fetch_lesson_file(payload: dict) -> None:
    """Download courses.csv pdf_url into the lesson's Links and Downloads, replacing a file fetched earlier from
    another pdf_url. A bad link is logged and changes nothing."""
    with SessionLocal() as db:
        lesson = db.get(Lesson, uuid.UUID(payload["lesson_id"]))
        if not lesson or has_source(lesson, payload["url"]):
            return
        work = get_settings().scratch_dir / f"lesson-file-{lesson.id.hex[:12]}-{uuid.uuid4().hex[:6]}"
        work.mkdir(parents=True, exist_ok=True)
        try:
            src = work / "file"
            download(payload["url"], src)
            name = payload["url"].split("?")[0].rsplit("/", 1)[-1] or "lesson.pdf"
            # A link such as get.aspx?id=5 or handout-v1.2 has no usable file type: it is a PDF handout (the
            # content check below still has to agree).
            if PurePath(name).suffix.lower() not in FILE_TYPES:
                name += ".pdf"
            old = [x for x in lesson.links if x.source_url]
            add_file(lesson, name, src.read_bytes(), source_url=payload["url"])
            for x in old:
                delete_file(x)
                lesson.links.remove(x)
            db.commit()
        except (DownloadError, LessonLinkError) as e:
            log.warning("lesson %s: file from %s not stored: %s", lesson.id, payload["url"], e)
        finally:
            shutil.rmtree(work, ignore_errors=True)
