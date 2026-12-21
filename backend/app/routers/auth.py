"""Sign up, login, logout, password reset, profile."""
from datetime import date, timedelta
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, EmailStr, Field, StringConstraints
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from ..db import get_db, utcnow
from ..deps import CurrentUser, client_ip, current_user, effective_status, has_active_plan
from ..models import PasswordResetToken, User, UserRole
from ..security import COOKIE_NAME, hash_password, hash_token, issue_session_token, new_reset_token, verify_password
from ..services import activity, languages, ratelimit, teachers
from ..services.email import send_template
from ..settings import get_settings

router = APIRouter(prefix="/api", tags=["auth"])

RESET_TOKEN_MINUTES = 60
MIN_PASSWORD = 8


def user_dict(u: User) -> dict:
    return {
        "id": str(u.id), "email": u.email, "first_name": u.first_name, "last_name": u.last_name,
        "name": u.full_name, "role": u.role.value, "subscription_status": effective_status(u).value,
        "has_active_plan": has_active_plan(u),
        "access_expires_at": u.access_expires_at.isoformat() if u.access_expires_at else None,
        "language": u.preferred_language.code if u.preferred_language else None,
        "target_exam_date": u.target_exam_date.isoformat() if u.target_exam_date else None,
        "teacher": u.teacher.full_name if u.teacher else None,
    }


def _set_session(response: Response, user: User) -> None:
    s = get_settings()
    response.set_cookie(COOKIE_NAME, issue_session_token(user.id, user.role.value, user.session_version),
                        httponly=True, samesite="lax", secure=s.cookie_secure, max_age=s.session_hours * 3600,
                        path="/")


def _norm_email(email: str) -> str:
    return email.strip().lower()


# Spaces are trimmed before the length check, so a name of only spaces is refused.
FirstName = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]


def _check_exam_date(value: date | None, current: date | None = None) -> None:
    """A new test date must be today or later (one day of slack for time zones). A saved date may pass by itself."""
    if value and value != current and value < utcnow().date() - timedelta(days=1):
        raise HTTPException(400, "Your exam date is in the past. Choose a future date or leave it empty.")


class SignupIn(BaseModel):
    first_name: FirstName
    last_name: str = Field(default="", max_length=100)
    email: EmailStr
    password: str = Field(min_length=MIN_PASSWORD, max_length=200)
    target_exam_date: date | None = None
    language: str | None = None  # LOTE code; required (checked below for a clear message)
    accept_terms: bool
    teacher_code: str | None = Field(default=None, max_length=20)  # from a teacher's join link


@router.post("/auth/signup", status_code=201)
def signup(body: SignupIn, request: Request, response: Response, db: Session = Depends(get_db)):
    ratelimit.enforce(f"signup:{client_ip(request)}", 10)
    if not body.accept_terms:
        raise HTTPException(400, "Please accept the Terms and Privacy Policy")
    _check_exam_date(body.target_exam_date)
    email = _norm_email(body.email)
    if db.scalar(select(User).where(User.email == email)):
        raise HTTPException(409, "An account with this email already exists. Sign in or reset your password.")
    teacher = teachers.by_join_code(db, body.teacher_code)
    if body.teacher_code and not teacher:
        raise HTTPException(400, "This class link is no longer valid. Ask your teacher for a new one.")
    if not (body.language or "").strip():
        raise HTTPException(400, "Please choose your CCL language")
    lote = languages.lote_by_code(db, body.language)
    if not lote:
        raise HTTPException(400, f"Unknown language '{body.language}'")
    user = User(first_name=body.first_name.strip(), last_name=body.last_name.strip(), email=email,
                password_hash=hash_password(body.password), role=UserRole.STUDENT,
                preferred_language_id=lote.id,
                target_exam_date=body.target_exam_date, last_login_at=utcnow(),
                teacher_id=teacher.id if teacher else None)
    db.add(user)
    db.flush()
    activity.record(db, user, "signup", f"Created an account through {teacher.full_name}'s class link" if teacher
                    else "Created an account")
    db.commit()
    _set_session(response, user)
    send_template(db, "welcome", user.email,
                  {"first_name": user.first_name, "dashboard_url": f"{get_settings().app_url}/dashboard"},
                  user_id=user.id)
    return user_dict(user)


class LoginIn(BaseModel):
    email: str
    password: str


@router.post("/auth/login")
def login(body: LoginIn, request: Request, response: Response, db: Session = Depends(get_db)):
    email = _norm_email(body.email)
    ratelimit.enforce(f"login:{client_ip(request)}", 20)
    ratelimit.enforce(f"login-email:{email}", 10)
    user = db.scalar(select(User).where(User.email == email))
    if not user or not user.is_active or not verify_password(body.password, user.password_hash):
        raise HTTPException(401, "Email or password is incorrect")
    user.last_login_at = utcnow()
    activity.record(db, user, "login", "Signed in")
    db.commit()
    _set_session(response, user)
    return user_dict(user)


@router.post("/auth/logout")
def logout(response: Response):
    response.delete_cookie(COOKIE_NAME, path="/")
    return {"ok": True}


class ForgotIn(BaseModel):
    email: str


