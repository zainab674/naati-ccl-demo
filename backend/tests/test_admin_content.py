import importlib.util
import uuid

import pytest
from alembic.migration import MigrationContext
from alembic.operations import Operations
from sqlalchemy import event, select

from app.db import engine
from app.models import ContentStatus, Dialogue, Job, MeaningUnit, MockTest
from app.settings import BASE_DIR

from .factories import make_course, make_dialogue


def test_dialogue_list_detail_and_publish_rules(admin_client, db):
    d = make_dialogue(db, status=ContentStatus.DRAFT)
    rows = admin_client.get("/api/admin/dialogues").json()["items"]
    assert rows[0]["key"] == "dlg-1" and rows[0]["segments"] == 3 and rows[0]["meaning_units"] == 6
    detail = admin_client.get(f"/api/admin/dialogues/{d.id}").json()
    assert detail["publish_problems"] == [] and len(detail["segments"]) == 3

    # A segment with failed media blocks publishing
    d.segments[1].media_status = "failed"
    db.commit()
    r = admin_client.patch(f"/api/admin/dialogues/{d.id}", json={"status": "Published"})
    assert r.status_code == 400 and "Segment 2" in r.json()["detail"]
    d.segments[1].media_status = "ready"
    db.commit()
    r = admin_client.patch(f"/api/admin/dialogues/{d.id}", json={"status": "Published", "is_free": True,
                                                                   "title": "Renamed"})
    assert r.status_code == 200 and r.json()["status"] == "Published" and r.json()["is_free"] is True
    # Hide (archive)
    assert admin_client.patch(f"/api/admin/dialogues/{d.id}", json={"status": "Archived"}).json()["status"] == "Archived"


def test_edit_segment_and_meaning_units(admin_client, db):
    d = make_dialogue(db, segments=1, mus_per_segment=3)
    seg = d.segments[0]
    mus = admin_client.get(f"/api/admin/dialogues/{d.id}").json()["segments"][0]["meaning_units"]
    r = admin_client.patch(f"/api/admin/segments/{seg.id}", json={"transcript": "New source text here"})
    assert r.json()["segments"][0]["transcript"] == "New source text here" and r.json()["version"] == 2

    # Drop MU 2, renumber MU 3 -> 2, edit MU 1, add a new MU 3
    body = [
        {"id": mus[0]["id"], "meaning_unit_number": 1, "meaning": "Edited 1", "weight": 1},
        {"id": mus[2]["id"], "meaning_unit_number": 2, "meaning": "Was three", "weight": 2},
        {"meaning_unit_number": 3, "meaning": "Brand new"},
    ]
    r = admin_client.put(f"/api/admin/segments/{seg.id}/meaning-units", json=body)
    assert r.status_code == 200, r.text
    active = sorted((m for m in r.json()["segments"][0]["meaning_units"] if m["active"]),
                    key=lambda m: m["meaning_unit_number"])
    assert [(m["meaning_unit_number"], m["meaning"]) for m in active] == [
        (1, "Edited 1"), (2, "Was three"), (3, "Brand new")]
    assert db.query(MeaningUnit).count() == 4  # the dropped MU is kept, inactive
    dup = [{"meaning_unit_number": 1, "meaning": "a"}, {"meaning_unit_number": 1, "meaning": "b"}]
    assert admin_client.put(f"/api/admin/segments/{seg.id}/meaning-units", json=dup).status_code == 400


