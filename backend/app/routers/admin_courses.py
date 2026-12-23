"""Courses, chapters and lessons. Admins edit every course; a teacher creates and edits their own courses, which are
shown only to that teacher's students (services/teachers.py)."""
import uuid

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from ..db import get_db
from ..deps import CurrentUser, require_staff
from ..models import ContentStatus, Course, CourseChapter, CourseReview, Lesson, LessonLink, Plan
from ..seed import COURSES_SETTING, LAUNCH_COURSES
from ..services import courses as outline_svc
from ..services import content_images, lesson_links, platform, teachers
from ..services.html import sanitize
from ..services.plan_access import set_plan_keys
from ..settings import get_settings
from .admin_content import _lang, _pair

router = APIRouter(prefix="/api/admin", tags=["admin"], dependencies=[Depends(require_staff)])


def lesson_dict(lesson: Lesson, number: str | None = None) -> dict:
    return {"id": str(lesson.id), "lesson_number": lesson.lesson_number, "title": lesson.title,
            "video_url": lesson.video_url, "html_content": lesson.html_content, "notes_html": lesson.notes_html,
            "duration_minutes": lesson.duration_minutes, "is_free": lesson.is_free, "plan_keys": lesson.plan_keys or [],
            "status": lesson.status.value,
            "chapter_id": str(lesson.chapter_id) if lesson.chapter_id else None,
            "number": number,
            "links": lesson_links.as_list(lesson, lambda x: f"/api/admin/lessons/{lesson.id}/links/{x.id}/file")}


def course_dict(c: Course, lessons: bool = False) -> dict:
    out = {"id": str(c.id), "key": c.key, "title": c.title, "description": c.description,
           "at_a_glance_html": c.at_a_glance_html, "status": c.status.value, "is_free": c.is_free,
           "plan_keys": c.plan_keys or [], "sort_order": c.sort_order, **_lang(c.language_pair),
           "owner": {"id": str(c.owner.id), "name": c.owner.full_name} if c.owner else None,
           "image_url": content_images.url(c, f"/api/courses/{c.id}/image"),
           "banner_url": content_images.url(c, f"/api/courses/{c.id}/banner", "banner_key"),
           "published_lessons": sum(1 for lesson in c.lessons if lesson.status == ContentStatus.PUBLISHED),
           "lesson_count": sum(1 for lesson in c.lessons if lesson.status != ContentStatus.ARCHIVED)}
    if lessons:
        numbers = outline_svc.display_numbers(c, published_only=False)
        out["chapters"] = [{"id": str(ch.id), "number": ch.number, "title": ch.title} for ch in c.chapters]
        # Editor order: as students read them (chapters, then loose lessons); archived lessons last.
        ordered = outline_svc.reading_order(c, published_only=False)
        rest = [lesson for lesson in c.lessons if lesson not in ordered]
        out["lessons"] = [lesson_dict(lesson, numbers.get(lesson.id)) for lesson in ordered + rest]
    return out


def _course(db: Session, course_id: uuid.UUID, cu: CurrentUser) -> Course:
    # Lessons and their links in two queries: the editor lists every lesson with its links.
    return teachers.ensure_edits_course(cu.user, db.get(
        Course, course_id, options=[selectinload(Course.lessons).selectinload(Lesson.links)]))


def _lesson(db: Session, lesson_id: uuid.UUID, cu: CurrentUser) -> Lesson:
    lesson = db.get(Lesson, lesson_id)
    if not lesson:
        raise HTTPException(404, "Lesson not found")
    _course(db, lesson.course_id, cu)
    return lesson


def _chapter(db: Session, chapter_id: uuid.UUID, cu: CurrentUser) -> CourseChapter:
    ch = db.get(CourseChapter, chapter_id)
    if not ch:
        raise HTTPException(404, "Chapter not found")
    _course(db, ch.course_id, cu)
    return ch


@router.get("/courses")
def list_courses(cu: CurrentUser = Depends(require_staff), db: Session = Depends(get_db)):
    """Admins: every course. Teachers: the courses they made."""
    query = select(Course).order_by(Course.sort_order, Course.title)
    if not cu.user.is_admin:
        query = query.where(Course.owner_id == cu.id)
    return [course_dict(c) for c in db.scalars(query)]


