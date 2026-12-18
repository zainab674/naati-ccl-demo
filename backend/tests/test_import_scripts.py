"""Script + audio import (Venie's Drive files): dry run, commit, AI meaning-unit split and teacher review."""
import io
import zipfile

import pytest
from openpyxl import Workbook
from sqlalchemy import select

from app import jobs
from app.models import Dialogue, Job
from app.services import media_pipeline

SCRIPT = [
    ("S00", "ENG", "This dialogue is between a patient and Dr. Smith.", ""),
    ("S01", "LOTE", "Hello, Dr. Smith. Salamat po, medyo nag-aalala ako.", "Hello, Dr. Smith. Thank you, I'm a bit worried."),
    ("S02", "ENG", "You're welcome. Let's take a closer look.", "Walang anuman. Tingnan natin nang mas maigi."),
]


def workbook(drive_id="D00001", rows=SCRIPT, lang="FIL", extra_tab=True) -> bytes:
    wb = Workbook()
    ws = wb.active
    ws.title = "Original"
    ws.append(["Segment #", "Language", "Audio Transcript", "audio_url", "waveform_url"])
    tab = wb.create_sheet(f"{lang}-{drive_id}")
    tab.append(["Segment #", "Language", "Audio Transcript", "Model Answer", "audio_url", "waveform_url"])
    for sid, side, text, answer in rows:
        tab.append([f"{lang}-{drive_id}-{sid}", side, text, answer, "", ""])
    if extra_tab:
        wb.create_sheet(f"HIN-{drive_id}").append(["Segment #", "Language", "Audio Transcript", "Model Answer"])
    out = io.BytesIO()
    wb.save(out)
    return out.getvalue()


def master(title="Skin specialist referral", difficulty="Medium") -> bytes:
    return (f"ID,Domain,Title,Description,Date Created,Difficulty,Scripts\n"
            f"D00001,Health,{title},A patient sees a specialist.,2025-01-01,{difficulty},link\n").encode()


@pytest.fixture(scope="module")
def tones(tmp_path_factory):
    """Three different short tones (different bytes, so each segment's audio is its own file)."""
    out = {}
    for n, freq in ((0, 330), (1, 440), (2, 550)):
        path = tmp_path_factory.mktemp("a") / f"t{n}.mp3"
        media_pipeline.run_ffmpeg(["-f", "lavfi", "-i", f"sine=frequency={freq}:duration=1", "-ac", "1", str(path)])
        out[n] = path.read_bytes()
    return out


def audio_zip(tones, drive_id="D00001", lang="FIL", numbers=(0, 1, 2)) -> bytes:
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w") as z:
        for n in numbers:
            z.writestr(f"{drive_id}/{lang}/{lang}-{drive_id}-S{n:02d}.mp3", tones[n])
            z.writestr(f"{drive_id}/{lang}/{lang}-{drive_id}-S{n:02d}.json", "[0.1, 0.2]")
    return out.getvalue()


def upload(client, files, language="FIL"):
    return client.post("/api/admin/imports/scripts", data={"language": language},
                       files=[("files", (name, data, "application/octet-stream")) for name, data in files]).json()


def import_all(client, files):
    job = upload(client, files)
    assert job["status"] == "Validated", job["report"]
    done = client.post(f"/api/admin/imports/{job['id']}/commit").json()
    assert done["committed_at"], done
    return done


def test_dry_run_reports_and_writes_nothing(admin_client, db, tones):
    job = upload(admin_client, [("D00001.xlsx", workbook()), ("FIL.zip", audio_zip(tones)),
                                ("master.csv", master())])
    assert job["status"] == "Validated", job["report"]
    assert job["report"]["summary"] == {"dialogues": 1, "new_dialogues": 1, "updated_dialogues": 0, "segments": 2,
                                        "audio_files": 3}
    assert db.scalar(select(Dialogue).where(Dialogue.key == "d00001-fil")) is None


def test_errors_are_reported(admin_client, tones):
    # Missing audio for S02, no master file for a new dialogue.
    job = upload(admin_client, [("D00001.xlsx", workbook()), ("FIL.zip", audio_zip(tones, numbers=(0, 1)))])
    messages = " ".join(e["message"] for e in job["report"]["errors"])
    assert job["status"] == "Invalid"
    assert "No audio for FIL-D00001-S02" in messages and "Master File" in messages
    # A language that is not set up.
    job = upload(admin_client, [("D00001.xlsx", workbook())], language="KOR")
    assert job["status"] == "Invalid" and "not set up" in job["report"]["errors"][0]["message"]
    # The workbook has no tab for the chosen language.
    job = upload(admin_client, [("D00001.xlsx", workbook(lang="HIN", extra_tab=False)), ("m.csv", master())])
    assert "No FIL tab" in job["report"]["errors"][0]["message"]


