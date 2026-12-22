"""Client's bug list and the teacher's scoring answers, 2026-12-22 (item numbers are the list's)."""
from datetime import timedelta
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from app import jobs
from app.db import utcnow
from app.main import app
from app.models import (AttemptStatus, ContentStatus, Course, DialogueAttempt, Language, LanguageType, Lesson,
                        LessonProgress, Plan, Resource, ResourceType, ScoringStatus, SegmentAttempt, Subscription, SubscriptionStatus,
                        Topic)
from app.seed import seed
from app.services import billing, stt, stt_language
from app.services.ai.llm import MockProvider
from app.services.scoring import engine, evaluator
from app.services.scoring import transcribe as transcribe_mod
from app.services.scoring.evaluator import Evaluation, charge_once
from app.services.stt import MockProvider as MockSTT
from app.settings import scoring_config

from .conftest import login, signup
from .factories import make_course, make_dialogue
from .test_billing import event, send, stripe_env, user  # noqa: F401
from .test_scoring_pipeline import answer_audio, record, segment_ids  # noqa: F401
from .test_stt_language import HINDI, FakeSTT


@pytest.fixture(autouse=True)
def reset_mocks():
    yield
    MockSTT.override = None
    MockProvider.responder = None


def _admin():
    c = TestClient(app)
    login(c, "admin@example.com", "admin-pass-123")
    return c


def _mu(n, result="distortion", said="", **kw):
    return {"meaning_unit": n, "result": result, "student_interpretation": said, "explanation": "x",
            "suggested_version": "", "confidence": 0.9, **kw}


def _ev(mus, insertions=(), language=()):
    return Evaluation(meaning_units=mus,
                      insertions=[{"student_text": t, "explanation": "x", "confidence": 0.9} for t in insertions],
                      language_quality=[{"error": "grammar", "student_text": a, "suggested_version": b,
                                         "explanation": "x", "confidence": 0.9} for a, b in language],
                      fluency=[], transcript_quality="good", overall_feedback="", confidence=0.9)


# ------------------------------------------------------------------ 4: one mistake is charged once
def test_wording_of_a_distortion_is_not_charged_again():
    ev = charge_once(_ev([_mu(1, said="a bit worried")], insertions=["a bit worried", "and tomorrow", "and tomorrow"],
                         language=[("a bit worried", "not sure"), ("It\u2019s a mole", "It is a mole"), ("he go", "he goes")]))
    assert [i.student_text for i in ev.insertions] == ["and tomorrow"]
    assert [e.student_text for e in ev.language_quality] == ["he go"]


def test_a_fact_added_inside_a_long_distorted_quote_is_still_charged():
    said = "i am a bit worried about the mole on my arm and my brother is a doctor in sydney"
    ev = charge_once(_ev([_mu(1, said=said)], insertions=["my brother is a doctor", "a bit"]))
    assert [i.student_text for i in ev.insertions] == ["my brother is a doctor"]  # "a bit" is part of the distortion


def test_a_wrong_word_inside_a_distorted_phrase_is_not_charged_as_a_language_error():
    ev = charge_once(_ev([_mu(1, said="mahuhang nunal sa braso"), _mu(2, "correct", said="he go home")],
                         language=[("mahuhang", "mahabang"), ("ang mahuhang nunal sa braso", "x"), ("he go", "he goes")]))
    assert [e.student_text for e in ev.language_quality] == ["he go"]  # its phrase was not marked wrong


def test_a_separate_language_error_around_or_in_a_long_distorted_quote_is_still_charged():
    said = "i am a bit worried about the mole on my arm and my brother is a doctor in sydney"
    ev = charge_once(_ev([_mu(1, said=said), _mu(2, said="tuesday")],
                         language=[("my brother is a doctor", "x"), ("he go there on tuesday", "he goes there")]))
    assert len(ev.language_quality) == 2


def test_one_misheard_word_costs_one_mark_across_meaning_units():
    ev = charge_once(_ev([_mu(1, said="Skills"), _mu(2, said="Skills", same_mistake_as=1),
                          _mu(3, said="Skills", same_mistake_as=1), _mu(4, said="", same_mistake_as=9),
                          _mu(5, result="correct", same_mistake_as=1)]))
    assert [m.same_mistake_as for m in ev.meaning_units] == [None, 1, 1, None, None]
    items = [engine.Item("accuracy", "Correct" if m.result == "correct" else "Distortion", 1, None, m.same_mistake_as is None)
             for m in ev.meaning_units]
    totals, _ = engine.segment_totals(items, scoring_config())
    assert totals.accuracy == 2  # the misheard word once, and the unrelated distortion


def test_mistakes_that_only_point_at_each_other_are_still_charged():
    ev = charge_once(_ev([_mu(1, same_mistake_as=2), _mu(2, same_mistake_as=1)]))
    assert [m.same_mistake_as for m in ev.meaning_units] == [None, None]