@router.get("/courses/{course_id}")
def get_course(course_id: uuid.UUID, cu: CurrentUser = Depends(require_staff), db: Session = Depends(get_db)):
    return course_dict(_course(db, course_id, cu), lessons=True)


@router.get("/courses/{course_id}/reviews")
def course_reviews(course_id: uuid.UUID, cu: CurrentUser = Depends(require_staff), db: Session = Depends(get_db)):
    """What students rated the course, latest first."""
    _course(db, course_id, cu)
    rows = db.scalars(select(CourseReview).where(CourseReview.course_id == course_id)
                      .options(selectinload(CourseReview.user)).order_by(CourseReview.updated_at.desc())).all()
    return {"count": len(rows), "average": round(sum(r.rating for r in rows) / len(rows), 1) if rows else None,
            "reviews": [{"id": str(r.id), "student": r.user.full_name, "email": r.user.email, "rating": r.rating,
                         "review": r.review, "updated_at": r.updated_at.isoformat()} for r in rows]}


class CourseIn(BaseModel):
    key: str | None = Field(default=None, pattern=r"^[a-z0-9][a-z0-9_-]{1,118}$")
    title: str | None = Field(default=None, min_length=1, max_length=200)
    description: str | None = None
    at_a_glance_html: str | None = None
    status: ContentStatus | None = None
    is_free: bool | None = None
    plan_keys: list[str] | None = None  # plans that unlock it when not free; [] = any paid plan
    sort_order: int | None = None
    language: str | None = None  # LOTE code; None/"" = course for every language


def _apply_course_language(db: Session, c: Course, body: CourseIn) -> None:
    if "language" in body.model_fields_set:
        c.language_pair_id = _pair(db, body.language).id if body.language else None


def _check_publishable(c: Course) -> None:
    """Students would open an empty course otherwise."""
    if not any(lesson.status == ContentStatus.PUBLISHED for lesson in c.lessons):
        drafts = sum(1 for lesson in c.lessons if lesson.status == ContentStatus.DRAFT)
        raise HTTPException(400, "Cannot publish yet: this course has no published lessons. "
                            + ("Set at least one lesson's status to Published first." if drafts
                               else "Add a lesson and publish it first."))


@router.post("/courses", status_code=201)
def create_course(body: CourseIn, cu: CurrentUser = Depends(require_staff), db: Session = Depends(get_db)):
    """A teacher's course belongs to them and is shown only to their students; an admin's is for every student."""
    if not body.key or not body.title:
        raise HTTPException(400, "key and title are required")
    if db.scalar(select(Course).where(Course.key == body.key)):
        raise HTTPException(409, "A course with this key already exists")
    if body.status == ContentStatus.PUBLISHED:
        raise HTTPException(400, "Create the course as a draft, add its lessons, then publish it")
    c = Course(key=body.key, title=body.title, description=body.description or "",
               at_a_glance_html=sanitize(body.at_a_glance_html or ""), status=body.status or ContentStatus.DRAFT,
               is_free=bool(body.is_free), sort_order=body.sort_order or 0,
               owner_id=cu.id if cu.user.is_teacher else None)
    _apply_course_language(db, c, body)
    set_plan_keys(db, c, body.plan_keys)
    db.add(c)
    db.commit()
    return course_dict(c, lessons=True)


@router.patch("/courses/{course_id}")
def update_course(course_id: uuid.UUID, body: CourseIn, cu: CurrentUser = Depends(require_staff),
                  db: Session = Depends(get_db)):
    c = _course(db, course_id, cu)
    for field in ("key", "title"):
        if field in body.model_fields_set and not (getattr(body, field) or "").strip():
            raise HTTPException(400, f"The course {field} cannot be empty")
    if body.key and db.scalar(select(Course.id).where(Course.key == body.key, Course.id != c.id)):
        raise HTTPException(409, "A course with this key already exists")
    if body.status == ContentStatus.PUBLISHED and c.status != ContentStatus.PUBLISHED:
        _check_publishable(c)
    _apply_course_language(db, c, body)
    if "plan_keys" in body.model_fields_set:
        set_plan_keys(db, c, body.plan_keys)
    for field in body.model_fields_set - {"language", "plan_keys"}:
        value = getattr(body, field)
        setattr(c, field, sanitize(value or "") if field == "at_a_glance_html" else value)
    db.commit()
    db.refresh(c)
    return course_dict(c, lessons=True)


