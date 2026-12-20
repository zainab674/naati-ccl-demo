"""A lesson's Links and Downloads (client, 2026-12-15: files and URLs, shown with a download button, not embedded),
deleting lessons, the course banner, and the broader HTML allow-list."""
from app import jobs
from app.models import Lesson, LessonProgress
from app.services import lesson_links
from app.services.html import sanitize

from .conftest import login, signup
from .factories import make_course

PDF = b"%PDF-1.4\n1 0 obj<<>>endobj\ntrailer<<>>\n%%EOF\n"
PNG = b"\x89PNG\r\n\x1a\n" + b"\0" * 32


def _upload(admin, lesson_id, data=PDF, name="handout.pdf", label=""):
    return admin.post(f"/api/admin/lessons/{lesson_id}/links", files={"file": (name, data, "application/pdf")},
                      data={"label": label})


def test_files_and_urls_are_listed_and_files_download_with_the_lessons_access(client, db):
    course = make_course(db, lessons=2, free_lessons=1)
    free, paid = course.lessons
    login(client, "admin@example.com", "admin-pass-123")
    r = _upload(client, free.id, name="Week 1 notes.pdf", label="Week 1 notes")
    assert r.status_code == 201
    links = r.json()["links"]
    assert links[0]["kind"] == "file" and links[0]["file_name"] == "Week-1-notes.pdf" and links[0]["title"] == "Week 1 notes"
    r = client.post(f"/api/admin/lessons/{free.id}/links", data={"url": "https://example.com/glossary", "label": ""})
    assert r.status_code == 201 and r.json()["links"][1] == {**r.json()["links"][1], "kind": "url",
                                                              "url": "https://example.com/glossary"}
    assert client.post(f"/api/admin/lessons/{free.id}/links", data={"url": "javascript:alert(1)"}).status_code == 400
    assert client.post(f"/api/admin/lessons/{free.id}/links", data={}).status_code == 400
    assert _upload(client, free.id, data=b"not a pdf").status_code == 400
    assert _upload(client, paid.id).status_code == 201
    client.post("/api/auth/logout")

    signup(client)  # free plan
    les = client.get(f"/api/lessons/{free.id}").json()
    assert [x["kind"] for x in les["links"]] == ["file", "url"]
    r = client.get(les["links"][0]["url"])
    assert r.status_code == 200 and r.content == PDF
    assert r.headers["content-disposition"].startswith("attachment") and r.headers["cache-control"] == "private, no-store"
    paid_link = db.query(Lesson).get(paid.id).links[0]
    assert client.get(f"/api/lessons/{paid.id}/links/{paid_link.id}/file").status_code == 402  # paid lesson, free plan
    assert client.get(f"/api/lessons/{free.id}/links/{paid_link.id}/file").status_code == 404  # another lesson's file
    client.post("/api/auth/logout")
    assert client.get(les["links"][0]["url"]).status_code == 401


def test_reorder_relabel_and_remove_links(admin_client, db):
    lid = make_course(db, lessons=1).lessons[0].id
    _upload(admin_client, lid)
    links = admin_client.post(f"/api/admin/lessons/{lid}/links", data={"url": "https://example.com/a"}).json()["links"]
    first, second = links
    r = admin_client.patch(f"/api/admin/lessons/{lid}/links/{second['id']}", json={"move": "up", "label": "Glossary"})
    assert [x["title"] for x in r.json()["links"]] == ["Glossary", "handout.pdf"]
    assert admin_client.patch(f"/api/admin/lessons/{lid}/links/{first['id']}", json={"url": "https://x.com"}).status_code == 400
    r = admin_client.delete(f"/api/admin/lessons/{lid}/links/{first['id']}")
    assert [x["kind"] for x in r.json()["links"]] == ["url"]
    assert admin_client.get(f"/api/admin/lessons/{lid}/links/{first['id']}/file").status_code == 404


def test_delete_lesson_removes_it_with_its_files_and_ticks(admin_client, db):
    course = make_course(db, lessons=2)
    gone, kept = course.lessons
    gone_id, kept_id = gone.id, kept.id
    _upload(admin_client, gone_id)
    key = db.query(Lesson).get(gone_id).links[0].file_key
    r = admin_client.delete(f"/api/admin/lessons/{gone_id}")
    assert r.status_code == 200 and [x["id"] for x in r.json()["lessons"]] == [str(kept_id)]
    db.expire_all()
    assert db.query(Lesson).get(gone_id) is None and db.query(LessonProgress).filter_by(lesson_id=gone_id).count() == 0
    from app.services.storage import get_storage
    assert get_storage().get(key) is None
    assert admin_client.delete(f"/api/admin/lessons/{gone_id}").status_code == 404


