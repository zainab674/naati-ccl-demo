import logging

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from sqlalchemy import text
from sqlalchemy.exc import DataError, IntegrityError, StatementError

from .db import SessionLocal
from .middleware import SecurityMiddleware
from .routers import (admin, admin_content, admin_courses, admin_enrolment, admin_imports, admin_payments, admin_plans, admin_students,
                      admin_team, announcements, auth, billing, courses, jobs, media, public, resources, settings, student)
from .settings import get_settings

log = logging.getLogger("api")
logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")

_prod = get_settings().is_production
if get_settings().auto_migrate:  # serverless hosts: no separate migrate/seed step
    from .bootstrap import migrate_and_seed
    migrate_and_seed()
# Interactive API docs are for development only.
app = FastAPI(title="CCL Platform API", docs_url=None if _prod else "/api/docs", redoc_url=None,
              openapi_url=None if _prod else "/api/openapi.json")
app.add_middleware(SecurityMiddleware)
app.include_router(auth.router)
app.include_router(billing.router)
app.include_router(public.router)
app.include_router(admin.router)
app.include_router(admin_imports.router)
app.include_router(admin_content.router)
app.include_router(admin_courses.router)
app.include_router(admin_students.router)
app.include_router(admin_enrolment.router)
app.include_router(admin_team.router)
app.include_router(admin_plans.router)
app.include_router(admin_payments.router)
app.include_router(announcements.admin)
app.include_router(student.router)
app.include_router(media.router)
app.include_router(courses.router)
app.include_router(resources.router)
app.include_router(resources.admin)
app.include_router(settings.public)
app.include_router(settings.admin)
app.include_router(jobs.router)


@app.exception_handler(IntegrityError)
def conflicting_value(request: Request, exc: IntegrityError):
    """Safety net behind the routes' own checks (e.g. two admins saving the same key at once)."""
    log.warning("conflict on %s %s: %s", request.method, request.url.path, type(exc.orig).__name__)
    return JSONResponse({"detail": "That could not be saved: a required value is empty, or it is already used by "
                                   "something else."}, status_code=409)


@app.exception_handler(DataError)
@app.exception_handler(StatementError)
def unstorable_value(request: Request, exc: StatementError):
    """A value the database cannot hold (a null character, a number out of range, an unknown option): the caller's
    input, not a crash. Anything else keeps being a server error."""
    if not isinstance(exc, DataError) and not isinstance(exc.orig, LookupError):
        raise exc
    log.warning("unstorable value on %s %s: %s", request.method, request.url.path, type(exc.orig).__name__)
    return JSONResponse({"detail": "One of the values contains characters or numbers that cannot be saved. "
                                   "Please check it and try again."}, status_code=422)


@app.get("/api/health")
def health():
    s = get_settings()
    with SessionLocal() as db:
        db.execute(text("select 1"))
    return {"ok": True, "environment": s.environment, "stt": s.resolved_stt, "evaluator": s.resolved_evaluator}