def test_commit_processes_audio_splits_meaning_units_and_needs_review(admin_client, db, tones):
    done = import_all(admin_client, [("D00001.xlsx", workbook()), ("FIL.zip", audio_zip(tones)),
                                     ("master.csv", master())])
    assert done["counts"]["dialogues_created"] == 1 and done["counts"]["segments_sent_to_ai"] == 2
    assert done["progress"]["media_total"] == 3  # intro + 2 segments
    jobs.run_until_empty()

    d = db.scalar(select(Dialogue).where(Dialogue.key == "d00001-fil"))
    assert (d.title, d.topic.name, d.difficulty.value, d.status.value) == (
        "Skin specialist referral", "Health", "Intermediate", "Draft")
    assert d.intro_media_status == "ready" and d.intro_source_url.startswith("storage:uploads/audio/")
    s1, s2 = d.segments
    assert s1.direction.value == "LOTE>EN" and s2.direction.value == "EN>LOTE"
    assert s1.model_answer.startswith("Hello, Dr. Smith.")
    for s in (s1, s2):
        assert s.media_status == "ready" and s.mu_status == "ai_draft"
        mus = [m for m in s.meaning_units if m.active]
        assert mus and all(m.reference_interpretation for m in mus)
        # The references come from the model answer, not a new translation.
        assert " ".join(m.reference_interpretation for m in mus) == s.model_answer

    detail = admin_client.get(f"/api/admin/dialogues/{d.id}").json()
    assert any("need a teacher's review" in p for p in detail["publish_problems"])
    assert detail["mu_to_review"] == 2
    assert admin_client.patch(f"/api/admin/dialogues/{d.id}", json={"status": "Published"}).status_code == 400

    # A teacher saves (reviews) each segment's meaning units; then the dialogue can be published.
    for seg in detail["segments"]:
        mus = [m for m in seg["meaning_units"] if m["active"]]
        r = admin_client.put(f"/api/admin/segments/{seg['id']}/meaning-units", json=mus)
        assert r.status_code == 200
    detail = admin_client.get(f"/api/admin/dialogues/{d.id}").json()
    assert detail["publish_problems"] == [] and detail["mu_to_review"] == 0
    assert admin_client.patch(f"/api/admin/dialogues/{d.id}", json={"status": "Published"}).status_code == 200


def test_reimport_keeps_reviewed_units_and_resplits_only_changed_text(admin_client, db, tones):
    files = [("D00001.xlsx", workbook()), ("FIL.zip", audio_zip(tones)), ("master.csv", master())]
    import_all(admin_client, files)
    jobs.run_until_empty()
    d = db.scalar(select(Dialogue).where(Dialogue.key == "d00001-fil"))
    for seg in admin_client.get(f"/api/admin/dialogues/{d.id}").json()["segments"]:
        admin_client.put(f"/api/admin/segments/{seg['id']}/meaning-units",
                         json=[m for m in seg["meaning_units"] if m["active"]])

    # Same files again: nothing to reprocess or re-split.
    again = import_all(admin_client, files)
    assert again["counts"]["segments_sent_to_ai"] == 0
    jobs.run_until_empty()
    db.expire_all()
    assert all(s.mu_status == "reviewed" for s in d.segments)

    # Segment 2's model answer changed: only it goes back to the AI and needs review again.
    changed = [*SCRIPT[:2], ("S02", "ENG", SCRIPT[2][2], "Walang anuman po. Titingnan natin.")]
    again = import_all(admin_client, [("D00001.xlsx", workbook(rows=changed)), ("FIL.zip", audio_zip(tones))])
    assert again["counts"]["segments_sent_to_ai"] == 1 and again["progress"]["media_total"] == 0
    jobs.run_until_empty()
    db.expire_all()
    s1, s2 = d.segments
    assert s1.mu_status == "reviewed" and s2.mu_status == "ai_draft"
    assert s2.model_answer == "Walang anuman po. Titingnan natin."


def test_failed_split_is_reported_and_can_be_retried(admin_client, db, tones, monkeypatch):
    from app.services.ai import llm

    def broken(system, user, schema):
        raise llm.LLMError("model unavailable")

    monkeypatch.setattr(llm.MockProvider, "responder", staticmethod(broken))
    import_all(admin_client, [("D00001.xlsx", workbook()), ("FIL.zip", audio_zip(tones)), ("master.csv", master())])
    jobs.run_until_empty(include_delayed=True)
    d = db.scalar(select(Dialogue).where(Dialogue.key == "d00001-fil"))
    assert all(s.mu_status == "ai_failed" and "model unavailable" in s.mu_error for s in d.segments)
    assert db.scalar(select(Job).where(Job.kind == "split_meaning_units", Job.status == "failed")) is not None

    monkeypatch.setattr(llm.MockProvider, "responder", None)
    seg = d.segments[0]
    r = admin_client.post(f"/api/admin/segments/{seg.id}/split-meaning-units")
    assert r.status_code == 200
    jobs.run_until_empty()
    db.expire_all()
    assert seg.mu_status == "ai_draft"


def test_updates_the_earlier_test_import_and_unpublishes_when_the_script_changed(admin_client, db, tones):
    """Live already has fil-d00001-skin-specialist from a hand-made test import: the script import updates it."""
    from app.models import ContentStatus
    from tests.factories import make_dialogue

    d = make_dialogue(db, key="fil-d00001-skin-specialist", segments=2)
    d.status = ContentStatus.PUBLISHED
    db.commit()
    job = upload(admin_client, [("D00001.xlsx", workbook()), ("FIL.zip", audio_zip(tones))])
    assert job["status"] == "Validated", job["report"]
    assert job["report"]["summary"]["updated_dialogues"] == 1
    assert any("goes back to Draft" in w["message"] for w in job["report"]["warnings"])
    done = admin_client.post(f"/api/admin/imports/{job['id']}/commit").json()
    assert done["counts"]["dialogues_unpublished"] == 1 and done["counts"]["dialogues_created"] == 0
    jobs.run_until_empty()
    db.expire_all()
    assert db.scalar(select(Dialogue).where(Dialogue.key == "d00001-fil")) is None
    assert d.status == ContentStatus.DRAFT and d.segments[0].model_answer.startswith("Hello, Dr. Smith.")


def test_retired_openai_model_in_env_is_replaced(monkeypatch):
    from app.settings import Settings

    monkeypatch.setenv("OPENAI_MODEL", "gpt-5-mini")
    assert Settings().openai_model == "gpt-5.4-mini"
