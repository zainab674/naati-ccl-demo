"""Admin > Plans and pricing: the plans students can buy, their Stripe price and what the pricing pages show."""
import logging
import re
import uuid

import stripe
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import and_, func, or_, select
from sqlalchemy.orm import Session

from ..db import get_db, utcnow
from ..deps import CurrentUser, require_admin
from ..models import Course, Dialogue, MockTest, Payment, Plan, Resource, Subscription, User
from ..seed import PLANS_SETTING
from ..services import billing, platform
from ..services.plan_access import clean_keys, forget_plan
from ..settings import get_settings

router = APIRouter(prefix="/api/admin/plans", tags=["admin"], dependencies=[Depends(require_admin)])
log = logging.getLogger("admin_plans")
KEY_RE = re.compile(r"^[a-z0-9][a-z0-9-]{1,58}$")
PRICE_RE = re.compile(r"^price_[A-Za-z0-9]+$")


def _usage(db: Session, plan_id) -> int:
    subs = db.scalar(select(func.count()).select_from(Subscription).where(Subscription.plan_id == plan_id)) or 0
    pays = db.scalar(select(func.count()).select_from(Payment).where(Payment.plan_id == plan_id)) or 0
    students = db.scalar(select(func.count()).select_from(User).where(User.plan_id == plan_id)) or 0
    return subs + pays + students


def plan_admin_dict(db: Session, p: Plan) -> dict:
    active_subs = db.scalar(select(func.count()).select_from(Subscription).where(
        Subscription.plan_id == p.id, or_(Subscription.status.in_(["active", "trialing", "past_due"]),
                                          and_(Subscription.source == billing.ONE_OFF, Subscription.status == "paid",
                                               Subscription.current_period_end > utcnow())))) or 0
    return {
        "id": str(p.id), "key": p.key, "name": p.name, "tagline": p.tagline, "description": p.description,
        "features": p.features or [], "price_display": p.price_display, "stripe_price_id": p.stripe_price_id,
        "price_shown": billing.price_display(p), "contact_only": p.contact_only, "contact_email": p.contact_email,
        "cta_label": p.cta_label, "highlight": p.highlight, "active": p.active, "sort_order": p.sort_order,
        "buyable": not p.contact_only and bool(p.stripe_price_id), "active_subscriptions": active_subs,
        "used": _usage(db, p.id) > 0, "access_days": p.access_days,
    }


def _admin_managed(db: Session, cu: CurrentUser) -> None:
    """From now on the seed leaves plans alone (see seed.py)."""
    platform.set_value(db, PLANS_SETTING, {**platform.get_value(db, PLANS_SETTING), "admin_managed": True}, cu.id)


def _list(db: Session) -> list[dict]:
    return [plan_admin_dict(db, p) for p in db.scalars(select(Plan).order_by(Plan.sort_order, Plan.name))]


@router.get("")
def list_plans(db: Session = Depends(get_db)):
    return {"plans": _list(db), "stripe_configured": bool(get_settings().stripe_secret_key),
            "checkout_mode": get_settings().stripe_checkout_mode}


class PlanIn(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=100)
    tagline: str | None = Field(default=None, max_length=200)
    description: str | None = Field(default=None, max_length=5000)
    features: list[str] | None = Field(default=None, max_length=30)
    price_display: str | None = Field(default=None, max_length=60)
    stripe_price_id: str | None = Field(default=None, max_length=100)
    contact_only: bool | None = None
    contact_email: str | None = Field(default=None, max_length=200)
    cta_label: str | None = Field(default=None, max_length=60)
    highlight: bool | None = None
    active: bool | None = None
    # Days of access one payment buys; 0 = no fixed length (a recurring subscription).
    access_days: int | None = Field(default=None, ge=0, le=3650)


class PlanCreate(PlanIn):
    key: str
    name: str = Field(min_length=1, max_length=100)


