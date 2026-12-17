"""Request dependencies: who is calling, and what they may open."""
import uuid
from dataclasses import dataclass

from fastapi import Cookie, Depends, HTTPException, Request
from sqlalchemy.orm import Session

from .db import get_db, utcnow
from .models import SubscriptionStatus, User
from .security import decode_session_token

# Subscription states that unlock paid content.
ACTIVE_PLAN_STATUSES = {SubscriptionStatus.ACTIVE, SubscriptionStatus.TRIAL}


@dataclass
class CurrentUser:
    user: User
    sid: str  # login session id (media grants are bound to it)

    @property
    def id(self) -> uuid.UUID:
        return self.user.id


def _load(db: Session, token: str | None) -> CurrentUser | None:
    claims = decode_session_token(token) if token else None
    if not claims:
        return None
    try:
        user = db.get(User, uuid.UUID(claims["sub"]))
    except (ValueError, KeyError):
        return None
    # session_version changes on password reset / logout-everywhere, which invalidates older cookies.
    if not user or not user.is_active or claims.get("ver", 0) != user.session_version:
        return None
    return CurrentUser(user, claims.get("sid", ""))


def optional_user(ccl_session: str | None = Cookie(default=None), db: Session = Depends(get_db)) -> CurrentUser | None:
    return _load(db, ccl_session)


def current_user(cu: CurrentUser | None = Depends(optional_user)) -> CurrentUser:
    if not cu:
        raise HTTPException(401, "Not signed in")
    return cu


def require_admin(cu: CurrentUser = Depends(current_user)) -> CurrentUser:
    if not cu.user.is_admin:
        raise HTTPException(403, "Admins only")
    return cu


def require_staff(cu: CurrentUser = Depends(current_user)) -> CurrentUser:
    """Admins and teachers (students, enrolment, attempt review)."""
    if not cu.user.is_staff:
        raise HTTPException(403, "Admins and teachers only")
    return cu


def effective_status(user: User) -> SubscriptionStatus:
    """The stored status, except that a manual grant past its end date counts as Expired."""
    if (user.subscription_status in ACTIVE_PLAN_STATUSES and user.access_expires_at is not None
            and user.access_expires_at <= utcnow()):
        return SubscriptionStatus.EXPIRED
    return user.subscription_status


def has_active_plan(user: User) -> bool:
    return user.is_staff or effective_status(user) in ACTIVE_PLAN_STATUSES


def requires_active_plan(cu: CurrentUser = Depends(current_user)) -> CurrentUser:
    """For routes that are paid-only with no free exceptions."""
    if not has_active_plan(cu.user):
        raise HTTPException(402, "An active plan is required")
    return cu


def plan_allows(user: User, plan_keys: list | None) -> bool:
    """Whether the student's plan is one of plan_keys ([] = any plan). Staff, and active access with no plan recorded
    (given by hand as "All plans", or before plans existed), open everything."""
    if user.is_staff or not plan_keys:
        return True
    return user.plan is None or user.plan.key in plan_keys


def can_open(user: User, is_free: bool, plan_keys: list | None = None) -> bool:
    """The one access rule: free items are open to any signed-in user; others need an active plan, and when the item
    lists plans (e.g. Coaching only), one of those plans."""
    return is_free or (has_active_plan(user) and plan_allows(user, plan_keys))


def ensure_access(user: User, is_free: bool, plan_keys: list | None = None) -> None:
    """402 when the user cannot open the item; the message names the plan to upgrade to."""
    if can_open(user, is_free, plan_keys):
        return
    if has_active_plan(user):
        raise HTTPException(402, f"This is part of the {plan_names(user, plan_keys)} plan. Upgrade to open it.")
    raise HTTPException(402, "An active plan is required")


def plan_names(user: User, plan_keys: list | None) -> str:
    """"Coaching" or "Self-Study or Coaching", from the plans table; unknown keys are shown as they are."""
    if not plan_keys:
        return ""
    from sqlalchemy.orm import object_session

    from .models import Plan
    db = object_session(user)
    names = {p.key: p.name for p in db.query(Plan).filter(Plan.key.in_(plan_keys))} if db else {}
    return " or ".join(names.get(k, k) for k in plan_keys)


def client_ip(request: Request) -> str:
    return request.client.host if request.client else ""


def is_locked(user: User, is_free: bool, plan_keys: list | None = None) -> bool:
    """For list views: show paid items to everyone, marked locked when the user cannot open them."""
    return not can_open(user, is_free, plan_keys)