@router.post("/auth/forgot-password")
def forgot_password(body: ForgotIn, request: Request, db: Session = Depends(get_db)):
    """Always returns ok, so the endpoint cannot be used to discover which emails have accounts."""
    ratelimit.enforce(f"forgot:{client_ip(request)}", 5)
    user = db.scalar(select(User).where(User.email == _norm_email(body.email)))
    if user and user.is_active:
        token, token_hash = new_reset_token()
        db.add(PasswordResetToken(user_id=user.id, token_hash=token_hash,
                                  expires_at=utcnow() + timedelta(minutes=RESET_TOKEN_MINUTES)))
        db.commit()
        send_template(db, "password_reset", user.email, {
            "first_name": user.first_name, "expires_minutes": RESET_TOKEN_MINUTES,
            "reset_url": f"{get_settings().app_url}/reset-password?token={token}"}, user_id=user.id)
    return {"ok": True}


class ResetIn(BaseModel):
    token: str
    password: str = Field(min_length=MIN_PASSWORD, max_length=200)


@router.post("/auth/reset-password")
def reset_password(body: ResetIn, request: Request, response: Response, db: Session = Depends(get_db)):
    ratelimit.enforce(f"reset:{client_ip(request)}", 10)
    row = db.scalar(select(PasswordResetToken).where(PasswordResetToken.token_hash == hash_token(body.token)))
    if not row or row.used_at or row.expires_at < utcnow():
        raise HTTPException(400, "This reset link is invalid or has expired. Request a new one.")
    user = db.get(User, row.user_id)
    user.password_hash = hash_password(body.password)
    user.session_version += 1  # signs out every existing session
    db.execute(update(PasswordResetToken).where(PasswordResetToken.user_id == user.id,
                                                PasswordResetToken.used_at.is_(None)).values(used_at=utcnow()))
    activity.record(db, user, "password_set", "Set a new password")
    db.commit()
    _set_session(response, user)
    return user_dict(user)


@router.get("/me")
def me(cu: CurrentUser = Depends(current_user)):
    return user_dict(cu.user)


class MeIn(BaseModel):
    first_name: FirstName | None = None
    last_name: str | None = Field(default=None, max_length=100)
    target_exam_date: date | None = None
    language: str | None = None  # LOTE code; null clears it (staff only: a student must keep a language)


@router.patch("/me")
def update_me(body: MeIn, cu: CurrentUser = Depends(current_user), db: Session = Depends(get_db)):
    user = db.get(User, cu.id)
    _check_exam_date(body.target_exam_date, user.target_exam_date)
    if "language" in body.model_fields_set:
        lote = languages.lote_by_code(db, body.language) if body.language else None
        if body.language and not lote:
            raise HTTPException(400, f"Unknown language '{body.language}'")
        if not lote and user.role == UserRole.STUDENT:
            raise HTTPException(400, "Please choose your CCL language")
        user.preferred_language_id = lote.id if lote else None
    for field in body.model_fields_set - {"language"}:
        value = getattr(body, field)
        if value is None and field != "target_exam_date":
            continue  # names cannot be cleared to null
        setattr(user, field, value.strip() if isinstance(value, str) else value)
    db.commit()
    db.refresh(user)
    return user_dict(user)


class PasswordIn(BaseModel):
    current_password: str
    new_password: str = Field(min_length=MIN_PASSWORD, max_length=200)


@router.post("/me/password")
def change_password(body: PasswordIn, response: Response, cu: CurrentUser = Depends(current_user),
                    db: Session = Depends(get_db)):
    user = db.get(User, cu.id)
    if not verify_password(body.current_password, user.password_hash):
        raise HTTPException(400, "Current password is incorrect")
    user.password_hash = hash_password(body.new_password)
    user.session_version += 1
    db.commit()
    _set_session(response, user)
    return {"ok": True}


# ------------------------------------------------------------------ teacher join links

@router.get("/public/join/{code}")
def join_info(code: str, request: Request, db: Session = Depends(get_db)):
    """Who a join link belongs to, for the join page. Only the teacher's name is shown."""
    ratelimit.enforce(f"join:{client_ip(request)}", 30)
    teacher = teachers.by_join_code(db, code)
    if not teacher:
        raise HTTPException(404, "This class link is no longer valid")
    return {"teacher": teacher.full_name}


class JoinIn(BaseModel):
    code: str = Field(max_length=20)


@router.post("/me/join")
def join_class(body: JoinIn, cu: CurrentUser = Depends(current_user), db: Session = Depends(get_db)):
    """A signed-in student joins a teacher's class. Moving from one teacher to another is done by an admin."""
    teacher = teachers.by_join_code(db, body.code)
    if not teacher:
        raise HTTPException(404, "This class link is no longer valid")
    u = cu.user
    if u.role != UserRole.STUDENT:
        raise HTTPException(400, "Only student accounts can join a class")
    if u.teacher_id and u.teacher_id != teacher.id:
        raise HTTPException(409, f"You are already in {u.teacher.full_name}'s class. Ask Benchmark to move you.")
    if u.teacher_id != teacher.id:
        u.teacher_id = teacher.id
        activity.record(db, u, "joined_class", f"Joined {teacher.full_name}'s class")
        db.commit()
        db.refresh(u)
    return user_dict(u)
