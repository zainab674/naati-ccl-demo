"""Courses, plans and payments, site content, imports, email log, job queue, content protection."""
import uuid
from datetime import datetime

from sqlalchemy import JSON, ForeignKey, Integer, String, Text, UniqueConstraint, false as sa_false
from sqlalchemy.orm import Mapped, mapped_column, relationship

from ..db import Base, IdMixin, utcnow
from .enums import ContentStatus, EmailStatus, ImportStatus, ImportType, JobStatus, enum_col

# ------------------------------------------------------------------ courses

class Course(IdMixin, Base):
    __tablename__ = "courses"
    key: Mapped[str] = mapped_column(String(120), unique=True, index=True)
    title: Mapped[str] = mapped_column(String(200))
    description: Mapped[str] = mapped_column(Text, default="")
    status: Mapped[ContentStatus] = mapped_column(enum_col(ContentStatus), default=ContentStatus.DRAFT)
    sort_order: Mapped[int] = mapped_column(default=0)
    is_free: Mapped[bool] = mapped_column(default=False)
    # Plan keys (Plan.key) that unlock this when it is not free; [] = any paid plan. See deps.can_open.
    plan_keys: Mapped[list] = mapped_column(JSON, default=list, server_default="[]")
    # None = for every language (e.g. the introduction); otherwise e.g. exam preparation for one language.
    language_pair_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("language_pairs.id"), nullable=True,
                                                               index=True)
    # None = a Benchmark course for every student; otherwise the teacher who made it, shown only to their students.
    owner_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"), nullable=True, index=True)
    image_key: Mapped[str] = mapped_column(String(400), default="")  # thumbnail (course card); content_images.py
    banner_key: Mapped[str] = mapped_column(String(400), default="")  # wide banner on the Course Overview page
    at_a_glance_html: Mapped[str] = mapped_column(Text, default="")  # Course Overview section; sanitised on write

    language_pair = relationship("LanguagePair", lazy="joined")
    owner = relationship("User")
    lessons: Mapped[list["Lesson"]] = relationship(
        back_populates="course", order_by="Lesson.lesson_number", cascade="all, delete-orphan")
    chapters: Mapped[list["CourseChapter"]] = relationship(
        back_populates="course", order_by="CourseChapter.number", cascade="all, delete-orphan")


class CourseChapter(IdMixin, Base):
    """A group of lessons ("Chapter 2: Interpreting Skills"). Lessons without a chapter are listed after the chapters."""
    __tablename__ = "course_chapters"
    __table_args__ = (UniqueConstraint("course_id", "number"),)
    course_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("courses.id", ondelete="CASCADE"), index=True)
    number: Mapped[int] = mapped_column(Integer)
    title: Mapped[str] = mapped_column(String(200))

    course: Mapped[Course] = relationship(back_populates="chapters")


class Lesson(IdMixin, Base):
    __tablename__ = "lessons"
    __table_args__ = (UniqueConstraint("course_id", "lesson_number"),)
    course_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("courses.id", ondelete="CASCADE"), index=True)
    lesson_number: Mapped[int] = mapped_column(Integer)
    title: Mapped[str] = mapped_column(String(200))
    video_url: Mapped[str] = mapped_column(String(1000), default="")
    html_content: Mapped[str] = mapped_column(Text, default="")  # sanitised on write
    notes_html: Mapped[str] = mapped_column(Text, default="")  # shown under the lesson text; sanitised on write
    duration_minutes: Mapped[int | None] = mapped_column(Integer, nullable=True)  # as entered; never estimated
    is_free: Mapped[bool] = mapped_column(default=False)
    # Plan keys (Plan.key) that unlock this when it is not free; [] = any paid plan. Also limited by the course's plans. See deps.can_open.
    plan_keys: Mapped[list] = mapped_column(JSON, default=list, server_default="[]")
    status: Mapped[ContentStatus] = mapped_column(enum_col(ContentStatus), default=ContentStatus.PUBLISHED)
    chapter_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("course_chapters.id", ondelete="SET NULL"),
                                                         nullable=True, index=True)

    course: Mapped[Course] = relationship(back_populates="lessons")
    chapter = relationship("CourseChapter")
    links: Mapped[list["LessonLink"]] = relationship(
        back_populates="lesson", order_by="LessonLink.sort_order", cascade="all, delete-orphan")


class LessonLink(IdMixin, Base):
    """One item under "Links and Downloads": a file stored privately (served with the lesson's access, as a download)
    or a web address. Exactly one of file_key / url is set."""
    __tablename__ = "lesson_links"
    lesson_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("lessons.id", ondelete="CASCADE"), index=True)
    sort_order: Mapped[int] = mapped_column(Integer, default=0)
    label: Mapped[str] = mapped_column(String(200), default="")  # shown instead of the file name / address
    url: Mapped[str] = mapped_column(String(1000), default="")
    file_key: Mapped[str] = mapped_column(String(400), default="")
    file_name: Mapped[str] = mapped_column(String(255), default="")
    file_size: Mapped[int] = mapped_column(Integer, default=0)
    content_type: Mapped[str] = mapped_column(String(100), default="")
    source_url: Mapped[str] = mapped_column(String(1000), default="")  # courses.csv pdf_url the file was fetched from

    lesson: Mapped[Lesson] = relationship(back_populates="links")


