"""Sign the token the widget sends to the hub, on your app's own backend (never in the browser).

FastAPI example:

    from feedback_token import sign_feedback_token

    @router.get("/api/feedback-token")
    def feedback_token(cu = Depends(current_user)):
        return {"token": sign_feedback_token(settings.feedback_secret, "my-app", cu.email, cu.full_name)}

FEEDBACK_SECRET is the signing secret shown once when the app is registered on the dashboard. Keep it in .env.
"""
import base64
import hashlib
import hmac
import json
import time


def _b64(b: bytes) -> str:
    return base64.urlsafe_b64encode(b).rstrip(b"=").decode()


def sign_feedback_token(secret: str, app: str, email: str, name: str | None = None, lifetime: int = 3600,
                        now: float | None = None) -> str:
    if not (secret and app and email):
        raise ValueError("secret, app and email are required")
    exp = int((now if now is not None else time.time()) + lifetime)
    payload = _b64(json.dumps({"app": app, "email": email, "name": name, "exp": exp}, separators=(",", ":")).encode())
    sig = _b64(hmac.new(secret.encode(), f"v1.{payload}".encode(), hashlib.sha256).digest())
    return f"v1.{payload}.{sig}"


def heartbeat(hub: str, app: str, secret: str, version: str | None = None, url: str | None = None) -> bool:
    """Tell the hub this app is live (call on start-up and every few minutes). Needs httpx."""
    import httpx
    try:
        r = httpx.post(f"{hub.rstrip('/')}/v1/apps/{app}/heartbeat", json={"version": version, "url": url},
                       headers={"X-App-Secret": secret}, timeout=10)
        return r.status_code == 200
    except httpx.HTTPError:
        return False