@router.delete("/courses/{course_id}", status_code=204)
def delete_course(course_id: uuid.UUID, cu: CurrentUser = Depends(require_staff), db: Session = Depends(get_db)):
    """Deletes the course for good: its chapters, lessons, files, images and students' completion ticks.
    (Hide keeps all of it.)"""
    c = _course(db, course_id, cu)
    for lesson in c.lessons:
        for link in lesson.links:
            lesson_links.delete_file(link)
    for field, _ in IMAGE_FIELDS.values():
        content_images.remove(c, field)
    if c.key in {spec["key"] for spec in LAUNCH_COURSES}:  # else the next deploy's seed would bring it back
        gone = platform.get_value(db, COURSES_SETTING).get("deleted", [])
        platform.set_value(db, COURSES_SETTING, {"deleted": sorted({*gone, c.key})}, cu.id)
    db.delete(c)
    db.commit()


# Two images per course: the thumbnail (image_key, on the course card) and the banner (banner_key, across the top of
# the Course Overview page). Separate so a portrait thumbnail is not stretched into the wide banner.
IMAGE_FIELDS = {"image": ("image_key", "course-images"), "banner": ("banner_key", "course-banners")}


async def _upload_image(kind: str, course_id: uuid.UUID, file: UploadFile, cu: CurrentUser, db: Session) -> dict:
    field, folder = IMAGE_FIELDS[kind]
    c = _course(db, course_id, cu)
    try:
        content_images.store(c, folder, await file.read(get_settings().content_image_max_mb * 1024 * 1024 + 1), field)
    except content_images.ImageError as e:
        raise HTTPException(400, str(e)) from e
    db.commit()
    return course_dict(c, lessons=True)


def _remove_image(kind: str, course_id: uuid.UUID, cu: CurrentUser, db: Session) -> dict:
    c = _course(db, course_id, cu)
    content_images.remove(c, IMAGE_FIELDS[kind][0])
    db.commit()
    return course_dict(c, lessons=True)


@router.post("/courses/{course_id}/image")
async def upload_course_image(course_id: uuid.UUID, file: UploadFile = File(...),
                              cu: CurrentUser = Depends(require_staff), db: Session = Depends(get_db)):
    return await _upload_image("image", course_id, file, cu, db)


@router.delete("/courses/{course_id}/image")
def remove_course_image(course_id: uuid.UUID, cu: CurrentUser = Depends(require_staff), db: Session = Depends(get_db)):
    return _remove_image("image", course_id, cu, db)


@router.post("/courses/{course_id}/banner")
async def upload_course_banner(course_id: uuid.UUID, file: UploadFile = File(...),
                               cu: CurrentUser = Depends(require_staff), db: Session = Depends(get_db)):
    return await _upload_image("banner", course_id, file, cu, db)


@router.delete("/courses/{course_id}/banner")
def remove_course_banner(course_id: uuid.UUID, cu: CurrentUser = Depends(require_staff), db: Session = Depends(get_db)):
    return _remove_image("banner", course_id, cu, db)


class LessonIn(BaseModel):
    lesson_number: int | None = Field(default=None, ge=1)
    chapter_id: uuid.UUID | None = None
    title: str | None = Field(default=None, min_length=1, max_length=200)
    video_url: str | None = Field(default=None, max_length=1000)
    html_content: str | None = None
    notes_html: str | None = None
    duration_minutes: int | None = Field(default=None, ge=1, le=6000)
    is_free: bool | None = None
    plan_keys: list[str] | None = None  # plans that unlock it when not free; [] = any paid plan
    status: ContentStatus | None = None


