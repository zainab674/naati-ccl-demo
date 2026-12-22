"""Idempotent base data: languages, their English pairs and scoring guidance, topics, plans, the launch course shells,
first admin.

    python -m app.seed

Safe to run on every deploy: existing rows are kept; the admin account is kept in sync with ADMIN_EMAIL /
ADMIN_PASSWORD. No demo students, reviews or prices are created here.
"""
import logging

from sqlalchemy import select
from sqlalchemy.orm import Session

from .db import SessionLocal
from .models import (ContentStatus, Course, Language, LanguageScoringConfig, LanguageType, Plan, SiteContent, Topic, User,
                     UserRole)
from .routers.public import get_content
from .seed_languages import LANGUAGES, SCORING
from .services import platform
from .security import hash_password, verify_password
from .services.languages import get_or_create_pair
from .settings import get_settings

log = logging.getLogger("seed")

# Common CCL dialogue domains.
TOPICS = ["Health", "Legal", "Financial", "Education", "Community", "Consumer Affairs", "Immigration and Settlement",
          "Employment", "Housing", "Social Services", "Business", "Insurance"]

# The two MVP courses named in the client brief, created once as empty Drafts so admins only add lessons (in the
# course editor, or courses.csv with these course_key values). Titles only: Benchmark supplies the lessons.
LAUNCH_COURSES = [
    {"key": "intro-to-ccl", "title": "Introduction to CCL Test", "is_free": True, "lote": None, "sort_order": 1},
    {"key": "exam-prep-fil", "title": "Exam Preparation (Filipino to English)", "is_free": False, "lote": "fil",
     "sort_order": 2},
]

COURSES_SETTING = "courses"  # {"deleted": [keys]}: launch courses an admin deleted, not to be created again

PLANS = [
    {"key": "self-study", "name": "Self-Study", "sort_order": 1, "contact_only": False, "highlight": True},
    {"key": "coaching", "name": "Coaching", "sort_order": 2, "contact_only": True},
]
PLANS_SETTING = "plans"  # {"admin_managed": true} once an admin has changed plans


def _fill_plan_card(db: Session, plan: Plan) -> None:
    """A new default plan starts with the card text from the site content (as migration d2f9b4a7c613 does)."""
    c = get_content(db, plan.key) or {}
    plan.name = (c.get("title") or plan.name)[:100]
    plan.tagline = (c.get("tagline") or "")[:200]
    plan.cta_label = (c.get("cta") or "")[:60]
    plan.contact_email = (c.get("contact_email") or "")[:200]
    plan.description = c.get("description") or ""
    plan.features = list(c.get("included") or [])


def seed(db: Session) -> None:
    s = get_settings()
    langs = {}
    for spec in LANGUAGES:
        lang = db.scalar(select(Language).where(Language.code == spec["code"]))
        if not lang:
            lang = Language(**spec)
            db.add(lang)
            db.flush()
            log.info("created language %s", spec["code"])
        langs[spec["code"]] = lang
    for code, lang in langs.items():
        if lang.language_type == LanguageType.LOTE:
            get_or_create_pair(db, langs["en"], lang)
            if code in SCORING and not db.scalar(select(LanguageScoringConfig).where(
                    LanguageScoringConfig.language_id == lang.id)):
                db.add(LanguageScoringConfig(language_id=lang.id, **SCORING[code]))

    for i, name in enumerate(TOPICS):
        if not db.scalar(select(Topic).where(Topic.name == name)):
            db.add(Topic(name=name, sort_order=i))

    deleted = platform.get_value(db, COURSES_SETTING).get("deleted", [])
    for spec in LAUNCH_COURSES:
        if spec["key"] not in deleted and not db.scalar(select(Course.id).where(Course.key == spec["key"])):
            pair = get_or_create_pair(db, langs["en"], langs[spec["lote"]]) if spec["lote"] else None
            db.add(Course(key=spec["key"], title=spec["title"], is_free=spec["is_free"], sort_order=spec["sort_order"],
                          status=ContentStatus.DRAFT, language_pair_id=pair.id if pair else None))
            log.info("created draft course %s", spec["key"])

    # Default plans and their env Stripe prices apply until an admin first changes plans in Admin > Plans and
    # pricing; after that the seed leaves plans alone (no re-creating a deleted plan, no restoring a removed price).
    if not platform.get_value(db, PLANS_SETTING).get("admin_managed"):
        prices = {"self-study": s.stripe_price_self_study, "coaching": s.stripe_price_coaching}
        for spec in PLANS:
            plan = db.scalar(select(Plan).where(Plan.key == spec["key"]))
            if not plan:
                plan = Plan(**spec)
                _fill_plan_card(db, plan)
                db.add(plan)
            if prices[spec["key"]]:
                plan.stripe_price_id = prices[spec["key"]]
                plan.contact_only = False

    if s.admin_email and s.admin_password:
        email = s.admin_email.strip().lower()
        admin = db.scalar(select(User).where(User.email == email))
        if not admin:
            db.add(User(email=email, first_name=s.admin_first_name, last_name=s.admin_last_name,
                        password_hash=hash_password(s.admin_password), role=UserRole.ADMIN))
            log.info("created admin %s", email)
        else:
            admin.role = UserRole.ADMIN
            if not verify_password(s.admin_password, admin.password_hash):
                admin.password_hash = hash_password(s.admin_password)
    db.commit()


# Development only (`python -m app.seed --dev`): clearly marked placeholder reviews so the layout can be checked.
DEV_REVIEWS = [
    {"name": "Sample reviewer", "text": "Sample review, replace before launch.", "rating": 5, "placeholder": True},
    {"name": "Sample reviewer", "text": "Sample review, replace before launch.", "rating": 5, "placeholder": True},
]


def seed_dev(db: Session) -> None:
    if get_settings().is_production:
        raise RuntimeError("--dev seed data must not be loaded in production")
    if not db.scalar(select(SiteContent).where(SiteContent.key == "reviews")):
        db.add(SiteContent(key="reviews", value=DEV_REVIEWS))
    db.commit()


def main() -> None:
    import sys

    logging.basicConfig(level=logging.INFO)
    with SessionLocal() as db:
        seed(db)
        if "--dev" in sys.argv:
            seed_dev(db)
    log.info("seed complete")


if __name__ == "__main__":
    main()