def test_save_all_meaning_units_of_a_dialogue(admin_client, db):
    d = make_dialogue(db, segments=2, status=ContentStatus.DRAFT)
    for s in d.segments:
        s.mu_status = "ai_draft"
    db.commit()
    url = f"/api/admin/dialogues/{d.id}"
    detail = admin_client.get(url).json()
    segs = [{"segment_id": s["id"], "meaning_units": s["meaning_units"]} for s in detail["segments"]]
    segs[0]["meaning_units"][0]["meaning"] = "Edited"

    # One bad segment: nothing is saved, and the message names it
    bad = [segs[0], {**segs[1], "meaning_units": []}]
    r = admin_client.put(f"{url}/meaning-units", json={"version": detail["version"], "segments": bad})
    assert r.status_code == 400 and r.json()["detail"].startswith("Segment 2:")
    after = admin_client.get(url).json()
    assert after["mu_to_review"] == 2 and after["segments"][0]["meaning_units"][0]["meaning"] == "Meaning 1.1"

    r = admin_client.put(f"{url}/meaning-units", json={"version": detail["version"], "segments": segs})
    assert r.status_code == 200, r.text
    assert r.json()["mu_to_review"] == 0 and r.json()["version"] == detail["version"] + 1
    assert r.json()["segments"][0]["meaning_units"][0]["meaning"] == "Edited"
    # A second editor still on the old version cannot overwrite it
    r = admin_client.put(f"{url}/meaning-units", json={"version": detail["version"], "segments": segs})
    assert r.status_code == 409

    other = make_dialogue(db, key="other", segments=1)
    r = admin_client.put(f"/api/admin/dialogues/{other.id}/meaning-units", json={"version": 1, "segments": segs})
    assert r.status_code == 400
    d.segments[0].mu_status = "ai_pending"
    db.commit()
    r = admin_client.put(f"{url}/meaning-units", json={"version": detail["version"] + 1, "segments": segs})
    assert r.status_code == 409 and "still splitting" in r.json()["detail"]


def test_bulk_publish(admin_client, db):
    good, no_audio, failed, empty, hidden, unselected = (
        make_dialogue(db, key=k, segments=2, status=ContentStatus.DRAFT)
        for k in ("good", "no-audio", "failed", "empty", "hidden", "unselected"))
    for d in (good, no_audio, failed, empty, hidden, unselected):
        for s in d.segments:
            s.mu_status = "ai_draft"
    no_audio.segments[1].media_status = "failed"
    failed.segments[0].mu_status = "ai_failed"
    for m in empty.segments[0].meaning_units:
        m.active = False
    hidden.status = ContentStatus.ARCHIVED
    db.commit()
    ids = [str(d.id) for d in (good, no_audio, failed, empty, hidden)]
    r = admin_client.post("/api/admin/dialogues/bulk-publish", json={"ids": ids})
    assert r.status_code == 200, r.text
    assert r.json()["published"] == 1 and r.json()["segments_approved"] == 2
    assert {s["key"] for s in r.json()["skipped"]} == {"no-audio", "failed", "empty", "hidden"}
    db.expire_all()
    assert good.status == ContentStatus.PUBLISHED and all(s.mu_status == "reviewed" for s in good.segments)
    # Skipped and unselected dialogues are untouched: their drafts still need approval
    assert hidden.status == ContentStatus.ARCHIVED
    for d in (no_audio, empty, unselected):
        assert d.status == ContentStatus.DRAFT and all(s.mu_status == "ai_draft" for s in d.segments)


@pytest.mark.parametrize("bulk", [True, False])
def test_publishing_dialogues_gives_the_language_a_mock_test(admin_client, db, bulk):
    a, b, c, hindi = (make_dialogue(db, key=k, lote=lote, status=ContentStatus.DRAFT)
                      for k, lote in (("a", "fil"), ("b", "fil"), ("c", "fil"), ("h", "hi")))

    def publish(*dialogues):
        if bulk:
            r = admin_client.post("/api/admin/dialogues/bulk-publish", json={"ids": [str(d.id) for d in dialogues]})
            assert r.status_code == 200 and r.json()["published"] == len(dialogues), r.text
        else:
            for d in dialogues:
                r = admin_client.patch(f"/api/admin/dialogues/{d.id}", json={"status": "Published"})
                assert r.status_code == 200, r.text

    publish(a, hindi)
    assert admin_client.get("/api/admin/mock-tests").json() == []  # one dialogue is not enough for a mock test
    publish(b)
    (m,) = admin_client.get("/api/admin/mock-tests").json()
    assert (m["key"], m["language"], m["status"], m["published_dialogues"]) == ("full-mock-fil", "fil", "Published", 2)
    (seen,) = admin_client.get("/api/mock-tests?language=fil").json()
    assert seen["id"] == m["id"] and seen["ready"]

    # One an admin hid stays hidden, and no second one appears
    db.get(MockTest, uuid.UUID(m["id"])).status = ContentStatus.ARCHIVED
    db.commit()
    publish(c)
    assert [x["status"] for x in admin_client.get("/api/admin/mock-tests").json()] == ["Archived"]