def test_course_banner_is_separate_from_the_thumbnail(admin_client, db):
    course = make_course(db, lessons=1)
    r = admin_client.post(f"/api/admin/courses/{course.id}/banner", files={"file": ("b.png", PNG, "image/png")})
    assert r.status_code == 200 and r.json()["banner_url"] and r.json()["image_url"] is None
    assert admin_client.get(r.json()["banner_url"]).content == PNG
    assert admin_client.post(f"/api/admin/courses/{course.id}/lessons", json={"title": "New"}).status_code == 201
    assert admin_client.delete(f"/api/admin/courses/{course.id}/banner").json()["banner_url"] is None


def test_html_allow_list_keeps_layout_and_styles_but_not_scripts():
    out = sanitize('<h1 style="color:red;position:fixed" class="intro" onclick="x()">Hi</h1>'
                   '<iframe src="https://www.youtube.com/embed/abc"></iframe><iframe src="https://evil.example/"></iframe>'
                   '<script>alert(1)</script><figure><figcaption>Cap</figcaption></figure><h5>Small</h5>')
    assert '<h1 style="color:red" class="intro">Hi</h1>' in out
    assert "youtube.com/embed/abc" in out and "evil.example" not in out
    assert "script" not in out and "<figcaption>Cap</figcaption>" in out and "<h5>Small</h5>" in out


def test_html_keeps_css_grid_with_nested_functions():
    out = sanitize('<div style="display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 16px; '
                   'grid-template-rows: auto 1fr; position: absolute; z-index: 9">x</div>')
    assert 'style="display:grid;grid-template-columns:repeat(3, minmax(0, 1fr));gap:16px;grid-template-rows:auto 1fr"' in out
    assert sanitize('<p style="background: url(https://cdn.example.com/a.png)">x</p>').count("url(https://") == 1
    for bad in ('background: url(javascript:alert(1))', 'width: expression(alert(1))', 'color: re\\64',
                'background-image: url(http://tracker.example/x.png)', 'color: red /* x */'):
        assert "style=" not in sanitize(f'<p style="{bad}">x</p>'), bad


def test_html_keeps_inline_svg_but_not_its_scripts():
    svg = ('<svg viewBox="0 0 24 24" width="24" xmlns="http://www.w3.org/2000/svg" onload="alert(1)">'
           '<defs><linearGradient id="g1" gradientUnits="userSpaceOnUse"><stop offset="0" stop-color="#e11"/>'
           '</linearGradient></defs><path d="M1 1L2 2" fill="url(#g1)" stroke-width="2" onclick="x()"/>'
           '<use href="#g1"/><use href="https://evil.example/s.svg#a"/><use xlink:href="javascript:alert(1)"/>'
           '<circle cx="5" cy="5" r="4" style="fill: red"/><script>alert(1)</script>'
           '<foreignObject><iframe src="https://evil.example/"></iframe></foreignObject>'
           '<animate attributeName="href" to="javascript:alert(1)"/><a href="javascript:alert(1)">t</a></svg>')
    out = sanitize(svg)
    assert '<svg viewBox="0 0 24 24" width="24" xmlns="http://www.w3.org/2000/svg">' in out
    assert '<linearGradient id="g1" gradientUnits="userSpaceOnUse">' in out and 'fill="url(#g1)"' in out
    assert '<use href="#g1"></use>' in out and 'style="fill:red"' in out
    for gone in ("onload", "onclick", "evil.example", "javascript", "script", "foreignObject", "animate"):
        assert gone not in out, gone


def test_courses_csv_pdf_url_is_fetched_once(admin_client, db, monkeypatch):
    calls = []

    def fake_download(url, dest):
        calls.append(url)
        dest.write_bytes(PDF)
        return "hash"

    monkeypatch.setattr(lesson_links, "download", fake_download)
    csv = (b"course_key,course_title,lesson_no,lesson_title,pdf_url\n"
           b"prep,Prep,1,Lesson 1,https://files.example.com/handouts/lesson1.pdf?sig=abc\n"
           b"prep,Prep,2,Lesson 2,\n")
    for _ in range(2):  # the second import has the same pdf_url: no second download
        job = admin_client.post("/api/admin/imports/courses", files={"file": ("c.csv", csv, "text/csv")}).json()
        assert job["report"]["ok"], job["report"]
        admin_client.post(f"/api/admin/imports/{job['id']}/commit")
        jobs.run_until_empty()
    assert calls == ["https://files.example.com/handouts/lesson1.pdf?sig=abc"]
    db.expire_all()
    lessons = {lesson.lesson_number: lesson for lesson in db.query(Lesson).all() if lesson.course.key == "prep"}
    assert [x.file_name for x in lessons[1].links] == ["lesson1.pdf"] and lessons[2].links == []
    bad = b"course_key,course_title,lesson_no,lesson_title,pdf_url\nprep,Prep,1,Lesson 1,ftp://x/y.pdf\n"
    rep = admin_client.post("/api/admin/imports/courses", files={"file": ("c.csv", bad, "text/csv")}).json()["report"]
    assert [e["column"] for e in rep["errors"]] == ["pdf_url"]