class LessonProgress(IdMixin, Base):
    __tablename__ = "lesson_progress"
    __table_args__ = (UniqueConstraint("user_id", "lesson_id"),)
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    lesson_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("lessons.id", ondelete="CASCADE"))
    completed_at: Mapped[datetime] = mapped_column(default=utcnow)


class CourseReview(IdMixin, Base):
    """A student's rating (1 to 10) and optional review of a course. One per student and course; they can change it."""
    __tablename__ = "course_reviews"
    __table_args__ = (UniqueConstraint("course_id", "user_id"),)
    course_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("courses.id", ondelete="CASCADE"), index=True)
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    rating: Mapped[int] = mapped_column(Integer)
    review: Mapped[str] = mapped_column(Text, default="")

    user = relationship("User")


# ------------------------------------------------------------------ plans and payments

class Plan(IdMixin, Base):
    __tablename__ = "plans"
    key: Mapped[str] = mapped_column(String(60), unique=True)        # self-study | coaching
    name: Mapped[str] = mapped_column(String(100))
    stripe_price_id: Mapped[str] = mapped_column(String(100), default="")
    price_display: Mapped[str] = mapped_column(String(60), default="")
    description: Mapped[str] = mapped_column(Text, default="")
    features: Mapped[list] = mapped_column(JSON, default=list)
    contact_only: Mapped[bool] = mapped_column(default=False)        # Coaching: "Contact us" until booking exists
    active: Mapped[bool] = mapped_column(default=True)
    sort_order: Mapped[int] = mapped_column(default=0)
    # One-off plans: days of access one payment buys (e.g. 30 or 90). None = a recurring Stripe subscription.
    access_days: Mapped[int | None] = mapped_column(Integer, nullable=True)
    # Plan card on the pricing pages, edited in Admin > Plans and pricing (empty = the site_content.json text).
    tagline: Mapped[str] = mapped_column(String(200), default="", server_default="")
    cta_label: Mapped[str] = mapped_column(String(60), default="", server_default="")      # button text
    contact_email: Mapped[str] = mapped_column(String(200), default="", server_default="")  # for contact-only plans
    highlight: Mapped[bool] = mapped_column(default=False, server_default=sa_false())      # "Most popular" badge


class Subscription(IdMixin, Base):
    __tablename__ = "subscriptions"
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    plan_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("plans.id"), nullable=True)
    stripe_subscription_id: Mapped[str | None] = mapped_column(String(100), unique=True, nullable=True)
    stripe_checkout_session_id: Mapped[str | None] = mapped_column(String(200), nullable=True)
    status: Mapped[str] = mapped_column(String(30))                   # raw Stripe status
    current_period_end: Mapped[datetime | None] = mapped_column(nullable=True)
    cancel_at_period_end: Mapped[bool] = mapped_column(default=False)
    last_event_at: Mapped[datetime | None] = mapped_column(nullable=True)  # newest Stripe event applied
    # "stripe" (subscription), "one_off" (one payment for a number of days; status "paid"), or "manual" for access
    # granted by a teacher (status: active / trialing / revoked). Period end = end date.
    source: Mapped[str] = mapped_column(String(20), default="stripe", server_default="stripe")
    granted_by_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    note: Mapped[str] = mapped_column(Text, default="", server_default="")

    plan = relationship("Plan", lazy="joined")


class Payment(IdMixin, Base):
    __tablename__ = "payments"
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    plan_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("plans.id"), nullable=True)
    stripe_invoice_id: Mapped[str | None] = mapped_column(String(100), unique=True, nullable=True)
    stripe_payment_intent_id: Mapped[str | None] = mapped_column(String(100), nullable=True)
    stripe_checkout_session_id: Mapped[str | None] = mapped_column(String(200), nullable=True)
    amount: Mapped[int] = mapped_column(default=0)                    # minor units (cents)
    currency: Mapped[str] = mapped_column(String(10), default="aud")
    status: Mapped[str] = mapped_column(String(30), default="paid")
    receipt_url: Mapped[str] = mapped_column(String(1000), default="")


class StripeEvent(IdMixin, Base):
    """Processed webhook events; the unique event id makes the webhook idempotent."""
    __tablename__ = "stripe_events"
    event_id: Mapped[str] = mapped_column(String(100), unique=True)
    event_type: Mapped[str] = mapped_column(String(100))
    payload: Mapped[dict] = mapped_column(JSON, default=dict)


# ------------------------------------------------------------------ dashboard announcements

