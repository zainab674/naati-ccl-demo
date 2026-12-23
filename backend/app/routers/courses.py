"""Student courses: course list, lessons (free/paid gating), completion tracking."""
import uuid

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import delete, or_, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from ..db import get_db, utcnow
from ..deps import CurrentUser, current_user, ensure_access, is_locked
from ..models import ContentStatus, Course, CourseReview, Lesson, LessonLink, LessonProgress
from ..services import courses as outline_svc
from ..services import activity, content_images, languages, lesson_links, teachers
from ..services.plan_access import PlanNames, lesson_plans

router = APIRouter(prefix="/api", tags=["courses"])


def _visible_lessons(c: Course) -> list[Lesson]:
    """Published lessons in reading order (chapters first, then lessons without a chapter)."""
    return outline_svc.reading_order(c)


def _lesson_free(c: Course, lesson: Lesson) -> bool:
    return c.is_free or lesson.is_free


def _lesson_keys(c: Course, lesson: Lesson) -> list:
    return lesson_plans(c.plan_keys, lesson.plan_keys)


def _locked(user, c: Course, lesson: Lesson) -> bool:
    return is_locked(user, _lesson_free(c, lesson), _lesson_keys(c, lesson))


def _done(db: Session, user_id) -> set:
    return set(db.scalars(select(LessonProgress.lesson_id).where(LessonProgress.user_id == user_id)))


def _course_or_404(db: Session, course_id: uuid.UUID, cu: CurrentUser) -> Course:
    """Published, and either a Benchmark course or one by the student's own teacher."""
    c = db.get(Course, course_id)
    if not c or c.status != ContentStatus.PUBLISHED or not teachers.sees_course(cu.user, c):
        raise HTTPException(404, "Course not found")
    return c


def _image_url(c: Course) -> str | None:
    return content_images.url(c, f"/api/courses/{c.id}/image")


def _duration(lessons: list[Lesson]) -> int | None:
    """Total of the durations entered for these lessons; None when none has one."""
    known = [x.duration_minutes for x in lessons if x.duration_minutes]
    return sum(known) if known else None


def _next_lesson(lessons: list[Lesson], done: set) -> Lesson | None:
    """Where Start / Resume goes: the first lesson not finished, or the first one when all are finished."""
    return next((x for x in lessons if x.id not in done), lessons[0] if lessons else None)


@router.get("/courses")
def courses(language: str = "", cu: CurrentUser = Depends(current_user), db: Session = Depends(get_db)):
    """Courses for every language plus those for the chosen one ("" = the student's own, "all" = every course)."""
    done = _done(db, cu.id)
    names = PlanNames(db)
    out = []
    query = select(Course).where(Course.status == ContentStatus.PUBLISHED).order_by(Course.sort_order, Course.title)
    query = teachers.visible_courses(query, cu.user)
    try:
        pair = languages.student_pair(db, cu.user, language)
    except languages.LanguageRuleError as e:
        raise HTTPException(400, str(e)) from e
    if pair:
        query = query.where(or_(Course.language_pair_id.is_(None), Course.language_pair_id == pair.id))
    for c in db.scalars(query):
        lessons = _visible_lessons(c)
        nxt = _next_lesson(lessons, done)
        out.append({"id": str(c.id), "title": c.title, "description": c.description, "lessons": len(lessons),
                    "duration_minutes": _duration(lessons), "image_url": _image_url(c),
                    "next_lesson": {"id": str(nxt.id), "locked": _locked(cu.user, c, nxt)} if nxt else None,
                    "teacher": c.owner.full_name if c.owner else None,
                    "language_name": c.language_pair.lote.name if c.language_pair else None,
                    "completed": sum(1 for lesson in lessons if lesson.id in done),
                    "free_lessons": sum(1 for lesson in lessons if _lesson_free(c, lesson)),
                    "locked": all(_locked(cu.user, c, lesson) for lesson in lessons) if lessons else False,
                    "plans": names(c.is_free, c.plan_keys)})
    return out


@router.get("/courses/{course_id}")
def course(course_id: uuid.UUID, cu: CurrentUser = Depends(current_user), db: Session = Depends(get_db)):
    c = _course_or_404(db, course_id, cu)
    done = _done(db, cu.id)
    numbers = outline_svc.display_numbers(c)
    names = PlanNames(db)

    def item(lesson: Lesson) -> dict:
        return {"id": str(lesson.id), "lesson_number": lesson.lesson_number, "number": numbers[lesson.id],
                "title": lesson.title, "is_free": _lesson_free(c, lesson), "locked": _locked(cu.user, c, lesson),
                "plans": names(_lesson_free(c, lesson), _lesson_keys(c, lesson)),
                "completed": lesson.id in done, "has_video": bool(lesson.video_url),
                "duration_minutes": lesson.duration_minutes}

    groups = outline_svc.outline(c)
    return {"id": str(c.id), "title": c.title, "description": c.description, "image_url": _image_url(c),
            "banner_url": content_images.url(c, f"/api/courses/{c.id}/banner", "banner_key"),
            "at_a_glance_html": c.at_a_glance_html,  # sanitised on write
            "duration_minutes": _duration([x for g in groups for x in g.lessons]),
            "chapters": [{"id": str(g.chapter.id) if g.chapter else None, "number": g.chapter.number if g.chapter else None,
                          "title": g.chapter.title if g.chapter else None, "duration_minutes": _duration(g.lessons),
                          "lessons": [item(x) for x in g.lessons]}
                         for g in groups],
            "lessons": [item(x) for g in groups for x in g.lessons]}


class ReviewIn(BaseModel):
    rating: int = Field(ge=1, le=10)
    review: str = Field(default="", max_length=2000)