def test_migration_adds_mock_tests_for_dialogues_already_published(db):
    for key, lote in (("a", "fil"), ("b", "fil"), ("h", "hi")):
        make_dialogue(db, key=key, lote=lote)
    path = BASE_DIR / "alembic/versions/20261223_d3f7b1c8a426_mock_test_per_language.py"
    spec = importlib.util.spec_from_file_location("mock_test_per_language", path)
    migration = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(migration)
    for _ in range(2):  # running it again adds nothing
        with engine.begin() as conn, Operations.context(MigrationContext.configure(conn)):
            migration.upgrade()
    (m,) = db.scalars(select(MockTest)).all()
    assert (m.key, m.status, m.language_pair.lote.code) == ("full-mock-fil", ContentStatus.PUBLISHED, "fil")


def test_mock_tests(admin_client, db):
    make_dialogue(db, key="a")
    make_dialogue(db, key="b", status=ContentStatus.DRAFT)
    body = {"key": "mock-1", "title": "Mock 1", "language": "fil", "status": "Published"}
    r = admin_client.post("/api/admin/mock-tests", json=body)
    assert r.status_code == 201, r.text
    assert r.json()["language"] == "fil" and r.json()["published_dialogues"] == 1  # the draft does not count
    assert admin_client.post("/api/admin/mock-tests", json=body).status_code == 409
    assert admin_client.post("/api/admin/mock-tests", json={**body, "key": "mock-2", "language": "xx"}).status_code == 400
    r = admin_client.put(f"/api/admin/mock-tests/{r.json()['id']}", json={**body, "language": "hi", "status": "Draft"})
    assert r.status_code == 200 and r.json()["language"] == "hi" and r.json()["published_dialogues"] == 0


def test_courses_and_lessons(admin_client, db):
    r = admin_client.post("/api/admin/courses", json={"key": "prep", "title": "Exam Preparation"})
    cid = r.json()["id"]
    r = admin_client.post(f"/api/admin/courses/{cid}/lessons",
                          json={"title": "Numbers", "html_content": "<p>Hi<script>x</script></p>", "is_free": True})
    assert r.status_code == 201 and "<script>" not in r.json()["html_content"] and r.json()["lesson_number"] == 1
    lid = r.json()["id"]
    r = admin_client.patch(f"/api/admin/lessons/{lid}", json={"video_url": "javascript:alert(1)"})
    assert r.status_code == 400
    assert admin_client.patch(f"/api/admin/courses/{cid}", json={"status": "Published"}).json()["status"] == "Published"
    make_course(db, key="other")
    assert len(admin_client.get("/api/admin/courses").json()) == 4  # + the two seeded launch drafts
    preview = admin_client.post("/api/admin/sanitize-html", json={"html": '<b onclick="x">b</b>'}).json()
    assert preview["html"] == "<b>b</b>"


def test_reprocess_media_enqueues(admin_client, db):
    d = make_dialogue(db, segments=1)
    assert admin_client.post(f"/api/admin/segments/{d.segments[0].id}/reprocess-media").json() == {"ok": True}
    assert db.query(Job).count() == 1
    db.expire_all()
    assert db.scalar(select(Dialogue)).segments[0].media_status == "pending"


def test_waveform_preview(admin_client, db):
    d = make_dialogue(db, segments=1)
    r = admin_client.get(f"/api/admin/segments/{d.segments[0].id}/waveform")
    assert r.status_code == 200 and r.headers["content-type"] == "image/png"


