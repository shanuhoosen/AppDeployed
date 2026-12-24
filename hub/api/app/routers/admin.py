"""The dashboard: every app, every item, closing items (which emails the person), users and settings."""
import secrets
from datetime import timedelta
from typing import Literal

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query
from sqlalchemy import func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from .. import mailer, settings_store
from ..db import get_db
from ..models import App, Item, TokenUsage, User, utcnow
from ..schemas import AppIn, AppUpdate, ItemUpdate, Kind, SettingsIn, UserIn, UserUpdate
from ..security import CurrentUser, admin_user, current_user
from .auth import EMAIL_SHAPE, find_user, send_reset
from .checklist import summary

router = APIRouter(prefix="/api", tags=["dashboard"])
OPEN = ("new", "in_progress", "planned")


def new_secret() -> str:
    return secrets.token_urlsafe(40)


def app_out(a: App, secret: bool = False) -> dict:
    out = {"id": a.id, "slug": a.slug, "name": a.name, "url": a.url, "repo": a.repo, "owner": a.owner,
           "version": a.version, "allowed_origins": a.allowed_origins, "help_guide": a.help_guide,
           "suggested_questions": a.suggested_questions, "map_url": a.map_url, "install_dir": a.install_dir, "ask_enabled": a.ask_enabled,
           "active": a.active, "in_production": a.in_production,
           "production_at": a.production_at, "last_seen_at": a.last_seen_at, "created_at": a.created_at}
    if secret:
        out["signing_secret"] = a.signing_secret
    return out


def item_out(i: Item, app: App | None = None) -> dict:
    return {"id": i.id, "app_id": i.app_id, "app_slug": app.slug if app else None, "app_name": app.name if app else None,
            "kind": i.kind, "message": i.message, "page": i.page, "device": i.device, "user_email": i.user_email,
            "user_name": i.user_name, "status": i.status, "reply": i.reply, "closed_at": i.closed_at,
            "notified_at": i.notified_at, "created_at": i.created_at, "updated_at": i.updated_at}


# ---- overview -----------------------------------------------------------------------------------------------------

@router.get("/overview")
def overview(cu: CurrentUser = Depends(current_user), db: Session = Depends(get_db)):
    apps = db.scalars(select(App).order_by(App.name)).all()
    counts: dict[int, dict[str, int]] = {}
    for app_id, status, n in db.execute(select(Item.app_id, Item.status, func.count()).group_by(Item.app_id, Item.status)):
        counts.setdefault(app_id, {})[status] = n
    unanswered = dict(db.execute(select(Item.app_id, func.count()).where(Item.kind == "unanswered_ask",
                                                                         Item.status.in_(OPEN)).group_by(Item.app_id)).all())
    month = utcnow() - timedelta(days=30)
    tokens = {a: (i or 0) + (o or 0) for a, i, o in db.execute(
        select(TokenUsage.app_id, func.sum(TokenUsage.input_tokens), func.sum(TokenUsage.output_tokens))
        .where(TokenUsage.created_at >= month).group_by(TokenUsage.app_id))}
    markup = settings_store.get(db, "token_markup")
    live_after = utcnow() - timedelta(minutes=30)
    checks = summary(db, list(apps))
    rows = []
    for a in apps:
        c = counts.get(a.id, {})
        rows.append({"id": a.id, "slug": a.slug, "name": a.name, "url": a.url, "version": a.version, "active": a.active,
                     "in_production": a.in_production, "checklist": checks[a.id], "last_seen_at": a.last_seen_at,
                     "live": bool(a.last_seen_at and a.last_seen_at >= live_after),
                     "open": sum(c.get(s, 0) for s in OPEN), "closed": c.get("closed", 0),
                     "by_status": c, "unanswered_asks": unanswered.get(a.id, 0),
                     "tokens_30d": tokens.get(a.id, 0), "billable_tokens_30d": int(tokens.get(a.id, 0) * markup)})
    return {"apps": rows, "token_markup": markup,
            "totals": {"apps": len(apps), "open": sum(r["open"] for r in rows),
                       "unanswered_asks": sum(r["unanswered_asks"] for r in rows),
                       "tokens_30d": sum(r["tokens_30d"] for r in rows)}}


# ---- items --------------------------------------------------------------------------------------------------------

@router.get("/items")
def list_items(app: str | None = None, status: Literal["new", "in_progress", "planned", "closed", "open"] | None = None, kind: Kind | None = None,
               q: str | None = Query(default=None, max_length=100), limit: int = Query(default=200, le=500),
               cu: CurrentUser = Depends(current_user), db: Session = Depends(get_db)):
    query = select(Item, App).join(App, App.id == Item.app_id)
    if app:
        query = query.where(App.slug == app)
    if status == "open":
        query = query.where(Item.status.in_(OPEN))
    elif status:
        query = query.where(Item.status == status)
    if kind:
        query = query.where(Item.kind == kind)
    if q:
        like = f"%{q}%"
        query = query.where(or_(Item.message.like(like), Item.user_email.like(like), Item.user_name.like(like)))
    rows = db.execute(query.order_by(Item.id.desc()).limit(limit)).all()
    return [item_out(i, a) for i, a in rows]


@router.get("/items/{item_id}")
def get_item(item_id: int, cu: CurrentUser = Depends(current_user), db: Session = Depends(get_db)):
    i = db.get(Item, item_id)
    if not i:
        raise HTTPException(404, "Item not found.")
    return item_out(i, db.get(App, i.app_id))


