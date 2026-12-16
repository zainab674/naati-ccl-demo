"""Admin > Payments: every payment Stripe confirmed, with totals by month and by plan, and a CSV export.

Amounts are stored in minor units (cents) per currency, so totals are kept per currency and never added across
currencies. Months follow the business time zone (APP_TIMEZONE), so a payment late on the 31st in Sydney counts in
that month."""
import csv
import io
import re
import uuid
from datetime import datetime
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import Response
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from ..db import get_db, utcnow
from ..deps import require_admin
from ..models import Payment, Plan, User
from ..settings import get_settings

router = APIRouter(prefix="/api/admin/payments", tags=["admin"], dependencies=[Depends(require_admin)])
MONTH_RE = re.compile(r"^\d{4}-(0[1-9]|1[0-2])$")
LIST_LIMIT = 500
MONTHS_SHOWN = 12


def _tz() -> ZoneInfo:
    return ZoneInfo(get_settings().app_timezone)


def _month(dt: datetime) -> str:
    return dt.astimezone(_tz()).strftime("%Y-%m")


def _rows(db: Session, plan: str, q: str):
    """(payment, student, plan or None) newest first, filtered by plan ("none" = no plan recorded) and student."""
    query = (select(Payment, User, Plan).join(User, User.id == Payment.user_id)
             .outerjoin(Plan, Plan.id == Payment.plan_id).order_by(Payment.created_at.desc()))
    if plan == "none":
        query = query.where(Payment.plan_id.is_(None))
    elif plan:
        try:
            query = query.where(Payment.plan_id == uuid.UUID(plan))
        except ValueError as e:
            raise HTTPException(400, "Unknown plan") from e
    if q.strip():
        like = f"%{q.strip().lower()}%"
        query = query.where(or_(func.lower(User.email).like(like), func.lower(User.first_name).like(like),
                                func.lower(User.last_name).like(like)))
    return db.execute(query).all()


def _check_month(month: str) -> None:
    if month and not MONTH_RE.match(month):
        raise HTTPException(400, "The month must look like 2026-12")


def _add(totals: dict, key, currency: str, amount: int) -> None:
    t = totals.setdefault((key, currency), {"total": 0, "count": 0})
    t["total"] += amount
    t["count"] += 1


def _item(p: Payment, u: User, plan: Plan | None) -> dict:
    return {"id": str(p.id), "created_at": p.created_at.isoformat(), "month": _month(p.created_at),
            "amount": p.amount, "currency": p.currency, "status": p.status, "receipt_url": p.receipt_url,
            "plan": {"id": str(plan.id), "name": plan.name} if plan else None,
            "student": {"id": str(u.id), "name": u.full_name, "email": u.email},
            "stripe_invoice_id": p.stripe_invoice_id or "", "stripe_payment_intent_id": p.stripe_payment_intent_id or ""}


@router.get("")
def payments(month: str = "", plan: str = "", q: str = "", db: Session = Depends(get_db)):
    """month (YYYY-MM) narrows the list and the totals; the by-month table always shows the last 12 months."""
    _check_month(month)
    rows = _rows(db, plan, q)
    this_month = _month(utcnow())
    recent = sorted({this_month} | {_month(p.created_at) for p, _, _ in rows}, reverse=True)[:MONTHS_SHOWN]
    by_month: dict = {}
    by_plan: dict = {}
    totals: dict = {}
    current: dict = {}
    items = []
    for p, u, pl in rows:
        m = _month(p.created_at)
        if m in recent:
            _add(by_month, m, p.currency, p.amount)
        if m == this_month:
            _add(current, None, p.currency, p.amount)
        if month and m != month:
            continue
        _add(totals, None, p.currency, p.amount)
        _add(by_plan, (str(pl.id), pl.name) if pl else (None, "No plan recorded"), p.currency, p.amount)
        if len(items) < LIST_LIMIT:
            items.append(_item(p, u, pl))
    shown = sum(t["count"] for t in totals.values())
    return {
        "month": month, "this_month": this_month, "timezone": get_settings().app_timezone,
        "totals": [{"currency": c, **t} for (_, c), t in sorted(totals.items(), key=lambda kv: kv[0][1])],
        "this_month_totals": [{"currency": c, **t} for (_, c), t in sorted(current.items(), key=lambda kv: kv[0][1])],
        "by_month": [{"month": m, "currency": c, **t} for (m, c), t in sorted(by_month.items(), reverse=True)],
        "by_plan": sorted(({"plan_id": k[0], "plan": k[1], "currency": c, **t} for (k, c), t in by_plan.items()),
                          key=lambda r: (-r["total"], r["plan"])),
        "items": items, "count": shown, "truncated": shown > len(items),
        "plans": [{"id": str(pl.id), "name": pl.name} for pl in db.scalars(select(Plan).order_by(Plan.sort_order, Plan.name))],
    }


@router.get("/export.csv")
def export_csv(month: str = "", plan: str = "", q: str = "", db: Session = Depends(get_db)):
    """Every matching payment (no row limit), for the accountant."""
    _check_month(month)
    out = io.StringIO()
    w = csv.writer(out)
    w.writerow(["date", "month", "student", "email", "plan", "amount", "currency", "status", "stripe_invoice",
                "stripe_payment_intent", "receipt_url"])
    tz = _tz()
    for p, u, pl in _rows(db, plan, q):
        if month and _month(p.created_at) != month:
            continue
        w.writerow([p.created_at.astimezone(tz).strftime("%Y-%m-%d %H:%M"), _month(p.created_at), u.full_name, u.email,
                    pl.name if pl else "", f"{p.amount / 100:.2f}", p.currency.upper(), p.status,
                    p.stripe_invoice_id or "", p.stripe_payment_intent_id or "", p.receipt_url])
    name = f"payments-{month or 'all'}.csv"
    return Response(out.getvalue(), media_type="text/csv", headers={"Content-Disposition": f'attachment; filename="{name}"'})