class Announcement(IdMixin, Base):
    """A slide in the student dashboard carousel: a live group session, a 1-on-1 class, or news. Shown while
    Published and inside its optional date window, to every language or one language."""
    __tablename__ = "announcements"
    kind: Mapped[str] = mapped_column(String(30), default="news")  # live_session | class | news
    title: Mapped[str] = mapped_column(String(200))
    body: Mapped[str] = mapped_column(Text, default="")
    event_at: Mapped[datetime | None] = mapped_column(nullable=True)  # when the session or class happens
    link_url: Mapped[str] = mapped_column(String(1000), default="")
    link_label: Mapped[str] = mapped_column(String(60), default="")
    starts_at: Mapped[datetime | None] = mapped_column(nullable=True)  # show from (None = now)
    ends_at: Mapped[datetime | None] = mapped_column(nullable=True)    # hide after (None = until unpublished)
    language_pair_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("language_pairs.id"), nullable=True)
    status: Mapped[ContentStatus] = mapped_column(enum_col(ContentStatus), default=ContentStatus.DRAFT)
    sort_order: Mapped[int] = mapped_column(default=0)

    language_pair = relationship("LanguagePair", lazy="joined")


# ------------------------------------------------------------------ site, imports, email

class SiteContent(IdMixin, Base):
    __tablename__ = "site_content"
    key: Mapped[str] = mapped_column(String(100), unique=True)
    value: Mapped[dict | list] = mapped_column(JSON, default=dict)


class ImportJob(IdMixin, Base):
    __tablename__ = "import_jobs"
    type: Mapped[ImportType] = mapped_column(enum_col(ImportType))
    file_name: Mapped[str] = mapped_column(String(255))
    file_key: Mapped[str] = mapped_column(String(300), default="")    # uploaded CSV in storage
    status: Mapped[ImportStatus] = mapped_column(enum_col(ImportStatus))
    dry_run_report: Mapped[dict] = mapped_column(JSON, default=dict)
    counts: Mapped[dict] = mapped_column(JSON, default=dict)
    progress: Mapped[dict] = mapped_column(JSON, default=dict)        # media ingest progress
    error: Mapped[str] = mapped_column(Text, default="")
    created_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    committed_at: Mapped[datetime | None] = mapped_column(nullable=True)


class EmailLog(IdMixin, Base):
    __tablename__ = "email_logs"
    to: Mapped[str] = mapped_column(String(255), index=True)
    template: Mapped[str] = mapped_column(String(60))
    subject: Mapped[str] = mapped_column(String(255), default="")
    status: Mapped[EmailStatus] = mapped_column(enum_col(EmailStatus))
    provider: Mapped[str] = mapped_column(String(30), default="")
    provider_id: Mapped[str] = mapped_column(String(200), default="")
    error: Mapped[str] = mapped_column(Text, default="")
    user_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True)


# ------------------------------------------------------------------ background jobs

class Job(IdMixin, Base):
    """Postgres-backed job queue (SELECT ... FOR UPDATE SKIP LOCKED). No Redis needed."""
    __tablename__ = "jobs"
    kind: Mapped[str] = mapped_column(String(60), index=True)
    payload: Mapped[dict] = mapped_column(JSON, default=dict)
    status: Mapped[JobStatus] = mapped_column(enum_col(JobStatus), default=JobStatus.QUEUED, index=True)
    attempts: Mapped[int] = mapped_column(default=0)
    max_attempts: Mapped[int] = mapped_column(default=3)
    run_after: Mapped[datetime] = mapped_column(default=utcnow, index=True)
    last_error: Mapped[str] = mapped_column(Text, default="")
    finished_at: Mapped[datetime | None] = mapped_column(nullable=True)


# ------------------------------------------------------------------ content protection (from the demo)

class PlayGrant(IdMixin, Base):
    """One permission to stream one segment once. Bound to the segment attempt and the login session."""
    __tablename__ = "play_grants"
    segment_attempt_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("segment_attempts.id", ondelete="CASCADE"), index=True)
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    session_id: Mapped[str] = mapped_column(String(40))
    expires_at: Mapped[datetime]
    key_fetches: Mapped[int] = mapped_column(default=0)
    part: Mapped[str] = mapped_column(String(10), default="segment", server_default="segment")  # segment | intro


class SecurityEvent(IdMixin, Base):
    __tablename__ = "security_events"
    user_id: Mapped[uuid.UUID | None] = mapped_column(nullable=True, index=True)
    kind: Mapped[str] = mapped_column(String(40))
    detail: Mapped[str] = mapped_column(Text, default="")
    ip: Mapped[str] = mapped_column(String(64), default="")


# ------------------------------------------------------------------ platform settings (admin-editable)

class PlatformSetting(IdMixin, Base):
    """Admin-edited platform settings by key ("theme", "email"). Secret values inside are encrypted (services/platform)."""
    __tablename__ = "platform_settings"
    key: Mapped[str] = mapped_column(String(60), unique=True)
    value: Mapped[dict] = mapped_column(JSON, default=dict)
    updated_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"), nullable=True)
