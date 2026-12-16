"""The dashboard's Backups screen: whether each app's folder and databases are in last night's off-site backup to
CipherVault, and what the latest restore test found. Admins only.

The VM's cv-backup script (hub/deploy/vm/backup) writes a status file after each backup and restore test; this only
reads it, so the hub never needs root or the CipherVault keys."""
import json
import os
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends
from sqlalchemy import select, true
from sqlalchemy.orm import Session

from .. import monitor
from ..config import get_settings
from ..db import get_db
from ..models import App
from ..security import CurrentUser, admin_user

router = APIRouter(prefix="/api/backups", tags=["backups"])

STALE_AFTER = timedelta(hours=26)   # nightly, with some slack for a slow first upload


def _read_status(path: str) -> dict | None:
    try:
        with open(os.path.expanduser(path), encoding="utf-8") as f:
            data = json.load(f)
        return data if isinstance(data, dict) else None
    except (OSError, ValueError):
        return None


def _parse(ts: str | None) -> datetime | None:
    try:
        d = datetime.fromisoformat(ts) if ts else None
    except ValueError:
        return None
    return d.replace(tzinfo=timezone.utc) if d and d.tzinfo is None else d


def app_state(folder: dict | None, dbs: list[dict], backup_ok: bool, stale: bool) -> str:
    """ok / warning / missing for one app row: missing when its folder isn't in the backup or a database dump failed."""
    if not folder or not folder.get("in_backup") or any(not d.get("ok") for d in dbs):
        return "missing"
    if stale or not backup_ok or any(d.get("restore_ok") is False for d in dbs):
        return "warning"
    return "ok"


@router.get("")
def backups(cu: CurrentUser = Depends(admin_user), db: Session = Depends(get_db)):
    path = get_settings().backup_status_file
    status = _read_status(path)
    if not status or not status.get("backup"):
        return {"available": False, "status_file": path}
    b = status["backup"]
    last = _parse(b.get("at"))
    stale = not last or datetime.now(timezone.utc) - last > STALE_AFTER
    folders = {f["folder"]: f for f in b.get("folders", []) if isinstance(f, dict) and f.get("folder")}
    databases = [d for d in b.get("databases", []) if isinstance(d, dict)]
    apps = db.scalars(select(App).where(App.active == true()).order_by(App.name)).all()
    rows, known = [], set()
    for a in apps:
        name = monitor.folder_for(a)
        known.add(name)
        f = folders.get(name)
        dbs = [d for d in databases if d.get("app_folder") == name]
        rows.append({"app_id": a.id, "slug": a.slug, "name": a.name, "folder": a.install_dir or a.slug,
                     "in_production": a.in_production, "in_backup": bool(f and f.get("in_backup")),
                     "files": f.get("files", 0) if f else 0, "bytes": f.get("bytes", 0) if f else 0, "databases": dbs,
                     "state": app_state(f, dbs, bool(b.get("ok")), stale)})
    other_folders = [f for n, f in folders.items() if n not in known]
    other_dbs = [d for d in databases if d.get("app_folder") not in known]
    return {"available": True, "status_file": path, "stale": stale,
            "backup": {k: b.get(k) for k in ("at", "snapshot", "seconds", "ok", "warnings", "repository", "apps_dir",
                                              "stored_bytes", "snapshots")},
            "restore_test": status.get("restore_test"), "apps": rows,
            "other_folders": other_folders, "other_databases": other_dbs}