def notify_closed(item_id: int, to: str, name: str | None, app_name: str, subject: str, message: str, reply: str | None):
    paras = [f"Hi {name or 'there'},", f"Thank you for your feedback on {app_name}. We have now closed it.",
             f"What you sent: \"{message[:500]}\""]
    if reply:
        paras.append(f"Our reply: {reply}")
    if mailer.send(to, subject.replace("{app}", app_name), paras):
        from ..db import SessionLocal
        with SessionLocal() as db:
            i = db.get(Item, item_id)
            if i:
                i.notified_at = utcnow()
                db.commit()


@router.patch("/items/{item_id}")
def update_item(item_id: int, body: ItemUpdate, tasks: BackgroundTasks, cu: CurrentUser = Depends(current_user),
                db: Session = Depends(get_db)):
    i = db.get(Item, item_id)
    if not i:
        raise HTTPException(404, "Item not found.")
    was_closed = i.status == "closed"
    changes = body.model_dump(exclude_unset=True)
    if "reply" in changes:
        i.reply = (changes["reply"] or "").strip() or None
    if changes.get("status"):
        i.status = changes["status"]
        i.closed_at = utcnow() if i.status == "closed" else None
    i.handled_by, i.updated_at = cu.id, utcnow()
    db.commit()
    app = db.get(App, i.app_id)
    if i.status == "closed" and not was_closed:
        tasks.add_task(notify_closed, i.id, i.user_email, i.user_name, app.name,
                       settings_store.get(db, "close_email_subject"), i.message, i.reply)
    return item_out(i, app)


# ---- app registry -------------------------------------------------------------------------------------------------

@router.get("/apps")
def list_apps(cu: CurrentUser = Depends(current_user), db: Session = Depends(get_db)):
    return [app_out(a) for a in db.scalars(select(App).order_by(App.name)).all()]


@router.post("/apps", status_code=201)
def create_app(body: AppIn, cu: CurrentUser = Depends(admin_user), db: Session = Depends(get_db)):
    a = App(**body.model_dump(), signing_secret=new_secret())
    db.add(a)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "An app with that short name already exists.")
    return app_out(a, secret=True)   # the only time the secret is shown, apart from rotating it


@router.patch("/apps/{app_id}")
def update_app(app_id: int, body: AppUpdate, cu: CurrentUser = Depends(admin_user), db: Session = Depends(get_db)):
    a = db.get(App, app_id)
    if not a:
        raise HTTPException(404, "App not found.")
    changes = body.model_dump(exclude_unset=True)
    if changes.get("in_production") and not a.in_production:
        a.production_at = utcnow()
    elif changes.get("in_production") is False:
        a.production_at = None
    for k, v in changes.items():
        setattr(a, k, v)
    db.commit()
    return app_out(a)


@router.post("/apps/{app_id}/rotate-secret")
def rotate_secret(app_id: int, cu: CurrentUser = Depends(admin_user), db: Session = Depends(get_db)):
    a = db.get(App, app_id)
    if not a:
        raise HTTPException(404, "App not found.")
    a.signing_secret = new_secret()
    db.commit()
    return app_out(a, secret=True)


# ---- users and settings -------------------------------------------------------------------------------------------

def user_out(u: User) -> dict:
    return {"id": u.id, "email": u.email, "full_name": u.full_name, "role": u.role, "active": u.active,
            "created_at": u.created_at}


@router.get("/users")
def list_users(cu: CurrentUser = Depends(admin_user), db: Session = Depends(get_db)):
    return [user_out(u) for u in db.scalars(select(User).order_by(User.full_name)).all()]


@router.post("/users", status_code=201)
def add_user(body: UserIn, tasks: BackgroundTasks, cu: CurrentUser = Depends(admin_user), db: Session = Depends(get_db)):
    email = body.email.strip().lower()
    if not EMAIL_SHAPE.match(email):
        raise HTTPException(422, "That is not an email address.")
    if find_user(db, email):
        raise HTTPException(409, "That person already has an account.")
    u = User(email=email, full_name=body.full_name.strip(), role=body.role, password_hash=None)
    db.add(u)
    db.flush()
    send_reset(db, u, tasks, first_time=True)
    db.commit()
    return user_out(u)


@router.patch("/users/{user_id}")
def update_user(user_id: int, body: UserUpdate, cu: CurrentUser = Depends(admin_user), db: Session = Depends(get_db)):
    u = db.get(User, user_id)
    if not u:
        raise HTTPException(404, "User not found.")
    changes = body.model_dump(exclude_unset=True)
    if u.id == cu.id and (changes.get("active") is False or changes.get("role") == "staff"):
        raise HTTPException(400, "You cannot remove your own admin access.")
    for k, v in changes.items():
        setattr(u, k, v)
    db.commit()
    return user_out(u)


@router.get("/settings")
def get_settings_(cu: CurrentUser = Depends(current_user), db: Session = Depends(get_db)):
    return settings_store.all_settings(db)


@router.put("/settings")
def put_settings(body: SettingsIn, cu: CurrentUser = Depends(admin_user), db: Session = Depends(get_db)):
    try:
        for k, v in body.values.items():
            settings_store.put(db, k, v.strip())
    except KeyError as e:
        raise HTTPException(422, f"Unknown setting: {e.args[0]}")
    except ValueError:
        raise HTTPException(422, "One of the values is not the right type (for example, a number).")
    db.commit()
    return settings_store.all_settings(db)
