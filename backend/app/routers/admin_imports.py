"""CSV bulk import: upload -> dry-run validation report -> commit. Every upload is an ImportJob."""
import logging
import uuid

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from fastapi.responses import Response
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..db import get_db, utcnow
from ..deps import CurrentUser, require_admin
from ..models import ImportJob, ImportStatus, ImportType
from ..services import media_ingest
from ..services.imports import samples
from ..services.imports.common import MAX_CSV_BYTES, CsvError
from ..services.storage import get_storage

log = logging.getLogger("imports")
router = APIRouter(prefix="/api/admin/imports", tags=["admin"], dependencies=[Depends(require_admin)])


def _module(kind: ImportType):
    from ..services.imports import courses, dialogues
    return dialogues if kind == ImportType.DIALOGUES else courses


def job_dict(j: ImportJob) -> dict:
    return {"id": str(j.id), "type": j.type.value, "file_name": j.file_name, "status": j.status.value,
            "report": j.dry_run_report, "counts": j.counts, "progress": j.progress, "error": j.error,
            "created_at": j.created_at.isoformat(),
            "committed_at": j.committed_at.isoformat() if j.committed_at else None}


@router.get("")
def list_jobs(db: Session = Depends(get_db)):
    return [job_dict(j) for j in db.scalars(select(ImportJob).order_by(ImportJob.created_at.desc()).limit(50))]


@router.get("/templates/{name}")
def template(name: str):
    files = {"dialogues-template.csv": samples.DIALOGUES_TEMPLATE, "dialogues-sample.csv": samples.DIALOGUES_SAMPLE,
             "courses-template.csv": samples.COURSES_TEMPLATE, "courses-sample.csv": samples.COURSES_SAMPLE}
    if name not in files:
        raise HTTPException(404, "Not found")
    return Response(files[name], media_type="text/csv",
                    headers={"Content-Disposition": f'attachment; filename="{name}"'})


@router.get("/script-languages")
def script_languages(db: Session = Depends(get_db)):
    """Drive languages (FIL, HIN, ...) that map to a language set up on the platform."""
    from ..services.imports import scripts
    from ..services.languages import lotes_by_code

    lotes = lotes_by_code(db)
    return [{"code": drive.upper(), "language": code, "name": lotes[code].name}
            for drive, code in (scripts.cfg().get("language_codes") or {}).items() if code in lotes]


@router.post("/scripts")
async def upload_scripts(files: list[UploadFile] = File(...), language: str = Form(...),
                         cu: CurrentUser = Depends(require_admin), db: Session = Depends(get_db)):
    """Dry run for script workbooks + audio (+ the master file). The files are kept for the commit."""
    from ..services.imports import scripts

    limit, total, uploaded = scripts.max_upload_bytes(), 0, []
    for f in files:
        data = await f.read(limit - total + 1)
        total += len(data)
        if total > limit:
            raise HTTPException(413, f"The files are larger than {limit // (1024 * 1024)} MB together. "
                                     "Upload fewer dialogues at a time.")
        uploaded.append(((f.filename or "file").rsplit("/", 1)[-1][:200], data))
    job = ImportJob(id=uuid.uuid4(), type=ImportType.SCRIPTS, status=ImportStatus.INVALID, created_by=cu.id,
                    file_name=(", ".join(n for n, _ in uploaded))[:255] or "upload")
    report, parsed, _ = scripts.parse(db, uploaded, language)
    job.dry_run_report = {**report.as_dict(), "language": language.upper(),
                          "dialogues": [{"key": d.key, "title": d.title, "segments": len(d.segments),
                                         "intro": bool(d.intro_audio)} for d in parsed]}
    if report.ok:
        job.status = ImportStatus.VALIDATED
        job.file_key = f"imports/{job.id}/"
        storage = get_storage()
        for i, (name, data) in enumerate(uploaded):
            storage.put(f"{job.file_key}{i:03d}-{name}", data, "application/octet-stream")
    db.add(job)
    db.commit()
    return job_dict(job)


