"""Server monitor: the hardware of the machine the hub runs on (on the VM, that is every app's server).

A background thread takes a reading every minute and keeps a week of history; the dashboard's Server screen shows the
latest reading, the history and the busiest processes. Nothing here can change the machine: it only reads."""
import logging
import os
import platform
import threading
import time
from collections import deque
from datetime import datetime, timedelta, timezone

import psutil
from sqlalchemy import delete, select, true

from . import settings_store
from .config import get_settings
from .db import SessionLocal
from .models import App, AppUsageSample, ServerSample, utcnow

log = logging.getLogger("feedbackhub.monitor")
SKIP_FS = {"squashfs", "tmpfs", "devtmpfs", "overlay", "iso9660"}

_last_net: tuple[float, int, int] | None = None
_net_lock = threading.Lock()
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


# The busiest-processes list is built by its own background thread and the Server screen reads the cached copy, so
# a slow scan can never hold up a request. On Windows, reading a process the hub isn't allowed to read can take
# seconds, so such processes are remembered and skipped, and each scan stops after a short time budget and carries on
# from where it stopped next time.
PROC_SCAN_SECONDS = 10       # how often the list is refreshed while someone has the Server screen open
PROC_BUDGET_SECONDS = 1.0    # the most one scan may spend
PROC_IDLE_SECONDS = 120      # stop scanning this long after the screen was last viewed
_procs: dict[int, psutil.Process] = {}
_proc_rows: dict[int, dict] = {}
_denied: set[int] = set()
_cursor = 0
_proc_lock = threading.Lock()
_viewed_at = 0.0


SLOW_READ_SECONDS = 0.5      # a new process that takes longer than this to read is skipped from then on


def scan_processes(budget: float = PROC_BUDGET_SECONDS) -> None:
    """Refresh the cached process readings, spending at most about `budget` seconds.

    Processes already in the list are re-read first, so their CPU figures stay current; the rest of the time goes to
    processes not seen yet, carrying on from where the previous scan stopped. The owner is read first: on Windows that
    fails quickly for system processes the hub may not read, which would otherwise take seconds each."""
    global _cursor
    start = time.monotonic()
    pids = sorted(psutil.pids())
    alive = set(pids)
    known = [p for p in pids if p in _proc_rows]
    new = [p for p in pids if p not in _proc_rows and p not in _denied]
    if _cursor >= len(new):
        _cursor = 0
    new_order = new[_cursor:] + new[:_cursor]
    new_done = 0
    fresh: dict[int, dict] = {}
    for pid in known + new_order:
        if time.monotonic() - start > budget:
            break
        first = pid not in _proc_rows
        new_done += first
        t0 = time.monotonic()
        try:
            proc = _procs.get(pid) or _procs.setdefault(pid, psutil.Process(pid))
            with proc.oneshot():
                user = proc.username()
                name = proc.name()
                cpu = proc.cpu_percent(None)   # since the previous reading; 0 the first time a process is seen
                mem = proc.memory_info().rss
        except (psutil.AccessDenied, KeyError):
            _denied.add(pid)
            continue
        except (psutil.NoSuchProcess, psutil.ZombieProcess, OSError):
            continue
        if first and time.monotonic() - t0 > SLOW_READ_SECONDS:
            _denied.add(pid)       # e.g. a Windows process read the slow way; not worth seconds of every scan
            continue
        if not name:
            continue
        fresh[pid] = {"pid": pid, "name": name[:60], "user": (user or "").split("\\")[-1][:30],
                      "cpu_percent": round(cpu, 1), "memory": mem}
    _cursor = (_cursor + new_done) % max(1, len(new))
    with _proc_lock:
        _proc_rows.update(fresh)
        for gone in [p for p in _proc_rows if p not in alive or p in _denied]:
            _proc_rows.pop(gone, None)
    for gone in [p for p in _procs if p not in alive]:
        _procs.pop(gone, None)
    _denied.intersection_update(alive)


def top_processes(limit: int = 8) -> list[dict]:
    """The cached busiest processes; never scans, so it is always quick."""
    global _viewed_at
    _viewed_at = time.monotonic()
    with _proc_lock:
        rows = list(_proc_rows.values())
    rows.sort(key=lambda r: (r["cpu_percent"], r["memory"]), reverse=True)
    return rows[:limit]


def _proc_loop(stop: threading.Event) -> None:
    while not stop.wait(PROC_SCAN_SECONDS):
        if time.monotonic() - _viewed_at > PROC_IDLE_SECONDS:
            continue
        try:
            scan_processes()
        except Exception as e:  # noqa: BLE001  (a failed scan must never stop the API)
            log.warning("Process scan failed: %s", type(e).__name__)


# Live readings for the Server screen: a reading every couple of seconds into a short rolling buffer, taken by its
# own thread and only while someone has the screen open. Requests just read the buffer, so they stay instant.
LIVE_SECONDS = 2
LIVE_POINTS = 150            # five minutes at one reading every two seconds
_live: deque = deque(maxlen=LIVE_POINTS)
_live_lock = threading.Lock()
_main_mount: tuple[float, str | None] = (0.0, None)