def _apply(db: Session, p: Plan, body: PlanIn) -> None:
    data = body.model_dump(exclude_unset=True)
    for k in ("name", "tagline", "description", "price_display", "stripe_price_id", "contact_email", "cta_label"):
        if k in data and data[k] is not None:
            data[k] = data[k].strip()
    if data.get("features") is not None:
        data["features"] = [f.strip()[:200] for f in data["features"] if f and f.strip()]
    if data.get("stripe_price_id") and not PRICE_RE.match(data["stripe_price_id"]):
        raise HTTPException(400, "A Stripe price ID looks like price_1AbC... (copy it from the product in Stripe)")
    if data.get("contact_email") and "@" not in data["contact_email"]:
        raise HTTPException(400, "Contact email is not an email address")
    if data.get("access_days") is not None:
        p.access_days = data.pop("access_days") or None
    for k, v in data.items():
        if v is not None:  # None = not sent
            setattr(p, k, v)
    if p.highlight:  # one "Most popular" plan at a time
        for other in db.scalars(select(Plan).where(Plan.id != p.id, Plan.highlight)):
            other.highlight = False


@router.post("")
def create_plan(body: PlanCreate, cu: CurrentUser = Depends(require_admin), db: Session = Depends(get_db)):
    key = body.key.strip().lower()
    if not KEY_RE.match(key):
        raise HTTPException(400, "Key: lowercase letters, numbers and dashes (it becomes part of the enrol link)")
    if db.scalar(select(Plan.id).where(Plan.key == key)):
        raise HTTPException(409, "A plan with this key already exists")
    last = db.scalar(select(func.max(Plan.sort_order))) or 0
    p = Plan(key=key, name=body.name.strip(), sort_order=last + 1, active=False, contact_only=True)
    db.add(p)
    db.flush()
    _apply(db, p, PlanIn(**body.model_dump(exclude={"key"}, exclude_unset=True)))
    _admin_managed(db, cu)
    db.commit()
    return {"plans": _list(db), "id": str(p.id)}


@router.patch("/{plan_id}")
def update_plan(plan_id: uuid.UUID, body: PlanIn, cu: CurrentUser = Depends(require_admin),
                db: Session = Depends(get_db)):
    p = db.get(Plan, plan_id) or _missing()
    _apply(db, p, body)
    _admin_managed(db, cu)
    db.commit()
    return {"plans": _list(db)}


class MoveIn(BaseModel):
    direction: int = Field(ge=-1, le=1)


@router.post("/{plan_id}/move")
def move_plan(plan_id: uuid.UUID, body: MoveIn, cu: CurrentUser = Depends(require_admin),
              db: Session = Depends(get_db)):
    plans = list(db.scalars(select(Plan).order_by(Plan.sort_order, Plan.name)))
    i = next((n for n, x in enumerate(plans) if x.id == plan_id), None)
    if i is None:
        _missing()
    j = i + body.direction
    if 0 <= j < len(plans):
        plans[i], plans[j] = plans[j], plans[i]
    for n, x in enumerate(plans):
        x.sort_order = n + 1
    _admin_managed(db, cu)
    db.commit()
    return {"plans": _list(db)}


@router.delete("/{plan_id}")
def delete_plan(plan_id: uuid.UUID, cu: CurrentUser = Depends(require_admin), db: Session = Depends(get_db)):
    p = db.get(Plan, plan_id) or _missing()
    if _usage(db, p.id):
        raise HTTPException(409, "Students have this plan or bought it, so it is kept for their records. Hide it instead.")
    forget_plan(db, p.key)
    db.delete(p)
    _admin_managed(db, cu)
    db.commit()
    return {"plans": _list(db)}


@router.post("/{plan_id}/check-price")
def check_price(plan_id: uuid.UUID, db: Session = Depends(get_db)):
    """Read the plan's Stripe price, so the admin sees what Checkout will charge."""
    p = db.get(Plan, plan_id) or _missing()
    if not p.stripe_price_id:
        raise HTTPException(400, "This plan has no Stripe price ID")
    try:
        price = billing.client().v1.prices.retrieve(p.stripe_price_id)
    except billing.BillingNotConfigured as e:
        raise HTTPException(400, str(e)) from e
    except stripe.StripeError as e:
        log.info("price check failed for %s: %s", p.stripe_price_id, e)
        reason = getattr(e, "user_message", None) or "check the ID, and that it is a test or live price matching your key"
        raise HTTPException(400, f"Stripe could not find this price ({reason})") from e
    interval = price.recurring.interval if getattr(price, "recurring", None) else None
    return {"amount": billing.format_amount(price.unit_amount, price.currency, interval),
            "recurring": bool(interval), "active": bool(price.active),
            "expected": "recurring" if billing.checkout_mode(p) == "subscription" else "one-off",
            "matches_checkout_mode": bool(interval) == (billing.checkout_mode(p) == "subscription")}


