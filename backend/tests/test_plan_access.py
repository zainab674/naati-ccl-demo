"""Plan-specific access: items limited to some plans (e.g. Coaching only), the student's plan from Stripe or staff."""
import pytest
from fastapi import HTTPException
from sqlalchemy import select

from app.deps import can_open, ensure_access
from app.models import Course, Dialogue, Plan, SubscriptionStatus, User, UserRole

from .conftest import login, signup
from .factories import make_course, make_dialogue, make_mock
from .test_billing import event, send, stripe_env  # noqa: F401  (fixture)


def _plan(db, key):
    return db.scalar(select(Plan).where(Plan.key == key))


def _student(db, email="student@example.com", plan=None, status=SubscriptionStatus.ACTIVE):
    db.expire_all()
    u = db.scalar(select(User).where(User.email == email))
    u.subscription_status, u.plan_id = status, _plan(db, plan).id if plan else None
    db.commit()
    return u


def test_the_rule(db):
    coach, ss = _plan(db, "coaching"), _plan(db, "self-study")
    u = User(first_name="T", email="t@example.com", password_hash="x", role=UserRole.STUDENT,
             subscription_status=SubscriptionStatus.ACTIVE, plan_id=ss.id)
    db.add(u)
    db.flush()
    db.refresh(u)
    assert can_open(u, False, []) and can_open(u, False, ["self-study"]) and not can_open(u, False, ["coaching"])
    assert can_open(u, True, ["coaching"])  # free wins
    with pytest.raises(HTTPException) as e:
        ensure_access(u, False, ["coaching"])
    assert e.value.status_code == 402 and "Coaching plan" in e.value.detail
    u.plan_id = coach.id
    db.flush()
    db.refresh(u)
    assert can_open(u, False, ["coaching"])
    u.plan_id = None  # access given as "All plans"
    db.flush()
    db.refresh(u)
    assert can_open(u, False, ["coaching"])
    u.subscription_status = SubscriptionStatus.EXPIRED
    assert not can_open(u, False, [])
    staff = User(first_name="A", email="a@example.com", password_hash="x", role=UserRole.TEACHER)
    assert can_open(staff, False, ["coaching"])


def test_coaching_only_dialogue_and_mock(client, db):
    d = make_dialogue(db)
    d2 = make_dialogue(db, key="dlg-2")
    m = make_mock(db, [d, d2])
    d.plan_keys = ["coaching"]
    m.plan_keys = ["coaching"]
    db.commit()
    signup(client)
    _student(db, plan="self-study")
    row = next(x for x in client.get("/api/dialogues").json() if x["id"] == str(d.id))
    assert row["locked"] and row["plans"] == ["Coaching"]
    other = next(x for x in client.get("/api/dialogues").json() if x["id"] == str(d2.id))
    assert not other["locked"] and other["plans"] == []
    r = client.post("/api/attempts", json={"dialogue_id": str(d.id)})
    assert r.status_code == 402 and "Coaching" in r.json()["detail"]
    mock = client.get("/api/mock-tests").json()[0]
    assert mock["locked"] and client.post("/api/attempts", json={"mock_test_id": str(m.id)}).status_code == 402

    _student(db, plan="coaching")
    assert client.post("/api/attempts", json={"dialogue_id": str(d.id)}).status_code == 200
    assert client.post("/api/attempts", json={"mock_test_id": str(m.id)}).status_code == 200


def test_course_plans_apply_to_lessons_free_lessons_stay_open(client, db):
    c = make_course(db, lessons=3, free_lessons=1)
    c.plan_keys = ["coaching"]
    db.commit()
    signup(client)
    _student(db, plan="self-study")
    course = client.get(f"/api/courses/{c.id}").json()
    lessons = [x for ch in course["chapters"] for x in ch["lessons"]]
    assert [x["locked"] for x in lessons] == [False, True, True]
    assert lessons[1]["plans"] == ["Coaching"] and lessons[0]["plans"] == []
    assert client.get(f"/api/lessons/{lessons[0]['id']}").status_code == 200
    assert client.get(f"/api/lessons/{lessons[1]['id']}").status_code == 402
    row = next(x for x in client.get("/api/courses").json() if x["id"] == str(c.id))
    assert row["plans"] == ["Coaching"]
    _student(db, plan="coaching")
    assert client.get(f"/api/lessons/{lessons[1]['id']}").status_code == 200


