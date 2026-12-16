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


def test_stored_files_are_deleted_only_after_the_commit(db):
    from app.models import Course
    from app.services import content_images
    from app.services.storage import get_storage
    from .factories import make_course

    png = b"\x89PNG" + b"\0" * 64
    c = make_course(db, lessons=0)
    content_images.store(c, "course-images", png)
    db.commit()
    old = c.image_key
    content_images.remove(c)
    db.rollback()  # the save failed: the course still points at its image, and the file is still there
    assert get_storage().exists(old) and db.get(Course, c.id).image_key == old
    content_images.remove(db.get(Course, c.id))
    assert get_storage().exists(old)  # not yet committed
    db.commit()
    assert not get_storage().exists(old)


def test_segment_link_outlives_a_long_intro(student_client, db):
    from app.models import PlayGrant

    from .factories import make_dialogue
    from .test_dialogue_intro import _give_intro

    d = make_dialogue(db, is_free=True, segments=1)
    _give_intro(db, d)
    d.intro_duration_seconds = 900.0  # a 15-minute introduction
    db.commit()
    aid = student_client.post("/api/attempts", json={"dialogue_id": str(d.id)}).json()["id"]
    s1 = student_client.get(f"/api/attempts/{aid}/state").json()["dialogues"][0]["segments"][0]["segment_attempt_id"]
    student_client.post(f"/api/attempts/{aid}/segments/{s1}/play")
    grants = {g.part: g.expires_at for g in db.scalars(select(PlayGrant))}
    assert (grants["segment"] - grants["intro"]).total_seconds() >= 899


def test_admin_view_lists_transcripts_still_in_the_wrong_script(student_client, db):
    import uuid as _uuid

    from app.models import AIScoringRun, RunStatus
    from app.routers.admin_students import _script_warnings

    from .factories import make_dialogue

    d = make_dialogue(db, is_free=True, segments=2)
    aid = student_client.post("/api/attempts", json={"dialogue_id": str(d.id)}).json()["id"]
    segs = [_uuid.UUID(s["segment_attempt_id"])
            for s in student_client.get(f"/api/attempts/{aid}/state").json()["dialogues"][0]["segments"]]
    for sa_id, mismatch in zip(segs, (True, False), strict=True):
        db.add(AIScoringRun(segment_attempt_id=sa_id, kind="stt", provider="groq", model="m", status=RunStatus.SUCCESS,
                            request_data={}, processed_result={"text": "x", "script_check": {
                                "first_try_script": "devanagari", "retried": True, "script_mismatch": mismatch}}))
    db.commit()
    assert _script_warnings(db, segs) == {str(segs[0]): "devanagari"}


def test_groq_falls_back_to_the_default_model_when_a_language_starts_on_the_fallback(monkeypatch):
    from pathlib import Path

    from app.services import stt
    from app.services.stt import GroqProvider, STTError

    s = stt.get_settings()
    monkeypatch.setattr(s, "stt_model", "whisper-large-v3-turbo")
    monkeypatch.setattr(s, "stt_fallback_model", "whisper-large-v3")
    calls = []

    def call(self, model, audio, language, prompt):
        calls.append(model)
        if model == "whisper-large-v3":
            raise STTError("down")
        return "ok"

    monkeypatch.setattr(GroqProvider, "_call", call)
    assert GroqProvider().transcribe(Path("x.flac"), "pa", model="whisper-large-v3") == "ok"
    assert calls == ["whisper-large-v3", "whisper-large-v3-turbo"]
