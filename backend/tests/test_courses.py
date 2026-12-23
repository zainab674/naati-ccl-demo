from app.models import ContentStatus

from .conftest import login
from .factories import make_course
from .test_player import activate


def test_course_gating_and_completion(student_client, db):
    c = make_course(db, lessons=3, free_lessons=1)
    make_course(db, key="hidden", status=ContentStatus.DRAFT)
    rows = student_client.get("/api/courses").json()
    assert [r["title"] for r in rows] == ["Intro"] and rows[0]["free_lessons"] == 1 and rows[0]["locked"] is False

    detail = student_client.get(f"/api/courses/{c.id}").json()
    free, paid = detail["lessons"][0], detail["lessons"][1]
    assert free["locked"] is False and paid["locked"] is True

    les = student_client.get(f"/api/lessons/{free['id']}").json()
    assert les["html_content"] == "<p>Lesson 1</p>" and les["next"]["locked"] is True and les["previous"] is None
    assert student_client.get(f"/api/lessons/{paid['id']}").status_code == 402
    assert student_client.post(f"/api/lessons/{paid['id']}/complete").status_code == 402

    assert student_client.post(f"/api/lessons/{free['id']}/complete").json() == {"completed": True}
    student_client.post(f"/api/lessons/{free['id']}/complete")  # idempotent
    assert student_client.get("/api/courses").json()[0]["completed"] == 1
    student_client.delete(f"/api/lessons/{free['id']}/complete")
    assert student_client.get("/api/courses").json()[0]["completed"] == 0

    activate(db)
    assert student_client.get(f"/api/lessons/{paid['id']}").status_code == 200


def test_archived_lessons_hidden(student_client, db):
    c = make_course(db, lessons=2, free_lessons=2)
    c.lessons[1].status = ContentStatus.ARCHIVED
    db.commit()
    detail = student_client.get(f"/api/courses/{c.id}").json()
    assert len(detail["lessons"]) == 1
    assert student_client.get(f"/api/lessons/{c.lessons[1].id}").status_code == 404


def test_course_rating_and_review(student_client, db):
    c = make_course(db, lessons=2, free_lessons=1)
    locked = make_course(db, key="paid", lessons=1, free_lessons=0)
    url = f"/api/courses/{c.id}/review"
    assert student_client.get(url).json() == {"rating": None, "review": ""}
    for bad in ({}, {"rating": 0}, {"rating": 11}, {"rating": 5, "review": "x" * 2001}):
        assert student_client.put(url, json=bad).status_code == 422
    assert student_client.put(url, json={"rating": 7}).json() == {"rating": 7, "review": ""}
    r = student_client.put(url, json={"rating": 9, "review": "  Clear lessons  "})  # replaces the first one
    assert r.json() == student_client.get(url).json() == {"rating": 9, "review": "Clear lessons"}
    assert student_client.put(f"/api/courses/{locked.id}/review", json={"rating": 1}).status_code == 403
    assert student_client.get(f"/api/admin/courses/{c.id}/reviews").status_code == 403

    login(student_client, "admin@example.com", "admin-pass-123")
    seen = student_client.get(f"/api/admin/courses/{c.id}/reviews").json()
    assert (seen["count"], seen["average"]) == (1, 9.0)
    assert (seen["reviews"][0]["email"], seen["reviews"][0]["review"]) == ("student@example.com", "Clear lessons")
    assert student_client.get(f"/api/admin/courses/{locked.id}/reviews").json() == {"count": 0, "average": None, "reviews": []}
    assert student_client.delete(f"/api/admin/courses/{c.id}").status_code == 204  # its reviews go with it