def test_admin_sets_plans_and_unknown_plans_are_refused(admin_client, db):
    d = make_dialogue(db)
    r = admin_client.patch(f"/api/admin/dialogues/{d.id}", json={"plan_keys": ["Coaching"]})
    assert r.status_code == 200 and r.json()["plan_keys"] == ["coaching"]
    assert admin_client.patch(f"/api/admin/dialogues/{d.id}", json={"plan_keys": ["gold"]}).status_code == 400
    c = make_course(db)
    r = admin_client.patch(f"/api/admin/courses/{c.id}", json={"plan_keys": ["coaching", "self-study"]})
    assert r.json()["plan_keys"] == ["self-study", "coaching"]  # plan order
    les = r.json()["lessons"][1]
    assert admin_client.patch(f"/api/admin/lessons/{les['id']}", json={"plan_keys": ["coaching"]}).json()["plan_keys"] == ["coaching"]
    assert {p["key"] for p in admin_client.get("/api/admin/plan-options").json()} >= {"coaching", "self-study"}

    # Deleting a plan takes it off every item (a new, unused plan here).
    new = admin_client.post("/api/admin/plans", json={"key": "vip", "name": "VIP"}).json()
    vip = next(p for p in new["plans"] if p["key"] == "vip")
    admin_client.patch(f"/api/admin/dialogues/{d.id}", json={"plan_keys": ["vip", "coaching"]})
    assert admin_client.delete(f"/api/admin/plans/{vip['id']}").status_code == 200
    db.expire_all()
    assert db.get(Dialogue, d.id).plan_keys == ["coaching"]


def test_manual_access_records_the_plan(admin_client, db):
    signup(admin_client, email="kim@example.com")
    login(admin_client, "admin@example.com", "admin-pass-123")
    kim = db.scalar(select(User).where(User.email == "kim@example.com"))
    r = admin_client.post(f"/api/admin/students/{kim.id}/access", json={"access": "Active", "plan": "coaching"})
    assert r.status_code == 200
    detail = admin_client.get(f"/api/admin/students/{kim.id}").json()
    assert detail["plan"] == {"key": "coaching", "name": "Coaching"}
    admin_client.post(f"/api/admin/students/{kim.id}/access", json={"access": "Active", "plan": ""})
    assert admin_client.get(f"/api/admin/students/{kim.id}").json()["plan"] is None  # all plans
    assert admin_client.post(f"/api/admin/students/{kim.id}/access",
                             json={"access": "Active", "plan": "gold"}).status_code == 400
    r = admin_client.post("/api/admin/students", json={"first_name": "Lee", "email": "lee@example.com", "access": "Active",
                                                       "plan": "self-study", "send_invite": False, "password": "lee-pass-123"})
    assert r.status_code == 201
    db.expire_all()
    assert db.scalar(select(User).where(User.email == "lee@example.com")).plan.key == "self-study"


def test_stripe_sets_the_plan_and_follows_a_plan_switch(client, db, stripe_env):  # noqa: F811
    coach = _plan(db, "coaching")
    coach.stripe_price_id = "price_coaching"
    db.commit()
    uid = signup(client)["id"]
    send(client, event("checkout.session.completed", {
        "id": "cs_p", "mode": "subscription", "payment_status": "paid", "client_reference_id": uid, "customer": "cus_p",
        "subscription": "sub_p", "metadata": {"user_id": uid, "plan_key": "self-study"}}))
    db.expire_all()
    assert db.get(User, __import__("uuid").UUID(uid)).plan.key == "self-study"
    # Switched to Coaching in the Stripe portal: the price changes, the original metadata stays.
    send(client, event("customer.subscription.updated", {
        "id": "sub_p", "customer": "cus_p", "status": "active", "metadata": {"user_id": uid, "plan_key": "self-study"},
        "items": {"data": [{"price": {"id": "price_coaching"}}]}}))
    db.expire_all()
    assert db.get(User, __import__("uuid").UUID(uid)).plan.key == "coaching"


def test_course_csv_plans_column(admin_client, db):
    from app.services.imports.samples import COURSES_HEADER

    header = COURSES_HEADER + ",plans"
    blanks = "," * (header.count(",") - 4)
    rows = [header, f"coach-only,Coaching course,,1,Lesson 1{blanks}coaching",
            f"open,Open course,,1,Lesson 1{blanks}"]
    job = admin_client.post("/api/admin/imports/courses", files={"file": ("c.csv", "\n".join(rows).encode(), "text/csv")}).json()
    assert job["status"] == "Validated", job["report"]
    admin_client.post(f"/api/admin/imports/{job['id']}/commit")
    db.expire_all()
    assert db.scalar(select(Course).where(Course.key == "coach-only")).plan_keys == ["coaching"]
    assert db.scalar(select(Course).where(Course.key == "open")).plan_keys == []
    bad = [header, f"bad,Bad,,1,Lesson 1{blanks}gold"]
    job = admin_client.post("/api/admin/imports/courses", files={"file": ("c.csv", "\n".join(bad).encode(), "text/csv")}).json()
    assert job["status"] != "Validated" and "gold" in str(job["report"])