def test_admin_audio_preview(admin_client, db):
    seg = make_dialogue(db, segments=1).segments[0]
    base = f"/api/admin/segments/{seg.id}/audio"
    r = admin_client.get(f"{base}/index.m3u8")
    assert r.status_code == 200 and "__KEY_URI__" not in r.text and "s000.ts" in r.text
    assert admin_client.get(f"{base}/key").content == b"0123456789abcdef"
    assert admin_client.get(f"{base}/s000.ts").status_code == 200
    assert admin_client.get(f"{base}/enc.key").status_code == 404


def test_suggest_meaning_units_mock(admin_client, db):
    d = make_dialogue(db, segments=1)
    d.segments[0].transcript = "Your appointment is on Tuesday at 10:30 in the morning."
    db.commit()
    before = db.query(MeaningUnit).count()
    r = admin_client.post(f"/api/admin/segments/{d.segments[0].id}/suggest-meaning-units")
    assert r.status_code == 200, r.text
    mus = r.json()["meaning_units"]
    assert r.json()["provider"] == "mock" and len(mus) >= 3 and mus[0]["meaning_unit_number"] == 1
    assert db.query(MeaningUnit).count() == before  # suggestions are not saved


def test_strict_schema_inlines_refs():
    from app.services.ai.llm import strict_schema
    from app.services.ai.meaning_units import Suggestion

    s = strict_schema(Suggestion.model_json_schema())
    item = s["properties"]["meaning_units"]["items"]
    assert "$defs" not in s and item["additionalProperties"] is False and item["required"] == ["meaning", "reference_interpretation"]


def test_delete_dialogue(admin_client, db):
    from app.models import DialogueAttempt, User

    spare_id = make_dialogue(db, key="spare").id
    r = admin_client.delete(f"/api/admin/dialogues/{spare_id}")
    assert r.status_code == 200
    db.expire_all()
    assert db.get(Dialogue, spare_id) is None and db.query(MeaningUnit).count() == 0

    # Attempted by a student: refused, hide it instead
    tried = make_dialogue(db, key="tried")
    user = db.scalars(select(User)).first()
    db.add(DialogueAttempt(user_id=user.id, dialogue_id=tried.id, language_pair_id=tried.language_pair_id))
    db.commit()
    r = admin_client.delete(f"/api/admin/dialogues/{tried.id}")
    assert r.status_code == 409 and "Hide it instead" in r.json()["detail"]


def test_delete_mock_test(admin_client, db):
    from app.models import MockTest, MockTestAttempt, User
    from .factories import make_mock

    a, b = make_dialogue(db, key="a"), make_dialogue(db, key="b")
    unused_id, a_id = make_mock(db, [a, b], key="unused").id, a.id
    r = admin_client.delete(f"/api/admin/mock-tests/{unused_id}")
    assert r.status_code == 204
    db.expire_all()
    assert db.get(MockTest, unused_id) is None and db.get(Dialogue, a_id) is not None  # dialogues are kept

    # Sat by a student: refused, archive it instead
    sat = make_mock(db, [a, b], key="sat")
    user = db.scalars(select(User)).first()
    db.add(MockTestAttempt(user_id=user.id, mock_test_id=sat.id))
    db.commit()
    r = admin_client.delete(f"/api/admin/mock-tests/{sat.id}")
    assert r.status_code == 409 and "Archived" in r.json()["detail"]


@pytest.mark.parametrize("url", ["/api/admin/dialogues", "/api/dialogues?language=all"])
def test_dialogue_lists_do_not_query_per_dialogue(admin_client, db, url):
    """The live library has hundreds of dialogues: the number of queries must not grow with it."""
    def queries() -> int:
        seen = []
        listener = lambda *a: seen.append(a[2])  # noqa: E731
        event.listen(engine, "before_cursor_execute", listener)
        try:
            assert admin_client.get(url).status_code == 200
        finally:
            event.remove(engine, "before_cursor_execute", listener)
        return len(seen)

    make_dialogue(db, key="one")
    few = queries()
    for i in range(6):
        make_dialogue(db, key=f"more-{i}")
    assert queries() == few
