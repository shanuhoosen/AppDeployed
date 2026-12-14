"""The dashboard's Server screen: live hardware numbers, a week of history and the busiest processes. Admins only."""
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select, true
from sqlalchemy.orm import Session

import psutil

from .. import monitor, settings_store
from ..config import get_settings
from ..db import get_db
from ..models import App, AppUsageSample, ServerSample, utcnow
from ..security import CurrentUser, admin_user

router = APIRouter(prefix="/api/server", tags=["server"])


def level(percent: float, warn: float, critical: float) -> str:
    return "critical" if percent >= critical else "warning" if percent >= warn else "good"


@router.get("")
def now(cu: CurrentUser = Depends(admin_user), db: Session = Depends(get_db)):
    snap = monitor.snapshot()
    warn, crit = settings_store.get(db, "monitor_warn_percent"), settings_store.get(db, "monitor_critical_percent")
    snap["thresholds"] = {"warning": warn, "critical": crit}
    snap["levels"] = {"cpu": level(snap["cpu"]["percent"], warn, crit),
                      "memory": level(snap["memory"]["percent"], warn, crit),
                      "disk": level(monitor.main_disk_percent(snap["disks"]), warn, crit)}
    return snap


@router.get("/live")
def live(since: datetime | None = None, cu: CurrentUser = Depends(admin_user), db: Session = Depends(get_db)):
    """Readings every couple of seconds for the last few minutes; pass `since` to get only newer ones."""
    if since is not None and since.tzinfo is not None:
        since = since.astimezone(timezone.utc).replace(tzinfo=None)
    rows = monitor.live_since(since)
    warn, crit = settings_store.get(db, "monitor_warn_percent"), settings_store.get(db, "monitor_critical_percent")
    last = rows[-1] if rows else None
    levels = ({k: level(last[k], warn, crit) for k in ("cpu", "memory", "disk")} if last else None)
    return {"interval_seconds": monitor.LIVE_SECONDS, "samples": rows, "levels": levels}


@router.get("/history")
def history(hours: int = Query(default=24, ge=1, le=24 * 31), points: int = Query(default=240, ge=10, le=1000),
            cu: CurrentUser = Depends(admin_user), db: Session = Depends(get_db)):
    rows = db.scalars(select(ServerSample).where(ServerSample.taken_at >= utcnow() - timedelta(hours=hours))
                      .order_by(ServerSample.taken_at)).all()
    step = max(1, -(-len(rows) // points))          # average buckets so the chart stays light
    out = []
    for i in range(0, len(rows), step):
        b = rows[i:i + step]
        avg = lambda f: round(sum(getattr(r, f) for r in b) / len(b), 2)  # noqa: E731
        out.append({"t": b[-1].taken_at, "cpu": avg("cpu_percent"), "memory": avg("memory_percent"),
                    "disk": avg("disk_percent"), "net_in": avg("net_in_bps"), "net_out": avg("net_out_bps")})
    return {"hours": hours, "samples": out}


def _app_row(a: App, usage: dict, sizes: dict, mem_total: int) -> dict:
    folder = monitor.folder_for(a)
    u = usage.get(folder)
    return {"app_id": a.id, "slug": a.slug, "name": a.name, "folder": a.install_dir or a.slug,
            "in_production": a.in_production, "running": bool(u and u["pids"]),
            "cpu_percent": u["cpu_percent"] if u else 0.0, "memory": u["memory"] if u else 0,
            "memory_percent": round(100 * u["memory"] / mem_total, 1) if u and mem_total else 0.0,
            "processes": len(u["pids"]) if u else 0, "disk": sizes.get(folder),
            "disk_state": "ok" if folder in sizes else "missing" if monitor.sizes_ready() else "pending"}


@router.get("/apps")
def apps_usage(cu: CurrentUser = Depends(admin_user), db: Session = Depends(get_db)):
    """Each registered app's share of the server right now, plus folders under APPS_DIR that no app is registered for."""
    usage, sizes, taken_at = monitor.app_usage()
    mem_total = psutil.virtual_memory().total
    apps = db.scalars(select(App).where(App.active == true()).order_by(App.name)).all()
    rows = [_app_row(a, usage, sizes, mem_total) for a in apps]
    known = {monitor.folder_for(a) for a in apps}
    other = [{"folder": f, "cpu_percent": u["cpu_percent"], "memory": u["memory"], "processes": len(u["pids"]),
              "disk": sizes.get(f)} for f, u in usage.items() if f not in known]
    rows.sort(key=lambda r: (r["cpu_percent"], r["memory"]), reverse=True)
    return {"apps_dir": get_settings().apps_dir, "taken_at": taken_at, "interval_seconds": monitor.APP_SECONDS,
            "apps": rows, "unregistered": other}


@router.get("/apps/{app_id}")
def app_detail(app_id: int, hours: int = Query(default=24, ge=1, le=24 * 31), points: int = Query(default=240, ge=10, le=1000),
               cu: CurrentUser = Depends(admin_user), db: Session = Depends(get_db)):
    """One app: its processes (with listening ports and start times), its use now and its history."""
    a = db.get(App, app_id)
    if not a:
        raise HTTPException(404, "No such app.")
    usage, sizes, taken_at = monitor.app_usage()
    row = _app_row(a, usage, sizes, psutil.virtual_memory().total)
    u = usage.get(monitor.folder_for(a))
    procs = monitor.app_processes(u["pids"]) if u else []
    rows = db.scalars(select(AppUsageSample).where(AppUsageSample.app_id == a.id,
                                                   AppUsageSample.taken_at >= utcnow() - timedelta(hours=hours))
                      .order_by(AppUsageSample.taken_at)).all()
    step = max(1, -(-len(rows) // points))
    hist = []
    for i in range(0, len(rows), step):
        b = rows[i:i + step]
        hist.append({"t": b[-1].taken_at, "cpu": round(sum(r.cpu_percent for r in b) / len(b), 2),
                     "memory": round(sum(r.memory_bytes for r in b) / len(b)), "processes": max(r.processes for r in b)})
    started = min((p["started_at"] for p in procs), default=None)
    ports = sorted({port for p in procs for port in p["ports"]})
    return {**row, "url": a.url, "repo": a.repo, "apps_dir": get_settings().apps_dir, "taken_at": taken_at,
            "up_since": started, "ports": ports, "process_list": procs, "hours": hours, "history": hist,
            "last_seen_at": a.last_seen_at, "version": a.version}