def _apply_lesson(db: Session, lesson: Lesson, body: LessonIn) -> None:
    if body.video_url and not body.video_url.startswith(("https://", "http://")):
        raise HTTPException(400, "Video URL must start with https://")
    if body.lesson_number is not None:
        clash = db.scalar(select(Lesson).where(Lesson.course_id == lesson.course_id,
                                               Lesson.lesson_number == body.lesson_number, Lesson.id != lesson.id))
        if clash:
            raise HTTPException(409, f"Lesson number {body.lesson_number} is already used")
    if body.chapter_id is not None:
        ch = db.get(CourseChapter, body.chapter_id)
        if not ch or ch.course_id != lesson.course_id:
            raise HTTPException(400, "That chapter belongs to another course")
    if "plan_keys" in body.model_fields_set:
        set_plan_keys(db, lesson, body.plan_keys)
    for field in body.model_fields_set - {"plan_keys"}:
        value = getattr(body, field)
        setattr(lesson, field, sanitize(value or "") if field in ("html_content", "notes_html") else value)


@router.post("/courses/{course_id}/lessons", status_code=201)
def create_lesson(course_id: uuid.UUID, body: LessonIn, cu: CurrentUser = Depends(require_staff),
                  db: Session = Depends(get_db)):
    c = _course(db, course_id, cu)
    used = [lesson.lesson_number for lesson in c.lessons]
    if body.lesson_number in used:
        raise HTTPException(409, f"Lesson number {body.lesson_number} is already used")
    number = body.lesson_number or max(used or [0]) + 1
    lesson = Lesson(course_id=c.id, lesson_number=number, title=body.title or f"Lesson {number}")
    db.add(lesson)
    db.flush()
    _apply_lesson(db, lesson, body)
    db.commit()
    return lesson_dict(lesson)


@router.patch("/lessons/{lesson_id}")
def update_lesson(lesson_id: uuid.UUID, body: LessonIn, cu: CurrentUser = Depends(require_staff),
                  db: Session = Depends(get_db)):
    lesson = _lesson(db, lesson_id, cu)
    _apply_lesson(db, lesson, body)
    db.commit()
    return lesson_dict(lesson)


@router.delete("/lessons/{lesson_id}")
def delete_lesson(lesson_id: uuid.UUID, cu: CurrentUser = Depends(require_staff), db: Session = Depends(get_db)):
    """Deletes the lesson for good, with its Links and Downloads files and students' completion ticks.
    (Archived hides a lesson and keeps it.)"""
    lesson = _lesson(db, lesson_id, cu)
    c = lesson.course
    for link in lesson.links:
        lesson_links.delete_file(link)
    c.lessons.remove(lesson)
    db.delete(lesson)
    db.commit()
    db.refresh(c)
    return course_dict(c, lessons=True)


# ------------------------------------------------------------------ links and downloads

def _link(lesson: Lesson, link_id: uuid.UUID) -> LessonLink:
    link = next((x for x in lesson.links if x.id == link_id), None)
    if not link:
        raise HTTPException(404, "Link not found")
    return link


@router.post("/lessons/{lesson_id}/links", status_code=201)
async def add_lesson_link(lesson_id: uuid.UUID, file: UploadFile | None = File(default=None),
                          url: str = Form(default=""), label: str = Form(default="", max_length=200),
                          cu: CurrentUser = Depends(require_staff), db: Session = Depends(get_db)):
    """A file (multipart "file") or a web address ("url"), with an optional label shown instead of its name."""
    lesson = _lesson(db, lesson_id, cu)
    try:
        if file is not None:
            limit = get_settings().resource_max_mb * 1024 * 1024
            data = await file.read(limit + 1)
            if len(data) > limit:
                raise HTTPException(413, f"The file is larger than {get_settings().resource_max_mb} MB")
            lesson_links.add_file(lesson, file.filename or "file", data, label)
        elif url.strip():
            lesson_links.add_url(lesson, url, label)
        else:
            raise HTTPException(400, "Choose a file or enter a link")
    except lesson_links.LessonLinkError as e:
        raise HTTPException(400, str(e)) from e
    db.commit()
    return lesson_dict(lesson)


class LinkIn(BaseModel):
    label: str | None = Field(default=None, max_length=200)
    url: str | None = Field(default=None, max_length=1000)  # web-address links only
    move: str | None = Field(default=None, pattern="^(up|down)$")


