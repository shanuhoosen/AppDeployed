"""Dashboard sign-in, sign-out, forgot password and reset."""
import re
from datetime import timedelta

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Request, Response
from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from .. import mailer
from ..config import base_url, get_settings
from ..db import get_db
from ..models import App, LoginSession, PasswordReset, User, utcnow
from ..schemas import ForgotIn, LoginIn, ResetIn
from ..security import (CurrentUser, client_ip, current_user, hash_password, limiter, new_token, sha256,
                        sign_user_token, start_session, verify_password)

router = APIRouter(prefix="/api/auth", tags=["auth"])

INVALID_USERNAME = "invalid username"
EMAIL_SHAPE = re.compile(r"^[^@\s]{1,64}@[^@\s]{1,189}$")
HUB_APP_SLUG = "feedback-hub"   # the dashboard's own entry in the registry, so it has a feedback panel too


def find_user(db: Session, email: str) -> User | None:
    email = email.strip().lower()
    if not EMAIL_SHAPE.match(email):
        return None
    return db.scalar(select(User).where(func.lower(User.email) == email))


@router.post("/check-email")
def check_email(body: ForgotIn, request: Request, db: Session = Depends(get_db)):
    """The login page checks the address as soon as it is typed, and shows "invalid username" if it is unknown."""
    if not limiter.allow(f"check:{client_ip(request)}", 30, 300):
        raise HTTPException(429, "Too many attempts. Please wait a few minutes.")
    user = find_user(db, body.email)
    if not user or not user.active:
        raise HTTPException(404, INVALID_USERNAME)
    return {"ok": True}


@router.post("/login")
def login(body: LoginIn, request: Request, response: Response, db: Session = Depends(get_db)):
    s = get_settings()
    if not limiter.allow(f"login:{client_ip(request)}", 10, 300):
        raise HTTPException(429, "Too many attempts. Please wait a few minutes.")
    user = find_user(db, body.email)
    if not user or not user.active:
        raise HTTPException(401, INVALID_USERNAME)
    now = utcnow()
    if user.locked_until and user.locked_until > now:
        raise HTTPException(423, "Too many wrong passwords. Try again later, or use Forgot password.")
    if not verify_password(body.password, user.password_hash):
        user.failed_logins += 1
        if user.failed_logins >= s.lockout_after_failures:
            user.locked_until, user.failed_logins = now + timedelta(minutes=s.lockout_minutes), 0
        db.commit()
        raise HTTPException(401, "Incorrect password.")
    user.failed_logins, user.locked_until = 0, None
    db.execute(delete(LoginSession).where(LoginSession.expires_at < now))
    token = start_session(db, user)
    db.commit()
    response.set_cookie(s.cookie_name, token, max_age=s.session_hours * 3600, httponly=True, secure=s.cookie_secure,
                        samesite="lax", path="/")
    return {"email": user.email, "full_name": user.full_name, "role": user.role}


@router.post("/logout")
def logout(request: Request, response: Response, db: Session = Depends(get_db)):
    s = get_settings()
    token = request.cookies.get(s.cookie_name)
    if token:
        db.execute(delete(LoginSession).where(LoginSession.token_hash == sha256(token)))
        db.commit()
    response.delete_cookie(s.cookie_name, path="/")
    return {"ok": True}


@router.get("/me")
def me(cu: CurrentUser = Depends(current_user)):
    return {"email": cu.email, "full_name": cu.full_name, "role": cu.role}


def send_reset(db: Session, user: User, tasks: BackgroundTasks, first_time: bool = False) -> None:
    token = new_token()
    minutes = get_settings().reset_link_minutes * (48 if first_time else 1)
    db.add(PasswordReset(token_hash=sha256(token), user_id=user.id, expires_at=utcnow() + timedelta(minutes=minutes)))
    link = f"{base_url()}/reset?token={token}"
    if first_time:
        paras = [f"Hi {user.full_name},", "You now have access to the Changecubed feedback dashboard.",
                 "Choose your password with the button below. The link works for 24 hours."]
        tasks.add_task(mailer.send, user.email, "Your Changecubed feedback dashboard account", paras, ("Choose a password", link))
    else:
        paras = [f"Hi {user.full_name},", "Someone asked to reset your password for the Changecubed feedback dashboard.",
                 f"The link works for {minutes} minutes. If it was not you, ignore this email."]
        tasks.add_task(mailer.send, user.email, "Reset your password", paras, ("Reset password", link))


@router.post("/forgot")
def forgot(body: ForgotIn, request: Request, tasks: BackgroundTasks, db: Session = Depends(get_db)):
    if not limiter.allow(f"forgot:{client_ip(request)}", 5, 900):
        raise HTTPException(429, "Too many attempts. Please wait a few minutes.")
    user = find_user(db, body.email)
    if not user or not user.active:
        raise HTTPException(404, INVALID_USERNAME)
    send_reset(db, user, tasks)
    db.commit()
    return {"ok": True}


@router.post("/reset")
def reset(body: ResetIn, request: Request, db: Session = Depends(get_db)):
    if not limiter.allow(f"reset:{client_ip(request)}", 10, 900):
        raise HTTPException(429, "Too many attempts. Please wait a few minutes.")
    pr = db.get(PasswordReset, sha256(body.token))
    if not pr or pr.used_at or pr.expires_at < utcnow():
        raise HTTPException(400, "This link has expired. Please ask for a new one.")
    user = db.get(User, pr.user_id)
    if not user or not user.active:
        raise HTTPException(400, "This link has expired. Please ask for a new one.")
    user.password_hash, user.failed_logins, user.locked_until = hash_password(body.password), 0, None
    pr.used_at = utcnow()
    db.execute(delete(LoginSession).where(LoginSession.user_id == user.id))   # sign out everywhere
    db.commit()
    return {"ok": True}


@router.get("/widget-token")
def widget_token(cu: CurrentUser = Depends(current_user), db: Session = Depends(get_db)):
    """The dashboard's own feedback panel, signed for the person who is signed in."""
    app = db.scalar(select(App).where(App.slug == HUB_APP_SLUG))
    if not app:
        raise HTTPException(404, "The dashboard is not in the app registry yet. Run scripts.init_db.")
    return {"token": sign_user_token(app.signing_secret, app.slug, cu.email, cu.full_name)}
