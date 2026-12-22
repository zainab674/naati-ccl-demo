"""Mock tests draw two random dialogues the student has not attempted (client, Round 3)."""
from sqlalchemy import select

from app.models import ContentStatus, DialogueAttempt, MockTestAttempt

from .factories import make_dialogue, make_mock
from .test_plan_access import _student
from .test_player import activate


def _sit(client, mock) -> list[str]:
    """Start a mock test, submit it unanswered, return its dialogue titles."""
    r = client.post("/api/attempts", json={"mock_test_id": str(mock.id)})
    assert r.status_code == 200, r.text
    titles = [d["title"] for d in client.get(f"/api/attempts/{r.json()['id']}/state").json()["dialogues"]]
    assert client.post(f"/api/attempts/{r.json()['id']}/submit").status_code == 200
    return titles


def test_draws_only_unattempted_until_they_run_out(student_client, db):
    activate(db)
    ds = [make_dialogue(db, key=f"d{n}", segments=1) for n in range(5)]
    m = make_mock(db, ds)
    student_client.post("/api/attempts", json={"dialogue_id": str(ds[0].id)})  # practised: no longer unattempted
    assert student_client.get("/api/mock-tests").json()[0]["unattempted"] == 4
    first, second = _sit(student_client, m), _sit(student_client, m)
    assert sorted(first + second) == ["D1", "D2", "D3", "D4"]
    row = student_client.get("/api/mock-tests").json()[0]
    assert row["unattempted"] == 0 and row["ready"] and "dialogues" not in row
    # All attempted: the ones attempted longest ago come back.
    third = _sit(student_client, m)
    assert len(set(third)) == 2 and "D0" in third and not set(third) & set(second)


def test_start_resumes_instead_of_drawing_again(student_client, db):
    activate(db)
    m = make_mock(db, [make_dialogue(db, key=f"d{n}", segments=1) for n in range(4)])
    ids = {student_client.post("/api/attempts", json={"mock_test_id": str(m.id)}).json()["id"] for _ in range(3)}
    assert len(ids) == 1 and db.query(MockTestAttempt).count() == 1 and db.query(DialogueAttempt).count() == 2


def test_never_draws_what_the_student_cannot_open_or_play(student_client, db):
    _student(db, plan="self-study")
    ds = [make_dialogue(db, key=f"d{n}", segments=1) for n in range(3)]
    m = make_mock(db, ds)
    make_dialogue(db, key="draft", status=ContentStatus.DRAFT)
    make_dialogue(db, key="hindi", lote="hi")
    broken = make_dialogue(db, key="broken", segments=2)
    broken.segments[1].media_status = "failed"
    ds[2].plan_keys = ["coaching"]
    db.commit()
    assert student_client.get("/api/mock-tests").json()[0]["unattempted"] == 2
    assert set(_sit(student_client, m)) == {"D0", "D1"}


def test_too_few_dialogues(student_client, db):
    activate(db)
    m = make_mock(db, [make_dialogue(db, key="only", segments=1)])
    assert student_client.get("/api/mock-tests").json()[0]["ready"] is False
    r = student_client.post("/api/attempts", json={"mock_test_id": str(m.id)})
    assert r.status_code == 409 and "not enough dialogues" in r.json()["detail"]
    assert db.scalar(select(MockTestAttempt)) is None