@router.post("/{kind}")
async def upload(kind: ImportType, file: UploadFile = File(...), check_urls: bool = Form(True),
                 cu: CurrentUser = Depends(require_admin), db: Session = Depends(get_db)):
    """Dry run: validate and report. Nothing is written to content tables."""
    if kind == ImportType.SCRIPTS:
        raise HTTPException(400, "Upload scripts and audio on the Script and audio tab")
    data = await file.read(MAX_CSV_BYTES + 1)
    job = ImportJob(id=uuid.uuid4(), type=kind, file_name=(file.filename or "upload.csv")[:255],
                    status=ImportStatus.INVALID, created_by=cu.id)
    try:
        if kind == ImportType.DIALOGUES:
            report, _ = _module(kind).parse(db, data, check_remote=check_urls)
        else:
            report, _ = _module(kind).parse(db, data)
    except CsvError as e:
        job.dry_run_report = {"ok": False, "error_count": 1, "warning_count": 0, "summary": {}, "warnings": [],
                              "errors": [{"row": None, "column": "", "message": str(e)}]}
    else:
        job.dry_run_report = report.as_dict()
        job.status = ImportStatus.VALIDATED if report.ok else ImportStatus.INVALID
        job.file_key = f"imports/{job.id}.csv"
        get_storage().put(job.file_key, data, "text/csv")
    job.dry_run_report["check_urls"] = check_urls
    db.add(job)
    db.commit()
    return job_dict(job)


@router.get("/{job_id}")
def get_job(job_id: uuid.UUID, db: Session = Depends(get_db)):
    job = db.get(ImportJob, job_id)
    if not job:
        raise HTTPException(404, "Import not found")
    return job_dict(job)


@router.post("/{job_id}/commit")
def commit(job_id: uuid.UUID, cu: CurrentUser = Depends(require_admin), db: Session = Depends(get_db)):
    job = db.scalar(select(ImportJob).where(ImportJob.id == job_id).with_for_update())
    if not job:
        raise HTTPException(404, "Import not found")
    if job.status != ImportStatus.VALIDATED:
        raise HTTPException(409, f"Only a validated import can be committed (status: {job.status.value})")
    job.status = ImportStatus.COMMITTING
    db.commit()
    if job.type == ImportType.SCRIPTS:
        return _commit_scripts(db, job, cu)
    data = get_storage().get(job.file_key) or b""
    module = _module(job.type)
    try:
        # Re-validate: content may have changed since the dry run. URLs were checked at dry-run time.
        report, parsed = (module.parse(db, data, check_remote=False) if job.type == ImportType.DIALOGUES
                          else module.parse(db, data))
        if not report.ok:
            job.status, job.error = ImportStatus.FAILED, "Validation failed on commit; upload the file again."
            job.dry_run_report = {**report.as_dict(), "check_urls": False}
            db.commit()
            return job_dict(job)
        counts = module.commit(db, parsed, created_by=cu.id)
    except Exception as e:
        log.exception("import %s failed on commit", job_id)
        db.rollback()
        job = db.get(ImportJob, job_id)
        job.status = ImportStatus.FAILED
        job.error = f"The import could not be saved, so nothing was changed ({type(e).__name__})."
        db.commit()
        raise HTTPException(500, job.error) from e
    media_ids = counts.pop("media_segment_ids", [])
    intro_ids = counts.pop("intro_dialogue_ids", [])
    job = db.get(ImportJob, job_id)
    job.counts, job.committed_at = counts, utcnow()
    media_ingest.enqueue_for_import(db, job, media_ids, intro_ids)  # background: download, encrypt, store
    db.commit()
    return job_dict(job)


def _commit_scripts(db: Session, job: ImportJob, cu: CurrentUser) -> dict:
    from ..services.imports import scripts

    job_id, storage = job.id, get_storage()
    try:
        files = [(k.rsplit("/", 1)[-1].split("-", 1)[1], storage.get(k) or b"")
                 for k in sorted(storage.list(job.file_key))]
        language = job.dry_run_report.get("language", "")
        report, parsed, audio = scripts.parse(db, files, language)  # re-validate: content may have changed
        if not report.ok:
            job.status, job.error = ImportStatus.FAILED, "Validation failed on commit; upload the files again."
            job.dry_run_report = {**job.dry_run_report, **report.as_dict()}
            db.commit()
            return job_dict(job)
        counts = scripts.commit(db, language, parsed, audio, created_by=cu.id)
    except Exception as e:
        log.exception("script import %s failed on commit", job_id)
        db.rollback()
        job = db.get(ImportJob, job_id)
        job.status = ImportStatus.FAILED
        job.error = f"The import could not be saved, so nothing was changed ({type(e).__name__})."
        db.commit()
        raise HTTPException(500, job.error) from e
    media_ids = counts.pop("media_segment_ids", [])
    intro_ids = counts.pop("intro_dialogue_ids", [])
    job = db.get(ImportJob, job_id)
    job.counts, job.committed_at = counts, utcnow()
    media_ingest.enqueue_for_import(db, job, media_ids, intro_ids)
    db.commit()
    # The uploaded files are no longer needed: the audio was copied to uploads/audio/.
    storage.delete_prefix(job.file_key)
    return job_dict(job)
