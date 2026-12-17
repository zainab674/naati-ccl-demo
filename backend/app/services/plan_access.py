"""Plan-specific access helpers for responses: which plans unlock an item, by name, for "Coaching plan" labels."""
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import Plan


class PlanNames:
    """Plan key -> name, loaded once per request."""

    def __init__(self, db: Session):
        self.names = {p.key: p.name for p in db.scalars(select(Plan))}

    def __call__(self, is_free: bool, plan_keys: list | None) -> list[str]:
        """The names of the plans that unlock a paid item; [] when it is free or any plan opens it."""
        if is_free or not plan_keys:
            return []
        return [self.names.get(k, k) for k in plan_keys]


def lesson_plans(course_keys: list | None, lesson_keys: list | None) -> list:
    """A lesson needs a plan allowed by its course and by itself: the common plans when both list some."""
    if course_keys and lesson_keys:
        common = [k for k in lesson_keys if k in course_keys]
        return common or ["__none__"]  # no plan opens it (only "All plans" access and staff)
    return list(course_keys or lesson_keys or [])


def clean_keys(db: Session, keys: list | None) -> list[str]:
    """Plan keys as given by an admin or a CSV: known keys only, no repeats, in plan order. Unknown keys raise."""
    if not keys:
        return []
    plans = db.scalars(select(Plan).order_by(Plan.sort_order, Plan.name)).all()
    known = {p.key for p in plans}
    wanted = {str(k).strip().lower() for k in keys if str(k).strip()}
    unknown = sorted(wanted - known)
    if unknown:
        raise ValueError(f"Unknown plan: {', '.join(unknown)}. Plans: {', '.join(sorted(known))}")
    return [p.key for p in plans if p.key in wanted]


def set_plan_keys(db: Session, obj, keys: list | None) -> None:
    """Store an item's plan list from an admin edit; an unknown plan is a 400."""
    from fastapi import HTTPException

    try:
        obj.plan_keys = clean_keys(db, keys)
    except ValueError as e:
        raise HTTPException(400, str(e)) from e


def forget_plan(db: Session, key: str) -> None:
    """A deleted plan is taken off every item's plan list (an item left with no plans opens with any paid plan)."""
    from ..models import Course, Dialogue, Lesson, MockTest, Resource

    for model in (Dialogue, MockTest, Course, Lesson, Resource):
        for obj in db.scalars(select(model)):
            if key in (obj.plan_keys or []):
                obj.plan_keys = [k for k in obj.plan_keys if k != key]