def test_teachers_penalties():
    """Answers A to C: 1 per Meaning Unit, 0.5 per language error, 0.5 per fluency error."""
    def cost(criterion, kind):
        t, _ = engine.segment_totals([engine.Item(criterion, kind, 1, None)], scoring_config())
        return t.accuracy + t.language + t.fluency
    assert cost("accuracy", "Distortion") == 1 and cost("language", "Grammar") == 0.5
    assert cost("fluency", "Hesitation") == 0.5 and cost("fluency", "SelfCorrection") == 0.5


# ------------------------------------------------------------------ F: indirect speech is an invalid response
def _answered_attempt(client, db, audio, segments=1):
    d = make_dialogue(db, is_free=True, segments=segments, mus_per_segment=2)
    aid = client.post("/api/attempts", json={"dialogue_id": str(d.id)}).json()["id"]
    for sid in segment_ids(client, aid):
        record(client, aid, sid, audio)
    return aid


def test_indirect_speech_is_tagged_invalid_and_a_teacher_can_clear_it(student_client, db, answer_audio):  # noqa: F811
    aid = _answered_attempt(student_client, db, answer_audio)
    MockSTT.override = "He says he is worried"
    MockProvider.responder = lambda *a, **k: {
        **_ev([_mu(1, "correct"), _mu(2, "correct")]).model_dump(),
        "indirect_speech": {"detected": True, "quote": "He says he is worried", "explanation": "Say: I am worried."}}
    student_client.post(f"/api/attempts/{aid}/submit")
    jobs.run_until_empty()
    seg = student_client.get(f"/api/attempts/{aid}/results").json()["dialogues"][0]["segments"][0]
    assert seg["invalid"] is True and "first person" in seg["invalid_reason"] and "Say: I am worried." in seg["invalid_reason"]
    assert seg["deductions"]["accuracy"] == 2 and seg["deductions"]["total"] == 2  # both units lost, nothing on top

    admin = _admin()
    sid = seg["segment_attempt_id"]
    r = admin.post(f"/api/admin/segment-attempts/{sid}/invalid", json={"invalid": False, "notes": "Direct speech"}).json()
    assert r["invalid"] is False and r["deductions"]["accuracy"] == 0
    r = admin.post(f"/api/admin/segment-attempts/{sid}/invalid", json={"invalid": True}).json()
    assert r["invalid"] is True and r["deductions"]["total"] == 2
    assert student_client.post(f"/api/admin/segment-attempts/{sid}/invalid", json={"invalid": False}).status_code == 403


# ------------------------------------------------------------------ 3: transcript in the wrong script
def test_wrong_script_holds_the_score_for_a_teacher(student_client, db, answer_audio, monkeypatch):  # noqa: F811
    aid = _answered_attempt(student_client, db, answer_audio)
    monkeypatch.setattr(stt_language, "settings_for", lambda lang: {"script": "gurmukhi", "prompt": "x"})
    monkeypatch.setattr(transcribe_mod, "get_stt", lambda mock_text="": FakeSTT([HINDI, HINDI]))
    student_client.post(f"/api/attempts/{aid}/submit")
    jobs.run_until_empty()
    db.expire_all()
    sa = db.scalar(select(SegmentAttempt))
    assert sa.scoring_status == ScoringStatus.FAILED and sa.needs_review and "devanagari" in sa.scoring_error
    res = student_client.get(f"/api/attempts/{aid}/results").json()
    assert HINDI not in str(res) and res["dialogues"][0]["segments"][0]["accuracy"] == []
    queue = _admin().get("/api/admin/review-queue").json()
    assert "devanagari" in str(queue)
    assert res["deductions"]["total"] == 0 and res["dialogues"][0]["deductions"]["accuracy"] == 0  # not in the totals either

    # The teacher corrects it first, then marks it reviewed: only then is the score published.
    admin = _admin()
    sid = res["dialogues"][0]["segments"][0]["segment_attempt_id"]
    r = admin.post(f"/api/admin/segment-attempts/{sid}/items", json={
        "criterion": "language", "type": "Grammar", "student_text": "x", "suggested_version": "y", "explanation": "Wrong tense."})
    assert r.status_code < 300 and r.json()["reviewed"] is False and len(admin.get("/api/admin/review-queue").json()) == 1
    assert student_client.get(f"/api/attempts/{aid}/results").json()["total_score"] is None
    assert admin.post(f"/api/admin/segment-attempts/{sid}/reviewed", json={"notes": "ok"}).json()["reviewed"] is True
    assert admin.get("/api/admin/review-queue").json() == []
    assert student_client.get(f"/api/attempts/{aid}/results").json()["total_score"] is not None