def _main_disk_mount() -> str | None:
    """The main disk's mount point, looked up once a minute (listing partitions can be slow on Windows)."""
    global _main_mount
    if time.monotonic() - _main_mount[0] > 60 or _main_mount[1] is None:
        ds = disks()
        root = next((d for d in ds if d["mount"] in ("/", "C:\\")), None) or (max(ds, key=lambda d: d["total"]) if ds else None)
        _main_mount = (time.monotonic(), root["mount"] if root else None)
    return _main_mount[1]


def live_reading() -> dict:
    mount = _main_disk_mount()
    try:
        disk = psutil.disk_usage(mount).percent if mount else 0.0
    except OSError:
        disk = 0.0
    net_in, net_out = _net_rates()
    return {"t": utcnow(), "cpu": psutil.cpu_percent(None), "memory": psutil.virtual_memory().percent,
            "disk": disk, "net_in": round(net_in, 1), "net_out": round(net_out, 1)}


def live_since(since: datetime | None = None) -> list[dict]:
    """Readings newer than `since` (all of the buffer when it is None). Never measures anything itself."""
    global _viewed_at
    _viewed_at = time.monotonic()
    with _live_lock:
        rows = list(_live)
    return [r for r in rows if since is None or r["t"] > since]


def _live_loop(stop: threading.Event) -> None:
    psutil.cpu_percent(None)   # prime this thread's CPU baseline
    while not stop.wait(LIVE_SECONDS):
        if time.monotonic() - _viewed_at > PROC_IDLE_SECONDS:
            continue
        try:
            r = live_reading()
            with _live_lock:
                _live.append(r)
        except Exception as e:  # noqa: BLE001  (a failed reading must never stop the API)
            log.warning("Live reading failed: %s", type(e).__name__)


# Use per app. Every app lives in its own folder under APPS_DIR (~/apps/<app> on the VM) and its services run from
# there, so a process belongs to an app when its working directory or program path is inside that folder (child
# processes inherit the working directory, so workers count too). A thread measures this every APP_SECONDS; the
# Server screen reads the result, and a reading per app is stored every minute for the history charts.
APP_SECONDS = 10
APP_BUDGET_SECONDS = 3.0
DIR_SIZE_SECONDS = 1800      # folder sizes are walked every half hour
_app_procs: dict[int, psutil.Process] = {}
_app_dir_of: dict[int, tuple[str | None, float]] = {}   # pid -> (app folder or None, when looked up)
_app_denied: dict[int, float] = {}                         # pid -> when it could not be read (own set, not _denied)
_app_usage: dict[str, dict] = {}
_app_usage_at: datetime | None = None
_dir_sizes: dict[str, int] = {}
_dir_sizes_at: float | None = None
_app_lock = threading.Lock()


def apps_root() -> str:
    return os.path.normcase(os.path.abspath(os.path.expanduser(get_settings().apps_dir)))


def _folder_of(paths: list[str], root: str) -> str | None:
    for raw in paths:
        if not raw or not os.path.isabs(raw):
            continue
        p = os.path.normcase(os.path.abspath(raw))
        if p.startswith(root + os.sep):
            return p[len(root) + 1:].split(os.sep)[0] or None
    return None


def _proc_folder(proc: psutil.Process, root: str) -> tuple[str | None, bool]:
    """The app folder a process runs from, and whether that answer is certain (its working directory could be read)."""
    paths: list[str] = []
    certain = False
    for get in (proc.cwd, proc.exe):
        try:
            paths.append(get())
            certain = True
        except (psutil.AccessDenied, psutil.ZombieProcess, OSError):
            pass
    try:
        paths.extend(proc.cmdline()[:4])
    except (psutil.AccessDenied, psutil.ZombieProcess, OSError):
        pass
    return _folder_of(paths, root), certain


RECHECK_SECONDS = 600        # a process found outside the apps folder, or unreadable, is looked at again after this


def scan_app_usage(budget: float = APP_BUDGET_SECONDS) -> dict[str, dict]:
    """CPU (share of one core), memory and process ids per app folder.

    Each process's folder is looked up once and remembered. This scan keeps its own memory, separate from the
    busiest-processes list (which skips slow processes), and anything it could not place is looked at again after
    RECHECK_SECONDS, so an app process is never left out for good because of one bad moment."""
    global _app_usage, _app_usage_at
    root = apps_root()
    start = time.monotonic()
    now = time.monotonic()
    pids = psutil.pids()
    alive = set(pids)
    totals: dict[str, dict] = {}
    for pid in pids:
        if time.monotonic() - start > budget:
            break
        if now - _app_denied.get(pid, -RECHECK_SECONDS - 1) < RECHECK_SECONDS:
            continue
        known = _app_dir_of.get(pid)
        if known is not None and known[0] is None and now - known[1] < RECHECK_SECONDS:
            continue
        try:
            proc = _app_procs.get(pid) or _app_procs.setdefault(pid, psutil.Process(pid))
            if known is None or known[0] is None:
                proc.username()                     # fails fast for protected Windows processes
                folder, certain = _proc_folder(proc, root)
                if folder is None and not certain:
                    _app_denied[pid] = now
                    continue
                _app_dir_of[pid] = (folder, now)
            folder = _app_dir_of[pid][0]
            if folder is None:
                continue
            with proc.oneshot():
                cpu = proc.cpu_percent(None)
                mem = proc.memory_info().rss
        except (psutil.AccessDenied, KeyError):
            _app_denied[pid] = now
            continue
        except (psutil.NoSuchProcess, psutil.ZombieProcess, OSError):
            continue
        _app_denied.pop(pid, None)
        t = totals.setdefault(folder, {"cpu_percent": 0.0, "memory": 0, "pids": []})
        t["cpu_percent"] += cpu
        t["memory"] += mem
        t["pids"].append(pid)
    for cache in (_app_procs, _app_dir_of, _app_denied):
        for gone in [p for p in cache if p not in alive]:
            cache.pop(gone, None)
    for t in totals.values():
        t["cpu_percent"] = round(t["cpu_percent"], 1)
    with _app_lock:
        _app_usage, _app_usage_at = totals, utcnow()
    return totals


