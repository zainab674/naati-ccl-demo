"""Admin > Plans and pricing: plans are managed in the admin panel and drive the pricing pages and checkout."""
from sqlalchemy import select

from app.models import Payment, Plan, User
from app.seed import seed

from .conftest import signup


def _plans(client):
    return {p["key"]: p for p in client.get("/api/admin/plans").json()["plans"]}


def test_admin_edits_plans_and_the_public_list_follows(admin_client, db):
    plans = _plans(admin_client)
    assert {"self-study", "coaching"} <= set(plans)
    ss = plans["self-study"]
    r = admin_client.patch(f"/api/admin/plans/{ss['id']}", json={
        "name": "Self-Study Pro", "tagline": "All dialogues", "features": [" Every dialogue ", "", "Mock tests"],
        "price_display": "$49 AUD / month", "stripe_price_id": "price_123abc", "contact_only": False,
        "cta_label": "Start now", "highlight": True})
    assert r.status_code == 200, r.text
    public = {p["key"]: p for p in admin_client.get("/api/public/plans").json()}
    p = public["self-study"]
    assert (p["name"], p["tagline"], p["features"], p["price_display"], p["cta_label"], p["highlight"], p["contact_only"]) == (
        "Self-Study Pro", "All dialogues", ["Every dialogue", "Mock tests"], "$49 AUD / month", "Start now", True, False)

    # Only one "Most popular" plan; a bad Stripe ID is refused.
    co = plans["coaching"]
    admin_client.patch(f"/api/admin/plans/{co['id']}", json={"highlight": True})
    assert [k for k, v in _plans(admin_client).items() if v["highlight"]] == ["coaching"]
    assert admin_client.patch(f"/api/admin/plans/{co['id']}", json={"stripe_price_id": "prod_123"}).status_code == 400

    # Hidden plans leave the pricing pages and cannot be bought.
    admin_client.patch(f"/api/admin/plans/{ss['id']}", json={"active": False})
    assert "self-study" not in {p["key"] for p in admin_client.get("/api/public/plans").json()}


def test_create_reorder_and_delete(admin_client, db):
    r = admin_client.post("/api/admin/plans", json={"key": "Intensive 4 Weeks", "name": "Intensive"})
    assert r.status_code == 400  # key format
    r = admin_client.post("/api/admin/plans", json={"key": "intensive", "name": "Intensive", "tagline": "Four weeks"})
    assert r.status_code == 200, r.text
    new = _plans(admin_client)["intensive"]
    assert new["active"] is False and new["contact_only"] is True  # starts hidden until the admin finishes it
    assert admin_client.post("/api/admin/plans", json={"key": "intensive", "name": "Again"}).status_code == 409

    order = lambda: [p["key"] for p in admin_client.get("/api/admin/plans").json()["plans"]]  # noqa: E731
    assert order()[-1] == "intensive"
    admin_client.post(f"/api/admin/plans/{new['id']}/move", json={"direction": -1})
    assert order()[-2] == "intensive"

    assert admin_client.delete(f"/api/admin/plans/{new['id']}").status_code == 200
    assert "intensive" not in order()

    # A plan someone paid for is kept (their receipts point at it).
    ss = _plans(admin_client)["self-study"]
    user = db.scalar(select(User).where(User.email == "admin@example.com"))
    db.add(Payment(user_id=user.id, plan_id=db.scalar(select(Plan.id).where(Plan.key == "self-study")), amount=100))
    db.commit()
    assert admin_client.delete(f"/api/admin/plans/{ss['id']}").status_code == 409


def test_seed_keeps_the_admins_stripe_price(admin_client, db, monkeypatch):
    from app import seed as seed_mod
    ss = _plans(admin_client)["self-study"]
    admin_client.patch(f"/api/admin/plans/{ss['id']}", json={"stripe_price_id": "price_fromadmin"})
    s = seed_mod.get_settings()
    monkeypatch.setattr(s, "stripe_price_self_study", "price_fromenv")
    seed(db)
    db.commit()
    db.expire_all()
    assert db.scalar(select(Plan).where(Plan.key == "self-study")).stripe_price_id == "price_fromadmin"


def test_only_admins_manage_plans(client, db):
    signup(client)
    assert client.get("/api/admin/plans").status_code == 403


def test_plan_content_add_and_remove_keeps_other_plans(admin_client, db):
    from .factories import make_dialogue
    d = make_dialogue(db, key="plan-content-dlg")
    plans = _plans(admin_client)
    ss, co = plans["self-study"], plans["coaching"]

    def access(plan):
        items = admin_client.get(f"/api/admin/plans/{plan['id']}/content").json()["content"]["dialogue"]
        return next(i["access"] for i in items if i["id"] == str(d.id))

    assert access(ss) == "all" and access(co) == "all"  # any paid plan opens it
    # Taking it out of Coaching leaves every other plan.
    r = admin_client.post(f"/api/admin/plans/{co['id']}/content", json={"kind": "dialogue", "ids": [str(d.id)], "included": False})
    assert r.status_code == 200, r.text
    db.refresh(d)
    assert "coaching" not in d.plan_keys and "self-study" in d.plan_keys
    assert access(co) == "other" and access(ss) == "this"
    # Adding it back: both plans unlock it (one item, several plans).
    admin_client.post(f"/api/admin/plans/{co['id']}/content", json={"kind": "dialogue", "ids": [str(d.id)], "included": True})
    db.refresh(d)
    assert {"coaching", "self-study"} <= set(d.plan_keys)
    # Removing it from its only plan is refused (it would open for every plan).
    for other in [k for k in d.plan_keys if k != "coaching"]:
        pid = plans[other]["id"] if other in plans else None
        if pid:
            admin_client.post(f"/api/admin/plans/{pid}/content", json={"kind": "dialogue", "ids": [str(d.id)], "included": False})
    db.refresh(d)
    assert d.plan_keys == ["coaching"]
    r = admin_client.post(f"/api/admin/plans/{co['id']}/content", json={"kind": "dialogue", "ids": [str(d.id)], "included": False})
    assert r.status_code == 409
    assert admin_client.post(f"/api/admin/plans/{co['id']}/content", json={"kind": "nope", "ids": [str(d.id)], "included": True}).status_code == 400
