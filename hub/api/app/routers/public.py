"""What the apps call. The widget (in the browser) proves who the person is with a token signed by the app's own
backend; an app's backend can also call with its secret. Nothing here needs a dashboard login."""
from datetime import timedelta

from fastapi import APIRouter, Depends, Header, HTTPException, Request
from sqlalchemy import func, select, true
from sqlalchemy.orm import Session

from .. import assistant, settings_store
from ..db import get_db
from ..models import App, Item, TokenUsage, utcnow
from ..schemas import AskIn, FeedbackIn, HeartbeatIn, ServerFeedbackIn
from ..security import AppUser, limiter, origin_allowed, verify_app_secret, verify_user_token

router = APIRouter(prefix="/v1/apps/{slug}", tags=["apps (public)"])

NOT_LOGGED = "Your question has been passed to the team, and you'll see their answer under My feedback."


def load_app(slug: str, request: Request, db: Session = Depends(get_db)) -> App:
    app = db.scalar(select(App).where(App.slug == slug, App.active == true()))
    if not app:
        raise HTTPException(404, "Unknown app.")
    if not origin_allowed(app, request.headers.get("origin")):
        raise HTTPException(403, "This site is not allowed to use this app's feedback panel.")
    return app


def app_user(app: App = Depends(load_app), x_user_token: str | None = Header(default=None)) -> AppUser:
    return verify_user_token(app, x_user_token)


def _device(request: Request, screen: str | None) -> str | None:
    agent = "".join(c for c in request.headers.get("user-agent", "") if c.isprintable())[:250]
    return f"{screen or ''} {agent}".strip()[:300] or None


def item_out(i: Item) -> dict:
    return {"id": i.id, "kind": i.kind, "message": i.message, "page": i.page, "status": i.status, "reply": i.reply,
            "created_at": i.created_at, "updated_at": i.updated_at}


@router.get("/config")
def config(app: App = Depends(load_app)):
    """What the widget needs to draw itself. Public: it holds nothing secret."""
    return {"name": app.name, "ask_enabled": app.ask_enabled and assistant.enabled(),
            "suggested_questions": [q.strip() for q in app.suggested_questions.splitlines() if q.strip()][:8],
            "map_url": app.map_url}


@router.post("/feedback", status_code=201)
def send_feedback(body: FeedbackIn, request: Request, app: App = Depends(load_app), user: AppUser = Depends(app_user),
                  db: Session = Depends(get_db)):
    if not limiter.allow(f"fb:{app.id}:{user.email}", settings_store.get(db, "feedback_user_hourly_limit"), 3600):
        raise HTTPException(429, "Thanks, that is plenty for now. Please send more in a little while.")
    item = Item(app_id=app.id, kind=body.kind, message=body.message.strip(), page=body.page,
                device=_device(request, body.screen), user_email=user.email, user_name=user.name, status="new")
    db.add(item)
    db.commit()
    return item_out(item)


@router.get("/feedback/mine")
def my_feedback(app: App = Depends(load_app), user: AppUser = Depends(app_user), db: Session = Depends(get_db)):
    rows = db.scalars(select(Item).where(Item.app_id == app.id, Item.user_email == user.email)
                      .order_by(Item.id.desc()).limit(50)).all()
    return [item_out(i) for i in rows]


@router.post("/ask")
def ask(body: AskIn, request: Request, app: App = Depends(load_app), user: AppUser = Depends(app_user),
        db: Session = Depends(get_db)):
    question = body.messages[-1].text.strip()

    def log_unanswered(note: str | None = None) -> Item:
        item = Item(app_id=app.id, kind="unanswered_ask", message=question + (f"\n\n(Bot: {note})" if note else ""),
                    page=body.page, device=_device(request, None), user_email=user.email, user_name=user.name)
        db.add(item)
        db.commit()
        return item

    if not app.ask_enabled or not assistant.enabled():
        item = log_unanswered()
        return {"answer": "The assistant isn't switched on for this app yet. " + NOT_LOGGED, "logged": True,
                "item_id": item.id}
    if not limiter.allow(f"ask:{app.id}:{user.email}", settings_store.get(db, "assistant_user_hourly_limit"), 3600):
        raise HTTPException(429, "That is a lot of questions. Please wait a little and try again.")
    since = utcnow() - timedelta(days=1)
    used_today = db.scalar(select(func.count()).select_from(TokenUsage)
                           .where(TokenUsage.app_id == app.id, TokenUsage.created_at >= since)) or 0
    if used_today >= settings_store.get(db, "assistant_daily_limit"):
        item = log_unanswered("daily limit reached")
        return {"answer": "The assistant has reached its limit for today. " + NOT_LOGGED, "logged": True,
                "item_id": item.id}

    messages = [{"role": m.role, "content": m.text} for m in body.messages]
    if body.page:
        messages[-1]["content"] += f"\n\n(Screen they are on: {body.page[:100]})"
    try:
        reply = assistant.ask(app.name, app.help_guide, settings_store.get(db, "assistant_model"), messages)
    except assistant.AssistantUnavailable:
        item = log_unanswered("assistant unavailable")
        return {"answer": "The assistant is not available right now. " + NOT_LOGGED, "logged": True, "item_id": item.id}
    db.add(TokenUsage(app_id=app.id, user_email=user.email, model=reply.model[:60], input_tokens=reply.input_tokens,
                      output_tokens=reply.output_tokens))
    db.commit()
    if reply.answered:
        return {"answer": reply.answer, "logged": False, "item_id": None}
    item = log_unanswered(reply.answer)
    return {"answer": reply.answer, "logged": True, "item_id": item.id}


# ---- server to server (the app's backend, with its secret) --------------------------------------------------------

@router.post("/heartbeat")
def heartbeat(body: HeartbeatIn, app: App = Depends(load_app), x_app_secret: str | None = Header(default=None),
              db: Session = Depends(get_db)):
    """Call on every deploy and then every few minutes, so the dashboard shows what is live and which version."""
    verify_app_secret(app, x_app_secret)
    app.last_seen_at = utcnow()
    if body.version:
        app.version = body.version
    if body.url:
        app.url = body.url
    db.commit()
    return {"ok": True}


@router.post("/items", status_code=201)
def server_item(body: ServerFeedbackIn, app: App = Depends(load_app), x_app_secret: str | None = Header(default=None),
                db: Session = Depends(get_db)):
    verify_app_secret(app, x_app_secret)
    email = body.user_email.strip().lower()
    if "@" not in email:
        raise HTTPException(422, "user_email must be an email address.")
    item = Item(app_id=app.id, kind=body.kind, message=body.message.strip(), page=body.page, device=body.screen,
                user_email=email, user_name=body.user_name, status="new")
    db.add(item)
    db.commit()
    return item_out(item)
