"""Dialogue introduction audio: imported or set by an admin, packaged like a segment, played as part of Segment 1."""
import uuid

from sqlalchemy import select

from app import jobs
from app.models import Dialogue, ImportJob, PlayGrant
from app.services import media_ingest, media_pipeline
from app.services.imports import samples
from app.services.storage import get_storage

from .factories import FAKE_PLAYLIST, make_dialogue
from .test_media_ingest import fake_downloads, import_file, tone  # noqa: F401  (fixtures)


def _give_intro(db, d):
    prefix = f"media/intro/{d.id}/test"
    storage = get_storage()
    storage.put(f"{prefix}/index.m3u8", FAKE_PLAYLIST.encode())
    storage.put(f"{prefix}/enc.key", b"intro-key-123456")
    storage.put(f"{prefix}/s000.ts", b"\x47" * 188)
    d.intro_source_url, d.intro_audio_file, d.intro_media_status = "https://cdn.example.com/ok/intro.mp3", prefix, "ready"
    db.commit()


def _key(client, url):
    playlist = client.get(url).text
    key_url = next(line.split('URI="')[1].split('"')[0] for line in playlist.splitlines() if "EXT-X-KEY" in line)
    return client.get(key_url).content


def test_intro_belongs_to_segment_one(student_client, db):
    d = make_dialogue(db, is_free=True, segments=2)
    _give_intro(db, d)
    aid = student_client.post("/api/attempts", json={"dialogue_id": str(d.id)}).json()["id"]
    segs = student_client.get(f"/api/attempts/{aid}/state").json()["dialogues"][0]["segments"]
    s1, s2 = segs[0]["segment_attempt_id"], segs[1]["segment_attempt_id"]
    assert segs[0]["intro"] == {"duration_seconds": 0, "has_waveform": False} and segs[1]["intro"] is None

    p1 = student_client.post(f"/api/attempts/{aid}/segments/{s1}/play").json()
    assert p1["intro_url"] and p1["intro_url"] != p1["url"]
    assert _key(student_client, p1["intro_url"]) == b"intro-key-123456"   # the intro grant unlocks the intro
    assert _key(student_client, p1["url"]) == b"0123456789abcdef"         # the segment grant, the segment
    assert {g.part for g in db.scalars(select(PlayGrant))} == {"intro", "segment"}

    # A repeat of Segment 1 plays it again (one recording to the student); other segments never do.
    assert student_client.post(f"/api/attempts/{aid}/segments/{s1}/play").json()["intro_url"]
    assert student_client.post(f"/api/attempts/{aid}/segments/{s2}/play").json()["intro_url"] is None


def test_no_intro_url_without_ready_intro(student_client, db):
    d = make_dialogue(db, is_free=True, segments=1)
    d.intro_source_url, d.intro_media_status = "https://cdn.example.com/ok/intro.mp3", "pending"
    db.commit()
    aid = student_client.post("/api/attempts", json={"dialogue_id": str(d.id)}).json()["id"]
    sid = student_client.get(f"/api/attempts/{aid}/state").json()["dialogues"][0]["segments"][0]["segment_attempt_id"]
    assert student_client.post(f"/api/attempts/{aid}/segments/{sid}/play").json()["intro_url"] is None


def test_import_and_admin_edit_package_the_intro(admin_client, db, fake_downloads):  # noqa: F811
    row = 'i1,Clinic,Health,Easy,fil,,,1,EN>LOTE,S,S,https://cdn.example.com/ok/1.mp3,,"Text",1,Meaning,ref,1,,{intro}'
    data = (samples.DIALOGUES_HEADER + "\n" + row.format(intro="https://cdn.example.com/ok/intro.mp3") + "\n").encode()
    done = import_file(admin_client, data)
    assert done["progress"]["media_total"] == 2  # one segment + the introduction
    assert jobs.run_until_empty() == 2
    assert db.get(ImportJob, uuid.UUID(done["id"])).status.value == "Completed"
    d = db.scalar(select(Dialogue).where(Dialogue.key == "i1"))
    assert d.intro_media_status == "ready" and 1.5 < d.intro_duration_seconds < 2.5  # the 2 s tone, no chime
    assert get_storage().exists(f"{d.intro_audio_file}/enc.key")
    assert get_storage().get(d.intro_waveform_image).startswith(b"\x89PNG")
    wave = d.intro_waveform_image

    # Admin: a broken link fails visibly and blocks publishing; removing it clears the stored audio.
    r = admin_client.patch(f"/api/admin/dialogues/{d.id}", json={"intro_audio_url": "https://cdn.example.com/missing/x.mp3"})
    assert r.json()["intro_media_status"] == "pending"
    jobs.run_until_empty(include_delayed=True)  # every retry fails
    r = admin_client.get(f"/api/admin/dialogues/{d.id}").json()
    assert r["intro_media_status"] == "failed" and "404" in r["intro_media_error"]
    assert any("Introduction" in p for p in r["publish_problems"])
    old = d.intro_audio_file
    r = admin_client.patch(f"/api/admin/dialogues/{d.id}", json={"intro_audio_url": ""}).json()
    assert r["intro_audio_url"] == "" and r["intro_media_status"] == "" and not r["publish_problems"]
    assert not get_storage().exists(f"{old}/enc.key") and not get_storage().exists(wave)
    assert admin_client.patch(f"/api/admin/dialogues/{d.id}", json={"intro_audio_url": "not a url"}).status_code == 400


def test_waveform_drawn_for_an_intro_packaged_earlier(student_client, db, tmp_path):
    """The one-off job of migration b8e2d5f1c947 decrypts the stored package and draws it."""
    d = make_dialogue(db, is_free=True, segments=1)
    wav, prefix = tmp_path / "intro.wav", f"media/intro/{d.id}/real"
    media_pipeline.run_ffmpeg(["-f", "lavfi", "-i", "sine=frequency=440:duration=2", str(wav)])
    media_pipeline.package_hls(wav, tmp_path / "hls")
    for f in (tmp_path / "hls").iterdir():
        get_storage().put(f"{prefix}/{f.name}", f.read_bytes())
    d.intro_audio_file, d.intro_media_status, d.intro_duration_seconds = prefix, "ready", 2.0
    db.commit()
    aid = student_client.post("/api/attempts", json={"dialogue_id": str(d.id)}).json()["id"]
    seg = student_client.get(f"/api/attempts/{aid}/state").json()["dialogues"][0]["segments"][0]
    url = f"/api/attempts/{aid}/segments/{seg['segment_attempt_id']}/waveform?part=intro"
    assert student_client.get(url).status_code == 404

    jobs.enqueue(db, media_ingest.INTRO_WAVEFORM_JOB_KIND, {"dialogue_id": str(d.id)})
    db.commit()
    assert jobs.run_until_empty() == 1
    assert student_client.get(url).content.startswith(b"\x89PNG")
    seg = student_client.get(f"/api/attempts/{aid}/state").json()["dialogues"][0]["segments"][0]
    assert seg["intro"] == {"duration_seconds": 2.0, "has_waveform": True}
