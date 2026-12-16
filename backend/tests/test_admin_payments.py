"""Admin > Payments: list, totals by month and plan, filters, CSV export, admin only."""
from datetime import UTC, datetime

from sqlalchemy import select

from app.models import Payment, Plan, User

from .conftest import login, signup


def _pay(db, user, plan, amount, when, currency="aud", invoice=None):
    db.add(Payment(user_id=user.id, plan_id=plan.id if plan else None, amount=amount, currency=currency,
                   stripe_invoice_id=invoice, created_at=when, receipt_url="https://invoice.stripe.com/i/x"))


def _setup(client, db):
    signup(client, email="ana@example.com", first_name="Ana")
    signup(client, email="ben@example.com", first_name="Ben")
    ana = db.scalar(select(User).where(User.email == "ana@example.com"))
    ben = db.scalar(select(User).where(User.email == "ben@example.com"))
    ss = db.scalar(select(Plan).where(Plan.key == "self-study"))
    co = db.scalar(select(Plan).where(Plan.key == "coaching"))
    _pay(db, ana, ss, 9900, datetime(2026, 11, 5, 3, tzinfo=UTC), invoice="in_a1")
    _pay(db, ana, ss, 9900, datetime(2026, 12, 5, 3, tzinfo=UTC), invoice="in_a2")
    # 31 Dec 14:30 UTC is 1 Jan 01:30 in Sydney: it counts in January.
    _pay(db, ben, co, 49900, datetime(2026, 12, 31, 14, 30, tzinfo=UTC), invoice="in_b1")
    _pay(db, ben, None, 5000, datetime(2026, 12, 10, tzinfo=UTC), currency="usd")
    db.commit()
    client.post("/api/auth/logout")
    login(client, "admin@example.com", "admin-pass-123")
    return ss, co


def test_totals_by_month_plan_and_currency(client, db):
    ss, co = _setup(client, db)
    r = client.get("/api/admin/payments").json()
    assert r["count"] == 4 and len(r["items"]) == 4
    assert {(t["currency"], t["total"], t["count"]) for t in r["totals"]} == {("aud", 69700, 3), ("usd", 5000, 1)}
    months = {(m["month"], m["currency"]): m["total"] for m in r["by_month"]}
    assert months[("2027-01", "aud")] == 49900 and months[("2026-12", "aud")] == 9900 and months[("2026-11", "aud")] == 9900
    assert months[("2026-12", "usd")] == 5000
    plans = {(p["plan"], p["currency"]): p["total"] for p in r["by_plan"]}
    assert plans == {("Coaching", "aud"): 49900, ("Self-Study", "aud"): 19800, ("No plan recorded", "usd"): 5000}
    assert r["items"][0]["student"]["email"] == "ben@example.com"  # newest first


def test_filters_and_csv(client, db):
    ss, co = _setup(client, db)
    dec = client.get("/api/admin/payments", params={"month": "2026-12"}).json()
    assert dec["count"] == 2 and {t["currency"] for t in dec["totals"]} == {"aud", "usd"}
    assert len(dec["by_month"]) >= 3  # the month table is not narrowed by the month filter
    assert client.get("/api/admin/payments", params={"plan": str(co.id)}).json()["count"] == 1
    assert client.get("/api/admin/payments", params={"plan": "none"}).json()["count"] == 1
    assert client.get("/api/admin/payments", params={"q": "ANA@"}).json()["count"] == 2
    assert client.get("/api/admin/payments", params={"month": "2026-13"}).status_code == 400
    assert client.get("/api/admin/payments", params={"plan": "nope"}).status_code == 400

    r = client.get("/api/admin/payments/export.csv", params={"month": "2027-01"})
    assert r.status_code == 200 and "payments-2027-01.csv" in r.headers["content-disposition"]
    lines = r.text.strip().splitlines()
    assert len(lines) == 2 and "499.00,AUD" in lines[1] and "2027-01-01 01:30" in lines[1]


def test_admins_only(client, db):
    signup(client)
    assert client.get("/api/admin/payments").status_code == 403
    assert client.get("/api/admin/payments/export.csv").status_code == 403
