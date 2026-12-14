"""The deployment checklist: every guideline against every app, so it is visible which apps in production meet them."""
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import func, select, true
from sqlalchemy.orm import Session

from ..db import get_db
from ..models import App, AppCheck, ChecklistItem, User, utcnow
from ..security import CurrentUser, admin_user, current_user

router = APIRouter(prefix="/api/checklist", tags=["checklist"])


class CheckIn(BaseModel):
    status: Literal["pending", "pass", "fail", "na"]
    note: str | None = Field(default=None, max_length=2000)


class ItemIn(BaseModel):
    title: str = Field(min_length=2, max_length=200)
    description: str = Field(default="", max_length=4000)


class ItemUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=2, max_length=200)
    description: str | None = Field(default=None, max_length=4000)
    active: bool | None = None


def item_out(i: ChecklistItem) -> dict:
    return {"id": i.id, "number": i.number, "title": i.title, "description": i.description, "active": i.active}


def summary(db: Session, apps: list[App]) -> dict[int, dict]:
    """passed / failed / total (not applicable ones left out of the total) per app, over active guidelines."""
    active = set(db.scalars(select(ChecklistItem.id).where(ChecklistItem.active == true())).all())
    out = {a.id: {"passed": 0, "failed": 0, "na": 0, "total": len(active)} for a in apps}
    if not apps:
        return out
    for app_id, item_id, status in db.execute(select(AppCheck.app_id, AppCheck.item_id, AppCheck.status)
                                              .where(AppCheck.app_id.in_([a.id for a in apps]))):
        if item_id not in active:
            continue
        s = out[app_id]
        if status == "pass":
            s["passed"] += 1
        elif status == "fail":
            s["failed"] += 1
        elif status == "na":
            s["na"] += 1
            s["total"] -= 1
    for s in out.values():
        s["complete"] = s["total"] > 0 and s["passed"] == s["total"]
    return out


@router.get("")
def checklist(production_only: bool = False, include_inactive: bool = False, cu: CurrentUser = Depends(current_user),
              db: Session = Depends(get_db)):
    q = select(ChecklistItem).order_by(ChecklistItem.number)
    if not include_inactive:
        q = q.where(ChecklistItem.active == true())
    items = db.scalars(q).all()
    aq = select(App).where(App.active == true()).order_by(App.in_production.desc(), App.name)
    if production_only:
        aq = aq.where(App.in_production == true())
    apps = db.scalars(aq).all()
    names = dict(db.execute(select(User.id, User.full_name)).all())
    checks: dict[int, dict] = {a.id: {} for a in apps}
    for c in db.scalars(select(AppCheck).where(AppCheck.app_id.in_([a.id for a in apps] or [0]))).all():
        checks[c.app_id][str(c.item_id)] = {"status": c.status, "note": c.note, "checked_at": c.checked_at,
                                            "checked_by": names.get(c.checked_by)}
    sums = summary(db, apps)
    return {"items": [item_out(i) for i in items],
            "apps": [{"id": a.id, "slug": a.slug, "name": a.name, "url": a.url, "in_production": a.in_production,
                      "production_at": a.production_at, "checks": checks[a.id], **sums[a.id]} for a in apps]}


@router.put("/apps/{app_id}/items/{item_id}")
def set_check(app_id: int, item_id: int, body: CheckIn, cu: CurrentUser = Depends(admin_user), db: Session = Depends(get_db)):
    if not db.get(App, app_id) or not db.get(ChecklistItem, item_id):
        raise HTTPException(404, "App or guideline not found.")
    c = db.scalar(select(AppCheck).where(AppCheck.app_id == app_id, AppCheck.item_id == item_id))
    if not c:
        c = AppCheck(app_id=app_id, item_id=item_id)
        db.add(c)
    c.status, c.note = body.status, (body.note or "").strip() or None
    c.checked_by, c.checked_at = cu.id, utcnow()
    db.commit()
    return {"status": c.status, "note": c.note, "checked_at": c.checked_at, "checked_by": cu.full_name}


@router.post("/items", status_code=201)
def add_item(body: ItemIn, cu: CurrentUser = Depends(admin_user), db: Session = Depends(get_db)):
    n = (db.scalar(select(func.max(ChecklistItem.number))) or 0) + 1
    i = ChecklistItem(number=n, title=body.title.strip(), description=body.description.strip())
    db.add(i)
    db.commit()
    return item_out(i)


@router.patch("/items/{item_id}")
def update_item(item_id: int, body: ItemUpdate, cu: CurrentUser = Depends(admin_user), db: Session = Depends(get_db)):
    i = db.get(ChecklistItem, item_id)
    if not i:
        raise HTTPException(404, "Guideline not found.")
    for k, v in body.model_dump(exclude_unset=True).items():
        setattr(i, k, v.strip() if isinstance(v, str) else v)
    db.commit()
    return item_out(i)
