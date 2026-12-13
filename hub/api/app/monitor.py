"""Server monitor: the hardware of the machine the hub runs on (on the VM, that is every app's server).

A background thread takes a reading every minute and keeps a week of history; the dashboard's Server screen shows the
latest reading, the history and the busiest processes. Nothing here can change the machine: it only reads."""
import logging
import os
import platform
import threading
import time
from datetime import datetime, timedelta, timezone

import psutil
from sqlalchemy import delete

from . import settings_store
from .config import get_settings
from .db import SessionLocal
from .models import ServerSample, utcnow

log = logging.getLogger("feedbackhub.monitor")
SKIP_FS = {"squashfs", "tmpfs", "devtmpfs", "overlay", "iso9660"}

_last_net: tuple[float, int, int] | None = None
_net_lock = threading.Lock()
_procs: dict[int, psutil.Process] = {}


def _net_rates() -> tuple[float, float]:
    """Bytes per second in and out since the previous call (0 on the first)."""
    global _last_net
    c = psutil.net_io_counters()
    now = time.monotonic()
    with _net_lock:
        prev, _last_net = _last_net, (now, c.bytes_recv, c.bytes_sent)
    if not prev or now - prev[0] <= 0:
        return 0.0, 0.0
    dt = now - prev[0]
    return max(0.0, (c.bytes_recv - prev[1]) / dt), max(0.0, (c.bytes_sent - prev[2]) / dt)


def disks() -> list[dict]:
    out, seen = [], set()
    for p in psutil.disk_partitions(all=False):
        if p.fstype in SKIP_FS or p.mountpoint.startswith(("/snap", "/boot/efi")) or p.device in seen:
            continue
        seen.add(p.device)
        try:
            u = psutil.disk_usage(p.mountpoint)
        except (PermissionError, OSError):
            continue
        out.append({"mount": p.mountpoint, "total": u.total, "used": u.used, "free": u.free, "percent": u.percent})
    return out


def main_disk_percent(ds: list[dict]) -> float:
    if not ds:
        return 0.0
    root = next((d for d in ds if d["mount"] in ("/", "C:\\")), None)
    return (root or max(ds, key=lambda d: d["total"]))["percent"]


def top_processes(limit: int = 8) -> list[dict]:
    rows = []
    alive = set()
    for p in psutil.process_iter(["pid", "name", "username", "memory_info"]):
        alive.add(p.info["pid"])
        proc = _procs.setdefault(p.info["pid"], p)
        try:
            cpu = proc.cpu_percent(None)       # since the previous call; 0 the first time a process is seen
        except (psutil.NoSuchProcess, psutil.AccessDenied):
            continue
        mem = p.info["memory_info"].rss if p.info["memory_info"] else 0
        rows.append({"pid": p.info["pid"], "name": (p.info["name"] or "?")[:60],
                     "user": (p.info["username"] or "").split("\\")[-1][:30], "cpu_percent": round(cpu, 1), "memory": mem})
    for pid in list(_procs):
        if pid not in alive:
            _procs.pop(pid, None)
    rows.sort(key=lambda r: (r["cpu_percent"], r["memory"]), reverse=True)
    return rows[:limit]


def load_1m() -> float | None:
    try:
        return round(os.getloadavg()[0], 2)
    except (AttributeError, OSError):
        return None


def snapshot() -> dict:
    vm, sw = psutil.virtual_memory(), psutil.swap_memory()
    ds = disks()
    net_in, net_out = _net_rates()
    boot = datetime.fromtimestamp(psutil.boot_time(), tz=timezone.utc)
    return {
        "host": platform.node(), "os": f"{platform.system()} {platform.release()}",
        "cpu": {"percent": psutil.cpu_percent(interval=0.3), "cores": psutil.cpu_count(logical=True),
                "per_core": psutil.cpu_percent(interval=None, percpu=True), "load_1m": load_1m()},
        "memory": {"total": vm.total, "used": vm.total - vm.available, "percent": vm.percent},
        "swap": {"total": sw.total, "used": sw.used, "percent": sw.percent},
        "disks": ds,
        "network": {"in_bps": net_in, "out_bps": net_out},
        "uptime_seconds": int((datetime.now(timezone.utc) - boot).total_seconds()),
        "processes": top_processes(),
        "taken_at": utcnow(),
    }


def take_sample() -> ServerSample:
    ds = disks()
    net_in, net_out = _net_rates()
    sample = ServerSample(cpu_percent=psutil.cpu_percent(interval=0.5), memory_percent=psutil.virtual_memory().percent,
                          disk_percent=main_disk_percent(ds), net_in_bps=net_in, net_out_bps=net_out, load_1m=load_1m())
    with SessionLocal() as db:
        db.add(sample)
        keep = settings_store.get(db, "monitor_keep_days")
        db.execute(delete(ServerSample).where(ServerSample.taken_at < utcnow() - timedelta(days=keep)))
        db.commit()
    return sample


def _loop(interval: int, stop: threading.Event) -> None:
    _net_rates()   # prime the network counters
    while not stop.wait(interval):
        try:
            take_sample()
        except Exception as e:  # noqa: BLE001  (a failed reading must never stop the API)
            log.warning("Server reading failed: %s", type(e).__name__)


_stop = threading.Event()


def start() -> None:
    interval = get_settings().monitor_interval_seconds
    if interval > 0:
        threading.Thread(target=_loop, args=(interval, _stop), name="server-monitor", daemon=True).start()


def stop() -> None:
    _stop.set()