def test_backup_provider_is_asked_when_the_script_stays_wrong(student_client, db, answer_audio, monkeypatch):  # noqa: F811
    aid = _answered_attempt(student_client, db, answer_audio)
    provider = FakeSTT([HINDI, HINDI])
    provider.backup = SimpleNamespace(name="backup", transcribe=lambda *a, **k: stt.Transcript(
        text="\u0a2e\u0a48\u0a28\u0a42\u0a70 \u0a38\u0a3f\u0a30", words=[], language="pa", provider="backup", model="m"))
    monkeypatch.setattr(stt_language, "settings_for", lambda lang: {"script": "gurmukhi", "prompt": "x"})
    monkeypatch.setattr(transcribe_mod, "get_stt", lambda mock_text="": provider)
    student_client.post(f"/api/attempts/{aid}/submit")
    jobs.run_until_empty()
    db.expire_all()
    sa = db.scalar(select(SegmentAttempt))
    assert sa.scoring_status == ScoringStatus.COMPLETED and sa.transcript_user.startswith("\u0a2e")


# ------------------------------------------------------------------ 26: 29 out of 45
def test_results_show_the_real_pass_mark(student_client, db):
    d = make_dialogue(db, is_free=True, segments=1)
    aid = student_client.post("/api/attempts", json={"dialogue_id": str(d.id)}).json()["id"]
    student_client.post(f"/api/attempts/{aid}/submit")
    jobs.run_until_empty()
    assert student_client.get(f"/api/attempts/{aid}/results").json()["thresholds"]["pass"] == 29


# ------------------------------------------------------------------ 2: plans paid once for a number of days
def test_one_off_plan_opens_access_for_its_days(client, db, stripe_env):  # noqa: F811
    plan = db.scalar(select(Plan).where(Plan.key == "self-study"))
    plan.access_days, plan.price_display = 30, "$29 AUD"
    db.commit()
    assert billing.checkout_mode(plan) == "payment"
    shown = next(p for p in client.get("/api/public/plans").json() if p["key"] == "self-study")
    assert shown["price_display"] == "$29 AUD" and shown["access_days"] == 30

    uid = signup(client)["id"]
    paid = {"id": "cs_30", "mode": "payment", "payment_status": "paid", "client_reference_id": uid, "customer": "cus_9",
            "amount_total": 2900, "currency": "aud", "payment_intent": "pi_30",
            "metadata": {"user_id": uid, "plan_key": "self-study"}}
    send(client, event("checkout.session.completed", paid))
    u = user(db)
    end = u.access_expires_at
    assert u.subscription_status == SubscriptionStatus.ACTIVE
    assert timedelta(days=29, hours=23) < end - utcnow() <= timedelta(days=30, minutes=1)
    send(client, event("checkout.session.completed", paid))  # a second event for the same checkout adds nothing
    assert user(db).access_expires_at == end and len(db.scalars(select(Subscription)).all()) == 1
    assert client.get("/api/billing/status").json()["subscription"]["source"] == "one_off"

    send(client, event("invoice.payment_failed", {"id": "in_old", "customer": "cus_9"}))
    assert client.get("/api/me").json()["has_active_plan"] is True  # the days paid for stay open

    # An older monthly subscription that ends or fails must not take the paid days away either.
    old = {"id": "sub_old", "customer": "cus_9", "metadata": {"user_id": uid}}
    for kind, status in (("updated", "past_due"), ("deleted", "canceled")):
        send(client, event(f"customer.subscription.{kind}", {**old, "status": status}))
        assert user(db).subscription_status == SubscriptionStatus.ACTIVE and user(db).access_expires_at == end

    user(db).access_expires_at = utcnow() - timedelta(minutes=1)
    db.commit()
    assert client.get("/api/me").json()["has_active_plan"] is False


# ------------------------------------------------------------------ 5: languages on offer
def test_only_languages_with_published_dialogues_are_offered(client, db):
    def offered(extra=""):
        return [x["code"] for x in client.get(f"/api/public/languages?offered=true{extra}").json()]
    lotes = len(db.scalars(select(Language).where(Language.language_type == LanguageType.LOTE)).all())
    assert len(offered()) == lotes  # nothing prepared at all: sign-up still works
    make_dialogue(db, key="fil-1", lote="fil")
    make_dialogue(db, key="zh-draft", lote="zh", status=ContentStatus.DRAFT)
    assert offered() == ["fil"] and set(offered("&keep=zh")) == {"fil", "zh"}
    assert len(client.get("/api/public/languages").json()) == lotes  # staff screens keep the whole list
    faq = client.get("/api/public/content/faq").text
    assert "{languages}" not in faq


