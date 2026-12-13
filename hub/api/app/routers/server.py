"""The dashboard's Server screen: live hardware numbers, a week of history and the busiest processes. Admins only."""
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import monitor, settings_store
from ..db import get_db
from ..models import ServerSample, utcnow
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