@router.patch("/lessons/{lesson_id}/links/{link_id}")
def update_lesson_link(lesson_id: uuid.UUID, link_id: uuid.UUID, body: LinkIn, cu: CurrentUser = Depends(require_staff),
                       db: Session = Depends(get_db)):
    lesson = _lesson(db, lesson_id, cu)
    link = _link(lesson, link_id)
    if body.label is not None:
        link.label = body.label.strip()
    if body.url is not None:
        if link.file_key:
            raise HTTPException(400, "This item is a file; remove it and add a link instead")
        if not body.url.strip().startswith(("https://", "http://")):
            raise HTTPException(400, "The link must be a web address starting with https://")
        link.url = body.url.strip()
    if body.move:
        lesson_links.move(lesson, link, body.move)
    db.commit()
    db.refresh(lesson)
    return lesson_dict(lesson)


@router.delete("/lessons/{lesson_id}/links/{link_id}")
def delete_lesson_link(lesson_id: uuid.UUID, link_id: uuid.UUID, cu: CurrentUser = Depends(require_staff),
                       db: Session = Depends(get_db)):
    lesson = _lesson(db, lesson_id, cu)
    link = _link(lesson, link_id)
    lesson_links.delete_file(link)
    lesson.links.remove(link)
    db.commit()
    return lesson_dict(lesson)


@router.get("/lessons/{lesson_id}/links/{link_id}/file")
def admin_lesson_file(lesson_id: uuid.UUID, link_id: uuid.UUID, cu: CurrentUser = Depends(require_staff),
                      db: Session = Depends(get_db)):
    """Editor download, including draft lessons."""
    return lesson_links.response(_link(_lesson(db, lesson_id, cu), link_id))


# ------------------------------------------------------------------ chapters

class ChapterIn(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=200)
    move: str | None = Field(default=None, pattern="^(up|down)$")  # reorder by swapping with a neighbour


@router.post("/courses/{course_id}/chapters", status_code=201)
def create_chapter(course_id: uuid.UUID, body: ChapterIn, cu: CurrentUser = Depends(require_staff),
                   db: Session = Depends(get_db)):
    c = _course(db, course_id, cu)
    number = max([ch.number for ch in c.chapters] or [0]) + 1
    db.add(CourseChapter(course_id=c.id, number=number, title=(body.title or f"Chapter {number}").strip()))
    db.commit()
    db.refresh(c)
    return course_dict(c, lessons=True)


@router.patch("/chapters/{chapter_id}")
def update_chapter(chapter_id: uuid.UUID, body: ChapterIn, cu: CurrentUser = Depends(require_staff),
                   db: Session = Depends(get_db)):
    ch = _chapter(db, chapter_id, cu)
    c = ch.course
    if body.title:
        ch.title = body.title.strip()
    if body.move:
        order = list(c.chapters)
        i = order.index(ch)
        j = i - 1 if body.move == "up" else i + 1
        if 0 <= j < len(order):
            other = order[j]
            # Swap numbers through a temporary value (number is unique per course).
            a, b = ch.number, other.number
            ch.number = -1
            db.flush()
            other.number = a
            db.flush()
            ch.number = b
    db.commit()
    db.refresh(c)
    return course_dict(c, lessons=True)


@router.delete("/chapters/{chapter_id}")
def delete_chapter(chapter_id: uuid.UUID, cu: CurrentUser = Depends(require_staff), db: Session = Depends(get_db)):
    """Removes the chapter only: its lessons stay, listed after the chapters until moved."""
    ch = _chapter(db, chapter_id, cu)
    c = ch.course
    for lesson in c.lessons:
        if lesson.chapter_id == ch.id:
            lesson.chapter_id = None
    db.delete(ch)
    db.commit()
    db.refresh(c)
    return course_dict(c, lessons=True)


class HtmlIn(BaseModel):
    html: str


@router.post("/sanitize-html")
def sanitize_preview(body: HtmlIn):
    """Editor preview: exactly what will be stored and shown to students."""
    return {"html": sanitize(body.html)}


@router.get("/plan-options")
def plan_options(db: Session = Depends(get_db)):
    """The plans an item's access can be limited to (for the access choice in every content editor; staff only)."""
    return [{"key": p.key, "name": p.name, "active": p.active}
            for p in db.scalars(select(Plan).order_by(Plan.sort_order, Plan.name))]
