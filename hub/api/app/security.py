"""Passwords, dashboard sessions, rate limits and the signed user tokens that apps hand to the widget."""
import base64
import hashlib
import hmac
import json
import secrets
import threading
import time
from dataclasses import dataclass
from datetime import timedelta

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerifyMismatchError
from fastapi import Depends, HTTPException, Request
from sqlalchemy.orm import Session

from .config import get_settings
from .db import get_db
from .models import App, LoginSession, User, utcnow

_ph = PasswordHasher()


def hash_password(pw: str) -> str:
    return _ph.hash(pw)


def verify_password(pw: str, hashed: str | None) -> bool:
    if not hashed:
        return False
    try:
        return _ph.verify(hashed, pw)
    except (VerifyMismatchError, InvalidHashError):
        return False


def sha256(s: str) -> str:
    return hashlib.sha256(s.encode()).hexdigest()


def new_token() -> str:
    return secrets.token_urlsafe(32)


class Limiter:
    """Sliding-window counts in memory. The API runs as one worker, so this is shared by every request."""

    def __init__(self) -> None:
        self._hits: dict[str, list[float]] = {}
        self._lock = threading.Lock()

    def allow(self, key: str, limit: int, seconds: int) -> bool:
        now = time.monotonic()
        with self._lock:
            hits = [t for t in self._hits.get(key, []) if now - t < seconds]
            if len(hits) >= limit:
                self._hits[key] = hits
                return False
            hits.append(now)
            self._hits[key] = hits
            return True

    def reset(self) -> None:
        with self._lock:
            self._hits.clear()


limiter = Limiter()


def client_ip(request: Request) -> str:
    if get_settings().trust_proxy_ip_header:
        ip = request.headers.get("cf-connecting-ip") or request.headers.get("x-real-ip")
        if ip:
            return ip
    return request.client.host if request.client else "unknown"


# ---- dashboard sessions -------------------------------------------------------------------------------------------

@dataclass
class CurrentUser:
    id: int
    email: str
    full_name: str
    role: str


def start_session(db: Session, user: User) -> str:
    token = new_token()
    db.add(LoginSession(token_hash=sha256(token), user_id=user.id,
                        expires_at=utcnow() + timedelta(hours=get_settings().session_hours)))
    return token


def current_user(request: Request, db: Session = Depends(get_db)) -> CurrentUser:
    token = request.cookies.get(get_settings().cookie_name)
    if not token:
        raise HTTPException(401, "Please sign in.")
    sess = db.get(LoginSession, sha256(token))
    if not sess or sess.expires_at < utcnow():
        raise HTTPException(401, "Your session has ended. Please sign in again.")
    user = db.get(User, sess.user_id)
    if not user or not user.active:
        raise HTTPException(401, "Please sign in.")
    return CurrentUser(user.id, user.email, user.full_name, user.role)


def admin_user(cu: CurrentUser = Depends(current_user)) -> CurrentUser:
    if cu.role != "admin":
        raise HTTPException(403, "Only an admin can do that.")
    return cu


# ---- signed user tokens -------------------------------------------------------------------------------------------
# Each app's own backend signs a short-lived token naming the signed-in person, with the app's signing secret:
#     v1.<base64url(json payload)>.<base64url(HMAC-SHA256(secret, "v1." + payload part))>
# payload: {"app": slug, "email": ..., "name": ..., "exp": unix seconds}. The widget sends it with every call, so the
# hub always knows who raised an item and nobody can send feedback in someone else's name.

MAX_TOKEN_LIFETIME = 24 * 3600


def _b64(b: bytes) -> str:
    return base64.urlsafe_b64encode(b).rstrip(b"=").decode()


def _unb64(s: str) -> bytes:
    return base64.urlsafe_b64decode(s + "=" * (-len(s) % 4))


def sign_user_token(secret: str, app: str, email: str, name: str | None = None, lifetime: int = 3600) -> str:
    payload = _b64(json.dumps({"app": app, "email": email, "name": name, "exp": int(time.time()) + lifetime},
                              separators=(",", ":")).encode())
    sig = _b64(hmac.new(secret.encode(), f"v1.{payload}".encode(), hashlib.sha256).digest())
    return f"v1.{payload}.{sig}"


@dataclass
class AppUser:
    email: str
    name: str | None


def verify_user_token(app: App, token: str | None) -> AppUser:
    bad = HTTPException(401, "Please sign in to the app again.")
    if not token or token.count(".") != 2:
        raise bad
    version, payload, sig = token.split(".")
    if version != "v1":
        raise bad
    expected = _b64(hmac.new(app.signing_secret.encode(), f"v1.{payload}".encode(), hashlib.sha256).digest())
    if not hmac.compare_digest(expected, sig):
        raise bad
    try:
        data = json.loads(_unb64(payload))
    except (ValueError, json.JSONDecodeError):
        raise bad
    now = time.time()
    email = str(data.get("email") or "").strip().lower()
    if data.get("app") != app.slug or not email or "@" not in email:
        raise bad
    if not isinstance(data.get("exp"), int) or data["exp"] < now or data["exp"] > now + MAX_TOKEN_LIFETIME:
        raise bad
    name = data.get("name")
    return AppUser(email=email[:254], name=str(name)[:120] if name else None)


def verify_app_secret(app: App, provided: str | None) -> None:
    if not provided or not hmac.compare_digest(provided, app.signing_secret):
        raise HTTPException(401, "Unknown app or wrong secret.")


def origin_allowed(app: App, origin: str | None) -> bool:
    """Browsers always send Origin on cross-site calls; server-to-server calls (no Origin) rely on the token alone."""
    if not origin:
        return True
    return origin.rstrip("/") in {o.strip().rstrip("/") for o in app.allowed_origins.splitlines() if o.strip()}