# ------------------------------------------------------------------ what a plan unlocks

CONTENT = {"course": (Course, "Courses"), "mock_test": (MockTest, "Mock tests"), "dialogue": (Dialogue, "Practice dialogues"),
           "resource": (Resource, "Resources")}


def _access(obj, key: str) -> str:
    """free: everyone has it | all: any paid plan | this: this plan, maybe others too | other: other plans only."""
    if obj.is_free:
        return "free"
    if not obj.plan_keys:
        return "all"
    return "this" if key in obj.plan_keys else "other"


def _content(db: Session, p: Plan) -> dict:
    names = {x.key: x.name for x in db.scalars(select(Plan))}
    out = {}
    for kind, (model, _) in CONTENT.items():
        rows = db.scalars(select(model).order_by(model.sort_order, model.title)).all()
        out[kind] = [{
            "id": str(o.id), "title": o.title, "status": o.status.value, "access": _access(o, p.key),
            "language": o.language_pair.lote.name if getattr(o, "language_pair", None) else None,
            "plans": [names.get(k, k) for k in (o.plan_keys or [])],
        } for o in rows]
    return out


@router.get("/{plan_id}/content")
def plan_content(plan_id: uuid.UUID, db: Session = Depends(get_db)):
    """Every course, mock test, dialogue and resource, and whether this plan unlocks it."""
    p = db.get(Plan, plan_id) or _missing()
    return {"content": _content(db, p), "groups": {k: label for k, (_, label) in CONTENT.items()}}


class ContentIn(BaseModel):
    kind: str
    ids: list[uuid.UUID] = Field(min_length=1, max_length=2000)
    included: bool


@router.post("/{plan_id}/content")
def set_plan_content(plan_id: uuid.UUID, body: ContentIn, cu: CurrentUser = Depends(require_admin),
                     db: Session = Depends(get_db)):
    """Add items to this plan or take them out. An item can be in several plans: adding keeps its other plans.
    Free items stay free (everyone has them). Taking an item out of its only plan is refused: with no plan listed it
    would open for every paid plan, so the admin makes it Free or adds another plan first."""
    p = db.get(Plan, plan_id) or _missing()
    if body.kind not in CONTENT:
        raise HTTPException(400, f"Unknown content type: {body.kind}")
    model = CONTENT[body.kind][0]
    all_keys = [x.key for x in db.scalars(select(Plan).order_by(Plan.sort_order, Plan.name))]
    objs = db.scalars(select(model).where(model.id.in_(body.ids))).all()
    if len(objs) != len(set(body.ids)):
        raise HTTPException(404, "Some of these items no longer exist; reload the page")
    stuck = []
    for o in objs:
        if o.is_free:
            continue
        keys = list(o.plan_keys or [])
        if body.included:
            if keys and p.key not in keys:
                o.plan_keys = clean_keys(db, keys + [p.key])
        else:
            if not keys:  # any paid plan -> every plan but this one
                others = [k for k in all_keys if k != p.key]
                if not others:
                    stuck.append(o.title)
                    continue
                o.plan_keys = others
            elif p.key in keys:
                rest = [k for k in keys if k != p.key]
                if not rest:
                    stuck.append(o.title)
                    continue
                o.plan_keys = rest
    if stuck:
        db.rollback()
        raise HTTPException(409, f"This is the only plan that unlocks: {', '.join(stuck[:5])}"
                                 f"{' and more' if len(stuck) > 5 else ''}. Make it Free or add it to another plan first.")
    db.commit()
    return {"content": _content(db, p)}


def _missing():
    raise HTTPException(404, "Plan not found")