def folder_size(path: str, budget: float = 20.0) -> int:
    total, start = 0, time.monotonic()
    for dirpath, dirnames, filenames in os.walk(path, onerror=lambda e: None):
        if time.monotonic() - start > budget:
            break
        dirnames[:] = [d for d in dirnames if not os.path.islink(os.path.join(dirpath, d))]
        for f in filenames:
            try:
                total += os.lstat(os.path.join(dirpath, f)).st_size
            except OSError:
                pass
    return total


def refresh_dir_sizes() -> None:
    global _dir_sizes, _dir_sizes_at
    root = apps_root()
    sizes = {}
    try:
        entries = [e for e in os.scandir(root) if e.is_dir(follow_symlinks=False)]
    except OSError:
        entries = []
    for e in entries:
        sizes[os.path.normcase(e.name)] = folder_size(e.path)
    with _app_lock:
        _dir_sizes, _dir_sizes_at = sizes, time.monotonic()


def app_usage() -> tuple[dict[str, dict], dict[str, int], datetime | None]:
    with _app_lock:
        return dict(_app_usage), dict(_dir_sizes), _app_usage_at


def sizes_ready() -> bool:
    return _dir_sizes_at is not None


def folder_for(app: App) -> str:
    return os.path.normcase(app.install_dir or app.slug)


def store_app_samples() -> None:
    usage, _, _ = app_usage()
    with SessionLocal() as db:
        for a in db.scalars(select(App).where(App.active == true())).all():
            u = usage.get(folder_for(a))
            db.add(AppUsageSample(app_id=a.id, cpu_percent=u["cpu_percent"] if u else 0.0,
                                  memory_bytes=float(u["memory"]) if u else 0.0, processes=len(u["pids"]) if u else 0))
        keep = settings_store.get(db, "monitor_keep_days")
        db.execute(delete(AppUsageSample).where(AppUsageSample.taken_at < utcnow() - timedelta(days=keep)))
        db.commit()


def app_processes(pids: list[int]) -> list[dict]:
    """Details of one app's processes for its detail screen: a handful of processes the hub's own user runs."""
    out = []
    for pid in pids[:60]:
        try:
            p = _app_procs.get(pid) or psutil.Process(pid)
            with p.oneshot():
                row = {"pid": pid, "name": p.name()[:60], "cmd": " ".join(p.cmdline())[:300],
                       "cpu_percent": round(p.cpu_percent(None), 1), "memory": p.memory_info().rss,
                       "threads": p.num_threads(), "started_at": datetime.fromtimestamp(p.create_time(), tz=timezone.utc).replace(tzinfo=None),
                       "ports": []}
            try:
                conns = p.net_connections(kind="inet")
            except (psutil.AccessDenied, OSError, AttributeError):
                conns = []
            row["ports"] = sorted({f"{c.laddr.ip}:{c.laddr.port}" for c in conns if c.status == psutil.CONN_LISTEN and c.laddr})
            out.append(row)
        except (psutil.NoSuchProcess, psutil.AccessDenied, psutil.ZombieProcess, OSError):
            continue
    out.sort(key=lambda r: r["started_at"])
    return out


def _apps_loop(stop: threading.Event) -> None:
    last_store = time.monotonic()
    while not stop.wait(APP_SECONDS):
        try:
            scan_app_usage()
            if _dir_sizes_at is None or time.monotonic() - _dir_sizes_at > DIR_SIZE_SECONDS:
                refresh_dir_sizes()
            if time.monotonic() - last_store >= 60:
                store_app_samples()
                last_store = time.monotonic()
        except Exception as e:  # noqa: BLE001  (a failed reading must never stop the API)
            log.warning("Per-app reading failed: %s", type(e).__name__)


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
        threading.Thread(target=_proc_loop, args=(_stop,), name="process-scan", daemon=True).start()
        threading.Thread(target=_live_loop, args=(_stop,), name="server-live", daemon=True).start()
        threading.Thread(target=_apps_loop, args=(_stop,), name="app-usage", daemon=True).start()


def stop() -> None:
    _stop.set()
