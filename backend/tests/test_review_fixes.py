"""Fixes from the 2026-12-16 review: plans the seed leaves alone, renewals after a price change, old dialogue CSVs,
pasted HTML that could cover the page."""
from sqlalchemy import select

from app import jobs
from app.models import Dialogue, Payment, Plan
from app.seed import seed
from app.services.html import sanitize
from app.services.imports import samples

from .conftest import signup
from .test_billing import event, send, stripe_env  # noqa: F401  (fixture)
from .test_media_ingest import fake_downloads, import_file, tone  # noqa: F401  (fixtures)


def test_seed_leaves_plans_alone_once_an_admin_changed_them(admin_client, db, monkeypatch):
    from app import seed as seed_mod
    monkeypatch.setattr(seed_mod.get_settings(), "stripe_price_self_study", "price_fromenv")
    plans = {p["key"]: p for p in admin_client.get("/api/admin/plans").json()["plans"]}
    # Admin stops online sales of Self-Study and deletes the unused Coaching plan.
    admin_client.patch(f"/api/admin/plans/{plans['self-study']['id']}", json={"stripe_price_id": ""})
    assert admin_client.delete(f"/api/admin/plans/{plans['coaching']['id']}").status_code == 200
    seed(db)
    db.commit()
    db.expire_all()
    assert db.scalar(select(Plan).where(Plan.key == "self-study")).stripe_price_id == ""
    assert db.scalar(select(Plan).where(Plan.key == "coaching")) is None


def test_new_default_plans_get_their_card_text(db):
    db.query(Plan).delete()
    db.commit()
    seed(db)
    db.commit()
    ss = db.scalar(select(Plan).where(Plan.key == "self-study"))
    assert ss.highlight and ss.tagline and ss.features and ss.cta_label


def test_renewal_keeps_its_plan_after_a_price_change(client, db, stripe_env):  # noqa: F811
    uid = signup(client)["id"]
    send(client, event("checkout.session.completed", {
        "id": "cs_9", "mode": "subscription", "payment_status": "paid", "client_reference_id": uid, "customer": "cus_9",
        "subscription": "sub_9", "metadata": {"user_id": uid, "plan_key": "self-study"}}))
    send(client, event("customer.subscription.updated", {
        "id": "sub_9", "customer": "cus_9", "status": "active", "metadata": {"user_id": uid, "plan_key": "self-study"},
        "items": {"data": [{"price": {"id": "price_selfstudy"}}]}}))
    plan = db.scalar(select(Plan).where(Plan.key == "self-study"))
    plan.stripe_price_id = "price_new2027"  # admin moved new customers to a new price
    db.commit()
    send(client, event("invoice.paid", {"id": "in_9", "customer": "cus_9", "amount_paid": 9900, "currency": "aud",
                                        "subscription": "sub_9",
                                        "lines": {"data": [{"price": {"id": "price_selfstudy"}}]}}))
    assert db.scalar(select(Payment).where(Payment.stripe_invoice_id == "in_9")).plan_id == plan.id


def test_old_csv_without_the_intro_column_keeps_the_intro(admin_client, db, fake_downloads):  # noqa: F811
    row = 'i2,Clinic,Health,Easy,fil,,,1,EN>LOTE,S,S,https://cdn.example.com/ok/1.mp3,,"Text",1,Meaning,ref,1,,{intro}'
    import_file(admin_client, (samples.DIALOGUES_HEADER + "\n" + row.format(intro="https://cdn.example.com/ok/intro.mp3")
                               + "\n").encode())
    jobs.run_until_empty()
    old_header = samples.DIALOGUES_HEADER.rsplit(",", 1)[0]
    assert old_header.endswith("is_free") or "intro_audio_url" not in old_header
    import_file(admin_client, (old_header + "\n" + row.rsplit(",", 1)[0].format() + "\n").encode())
    jobs.run_until_empty()
    db.expire_all()
    d = db.scalar(select(Dialogue).where(Dialogue.key == "i2"))
    assert d.intro_source_url == "https://cdn.example.com/ok/intro.mp3" and d.intro_media_status == "ready"


def test_pasted_html_cannot_cover_the_page():
    out = sanitize('<div class="fixed inset-0 z-50 lg:absolute bg-white text-lg">x</div>'
                   '<iframe src="https://www.youtube.com/embed/a" allow="camera; microphone"></iframe>'
                   '<iframe src="https://evil.example">text</iframe>')
    assert 'class="bg-white text-lg"' in out
    assert "camera" not in out and "evil" not in out and "text</iframe>" not in out