# ------------------------------------------------------------------ 7: the player's clock
def test_clock_counts_time_in_the_player_only(student_client, db):
    d = make_dialogue(db, is_free=True, segments=1)
    aid = student_client.post("/api/attempts", json={"dialogue_id": str(d.id)}).json()["id"]
    clock = lambda: student_client.get(f"/api/attempts/{aid}/state").json()["elapsed_seconds"]  # noqa: E731
    db.scalar(select(DialogueAttempt)).started_at = utcnow() - timedelta(days=11)
    db.commit()
    assert clock() == 0  # eleven days away from the test are not test time
    assert student_client.post(f"/api/attempts/{aid}/clock", json={"elapsed_seconds": 95}).status_code == 200
    assert clock() == 95
    student_client.post(f"/api/attempts/{aid}/step", json={"step": "info2", "elapsed_seconds": 40})
    assert clock() == 95  # never backwards
    other = TestClient(app)
    signup(other, email="other@example.com")
    assert other.post(f"/api/attempts/{aid}/clock", json={"elapsed_seconds": 999}).status_code == 404


# ------------------------------------------------------------------ 11, 24, 21: courses
def test_course_needs_a_published_lesson_to_be_published(admin_client, db):
    cid = admin_client.post("/api/admin/courses", json={"key": "empty", "title": "Empty"}).json()["id"]
    publish = lambda: admin_client.patch(f"/api/admin/courses/{cid}", json={"status": "Published"})  # noqa: E731
    assert publish().status_code == 400 and "no published lessons" in publish().json()["detail"]
    lesson = admin_client.post(f"/api/admin/courses/{cid}/lessons", json={"title": "L1", "status": "Draft"}).json()
    assert publish().status_code == 400
    admin_client.patch(f"/api/admin/lessons/{lesson['id']}", json={"status": "Published"})
    assert publish().json()["status"] == "Published"


def test_delete_course(admin_client, db):
    course = make_course(db)
    student = TestClient(app)
    signup(student)
    free = next(x for x in course.lessons if x.is_free)
    assert student.post(f"/api/lessons/{free.id}/complete").status_code == 200
    assert student.delete(f"/api/admin/courses/{course.id}").status_code == 403
    assert admin_client.get("/api/admin/overview").json()["courses"] == 1
    assert admin_client.delete(f"/api/admin/courses/{course.id}").status_code == 204
    db.expire_all()
    assert not db.scalar(select(Course).where(Course.key == "intro"))
    assert not db.scalars(select(Lesson)).all() and not db.scalars(select(LessonProgress)).all()


def test_deleted_launch_course_is_not_seeded_again(admin_client, db):
    course = db.scalars(select(Course).order_by(Course.sort_order)).first()
    key = course.key
    assert admin_client.delete(f"/api/admin/courses/{course.id}").status_code == 204
    db.expire_all()
    seed(db)
    assert not db.scalar(select(Course).where(Course.key == key))


# ------------------------------------------------------------------ 16, 22, 25: lists
def test_topics_without_content_are_not_listed(client, db):
    signup(client)
    assert not db.scalar(select(Topic).where(Topic.name == "Immigration"))
    make_dialogue(db, topic="Health")
    assert [t["name"] for t in client.get("/api/topics").json()] == ["Health"]
    db.add(Resource(key="r", title="R", resource_type=ResourceType.LINK, topic_id=db.scalar(select(Topic.id).where(Topic.name == "Education")),
                    status=ContentStatus.PUBLISHED, external_url="https://example.com"))
    db.commit()
    assert {t["name"] for t in client.get("/api/topics").json()} == {"Health", "Education"}


def test_last_attempt_is_when_it_was_submitted(student_client, db):
    d = make_dialogue(db, is_free=True)
    now = utcnow()
    uid = student_client.get("/api/me").json()["id"]
    db.add(DialogueAttempt(user_id=uid, dialogue_id=d.id, language_pair_id=d.language_pair_id, status=AttemptStatus.COMPLETED,
                           started_at=now - timedelta(days=4), submitted_at=now))
    db.commit()
    row = _admin().get("/api/admin/students").json()[0]
    assert row["last_attempt_at"][:10] == now.isoformat()[:10]


def test_admin_dialogue_list_is_paged(admin_client, db):
    for i in range(5):
        make_dialogue(db, key=f"d-{i}", segments=1)
    first = admin_client.get("/api/admin/dialogues?page_size=2").json()
    last = admin_client.get("/api/admin/dialogues?page_size=2&page=3").json()
    assert first["total"] == 5 and len(first["items"]) == 2 and len(last["items"]) == 1
    assert admin_client.get("/api/admin/dialogues?q=d-3").json()["total"] == 1


def test_prompt_states_the_new_rules():
    text = (evaluator.BASE_DIR / "app" / "prompts" / f"{evaluator.PROMPT_VERSION}.md").read_text(encoding="utf-8").lower()
    assert "same_mistake_as" in text and "indirect" in text and "contraction" in text and "synonym" in text