def _review(db: Session, course_id: uuid.UUID, user_id: uuid.UUID) -> dict:
    r = db.scalar(select(CourseReview).where(CourseReview.course_id == course_id, CourseReview.user_id == user_id))
    return {"rating": r.rating if r else None, "review": r.review if r else ""}


@router.get("/courses/{course_id}/review")
def my_review(course_id: uuid.UUID, cu: CurrentUser = Depends(current_user), db: Session = Depends(get_db)):
    _course_or_404(db, course_id, cu)
    return _review(db, course_id, cu.id)


@router.put("/courses/{course_id}/review")
def save_review(course_id: uuid.UUID, body: ReviewIn, cu: CurrentUser = Depends(current_user),
                db: Session = Depends(get_db)):
    """The student's rating of the course; sending it again replaces it. Only for a course they can open a lesson of."""
    c = _course_or_404(db, course_id, cu)
    if all(_locked(cu.user, c, x) for x in _visible_lessons(c)):
        raise HTTPException(403, "You can rate a course once you have access to it")
    values = {"rating": body.rating, "review": body.review.strip(), "updated_at": utcnow()}
    db.execute(insert(CourseReview).values(id=uuid.uuid4(), course_id=c.id, user_id=cu.id, created_at=utcnow(), **values)
               .on_conflict_do_update(index_elements=["course_id", "user_id"], set_=values))
    db.commit()
    return _review(db, course_id, cu.id)


@router.get("/courses/{course_id}/image")
def course_image(course_id: uuid.UUID, cu: CurrentUser = Depends(current_user), db: Session = Depends(get_db)):
    """The thumbnail (course card)."""
    return _image(db, course_id, cu, "image_key")


@router.get("/courses/{course_id}/banner")
def course_banner(course_id: uuid.UUID, cu: CurrentUser = Depends(current_user), db: Session = Depends(get_db)):
    """The wide banner on the Course Overview page."""
    return _image(db, course_id, cu, "banner_key")


def _image(db: Session, course_id: uuid.UUID, cu: CurrentUser, field: str):
    """Also shown on locked courses. Drafts: only to whoever can edit the course (editor preview)."""
    c = db.get(Course, course_id)
    editor = c and (cu.user.is_admin or c.owner_id == cu.id)
    if not c or not (editor or (c.status == ContentStatus.PUBLISHED and teachers.sees_course(cu.user, c))):
        raise HTTPException(404, "Course not found")
    res = content_images.response(c, field)
    if res is None:
        raise HTTPException(404, "No image")
    return res


@router.get("/lessons/{lesson_id}")
def lesson(lesson_id: uuid.UUID, cu: CurrentUser = Depends(current_user), db: Session = Depends(get_db)):
    les = db.get(Lesson, lesson_id)
    if not les or les.status != ContentStatus.PUBLISHED:
        raise HTTPException(404, "Lesson not found")
    c = _course_or_404(db, les.course_id, cu)
    ensure_access(cu.user, _lesson_free(c, les), _lesson_keys(c, les))
    visible = _visible_lessons(c)
    idx = next(i for i, x in enumerate(visible) if x.id == les.id)
    nxt = visible[idx + 1] if idx + 1 < len(visible) else None
    prev = visible[idx - 1] if idx > 0 else None
    return {"id": str(les.id), "course_id": str(c.id), "course_title": c.title, "lesson_number": les.lesson_number,
            "number": outline_svc.display_numbers(c)[les.id],
            "chapter": {"number": les.chapter.number, "title": les.chapter.title} if les.chapter else None,
            "title": les.title, "video_url": les.video_url, "html_content": les.html_content,  # sanitised on write
            "notes_html": les.notes_html, "duration_minutes": les.duration_minutes,
            "links": lesson_links.as_list(les, lambda x: f"/api/lessons/{les.id}/links/{x.id}/file"),
            "completed": les.id in _done(db, cu.id),
            "next": {"id": str(nxt.id), "title": nxt.title, "locked": _locked(cu.user, c, nxt)} if nxt else None,
            "previous": {"id": str(prev.id), "title": prev.title} if prev else None}


@router.get("/lessons/{lesson_id}/links/{link_id}/file")
def lesson_file(lesson_id: uuid.UUID, link_id: uuid.UUID, cu: CurrentUser = Depends(current_user),
                db: Session = Depends(get_db)):
    lesson(lesson_id, cu, db)  # same visibility and access checks
    link = db.get(LessonLink, link_id)
    if not link or link.lesson_id != lesson_id:
        raise HTTPException(404, "File not found")
    return lesson_links.response(link)


@router.post("/lessons/{lesson_id}/complete")
def complete(lesson_id: uuid.UUID, cu: CurrentUser = Depends(current_user), db: Session = Depends(get_db)):
    lesson(lesson_id, cu, db)  # same visibility and access checks
    if not db.scalar(select(LessonProgress).where(LessonProgress.user_id == cu.id, LessonProgress.lesson_id == lesson_id)):
        db.add(LessonProgress(user_id=cu.id, lesson_id=lesson_id))
        les = db.get(Lesson, lesson_id)
        activity.record(db, cu.user, "lesson_completed", f"Completed lesson: {les.title}", lesson_id=lesson_id,
                        course_id=les.course_id)
        db.commit()
    return {"completed": True}


@router.delete("/lessons/{lesson_id}/complete")
def uncomplete(lesson_id: uuid.UUID, cu: CurrentUser = Depends(current_user), db: Session = Depends(get_db)):
    db.execute(delete(LessonProgress).where(LessonProgress.user_id == cu.id, LessonProgress.lesson_id == lesson_id))
    db.commit()
    return {"completed": False}
