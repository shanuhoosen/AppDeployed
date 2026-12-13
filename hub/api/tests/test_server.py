from datetime import timedelta

from app import monitor
from app.models import ServerSample, utcnow


def test_snapshot_shape(logged_in):
    r = logged_in.get("/api/server")
    assert r.status_code == 200
    d = r.json()
    assert 0 <= d["cpu"]["percent"] <= 100 and d["cpu"]["cores"] >= 1
    assert d["memory"]["total"] > 0 and isinstance(d["disks"], list)
    assert d["levels"]["cpu"] in ("good", "warning", "critical")
    assert d["thresholds"] == {"warning": 80, "critical": 90}


def test_levels_follow_settings():
    from app.routers.server import level
    assert level(79, 80, 90) == "good" and level(85, 80, 90) == "warning" and level(95, 80, 90) == "critical"


def test_sample_history_and_pruning(logged_in, db):
    db.add(ServerSample(taken_at=utcnow() - timedelta(days=9), cpu_percent=1, memory_percent=1, disk_percent=1,
                        net_in_bps=0, net_out_bps=0))
    db.commit()
    monitor.take_sample()
    monitor.take_sample()
    assert db.query(ServerSample).count() == 2           # the 9-day-old reading was pruned (keep 7 days)
    h = logged_in.get("/api/server/history?hours=24").json()
    assert len(h["samples"]) == 2 and {"cpu", "memory", "disk", "net_in", "net_out", "t"} <= set(h["samples"][0])


def test_history_is_downsampled(logged_in, db):
    now = utcnow()
    for i in range(100):
        db.add(ServerSample(taken_at=now - timedelta(minutes=i), cpu_percent=i, memory_percent=50, disk_percent=40,
                            net_in_bps=10, net_out_bps=5))
    db.commit()
    s = logged_in.get("/api/server/history?hours=24&points=10").json()["samples"]
    assert len(s) == 10


def test_admins_only(client, db):
    from app.models import User
    from app.security import hash_password
    db.add(User(email="staff@changecubed.co.za", full_name="Staff", role="staff", password_hash=hash_password("staff password 1")))
    db.commit()
    assert client.get("/api/server").status_code == 401
    client.post("/api/auth/login", json={"email": "staff@changecubed.co.za", "password": "staff password 1"})
    assert client.get("/api/server").status_code == 403


class _FakeProc:
    def __init__(self, pid, denied=False):
        self.pid, self.denied = pid, denied

    def oneshot(self):
        import contextlib
        return contextlib.nullcontext()

    def cpu_percent(self, _):
        import psutil
        if self.denied:
            raise psutil.AccessDenied(self.pid)
        return float(self.pid)

    def memory_info(self):
        return type("M", (), {"rss": self.pid * 1000})()

    def name(self):
        return f"proc{self.pid}"

    def username(self):
        return "MACHINE\\\\shanu"


def test_process_list_is_cached_and_skips_denied(monkeypatch, logged_in):
    import psutil
    procs = {1: _FakeProc(1), 2: _FakeProc(2, denied=True), 3: _FakeProc(3)}
    calls = []

    def make(pid):
        calls.append(pid)
        return procs[pid]

    monkeypatch.setattr(monitor, "_procs", {})
    monkeypatch.setattr(monitor, "_proc_rows", {})
    monkeypatch.setattr(monitor, "_denied", set())
    monkeypatch.setattr(psutil, "pids", lambda: list(procs))
    monkeypatch.setattr(psutil, "Process", make)
    monitor.scan_processes()
    monitor.scan_processes()
    assert calls.count(2) == 1                       # a process we can't read is tried once, then skipped
    rows = logged_in.get("/api/server").json()["processes"]
    assert [r["pid"] for r in rows] == [3, 1] and rows[0]["user"] == "shanu"
    del procs[3]
    monitor.scan_processes()
    assert [r["pid"] for r in monitor.top_processes()] == [1]


def test_scan_respects_time_budget(monkeypatch):
    import psutil
    monkeypatch.setattr(monitor, "_procs", {})
    monkeypatch.setattr(monitor, "_proc_rows", {})
    monkeypatch.setattr(monitor, "_denied", set())
    monkeypatch.setattr(monitor, "_cursor", 0)
    monkeypatch.setattr(psutil, "pids", lambda: list(range(1, 11)))
    monkeypatch.setattr(psutil, "Process", _FakeProc)
    monitor.scan_processes(budget=-1)               # out of time at once: nothing read, nothing blocks
    assert monitor.top_processes() == []
    monitor.scan_processes(budget=5)
    assert len(monitor._proc_rows) == 10


def test_known_processes_are_reread_first_and_nameless_skipped(monkeypatch):
    import psutil
    procs = {i: _FakeProc(i) for i in range(1, 6)}
    nameless = _FakeProc(6)
    nameless.name = lambda: ""
    procs[6] = nameless
    order = []

    def make(pid):
        return procs[pid]

    for p in procs.values():
        orig = p.cpu_percent
        p.cpu_percent = (lambda o, pid: (lambda _: (order.append(pid), o(None))[1]))(orig, p.pid)
    monkeypatch.setattr(monitor, "_procs", {})
    monkeypatch.setattr(monitor, "_proc_rows", {5: {"pid": 5, "name": "busy", "user": "", "cpu_percent": 90.0, "memory": 1}})
    monkeypatch.setattr(monitor, "_denied", set())
    monkeypatch.setattr(monitor, "_cursor", 0)
    monkeypatch.setattr(psutil, "pids", lambda: list(procs))
    monkeypatch.setattr(psutil, "Process", make)
    monitor.scan_processes(budget=5)
    assert order[0] == 5                                   # the process already listed is refreshed first
    assert 6 not in monitor._proc_rows and len(monitor._proc_rows) == 5


def test_live_readings(monkeypatch, logged_in):
    from datetime import timedelta as td
    monkeypatch.setattr(monitor, "_live", __import__("collections").deque(maxlen=monitor.LIVE_POINTS))
    r = monitor.live_reading()
    assert {"t", "cpu", "memory", "disk", "net_in", "net_out"} <= set(r) and 0 <= r["memory"] <= 100
    base = utcnow()
    for i in range(3):
        monitor._live.append({"t": base + td(seconds=2 * i), "cpu": 50.0 + i, "memory": 85.0, "disk": 95.0, "net_in": 1.0, "net_out": 2.0})
    d = logged_in.get("/api/server/live").json()
    assert len(d["samples"]) == 3 and d["interval_seconds"] == monitor.LIVE_SECONDS
    assert d["levels"] == {"cpu": "good", "memory": "warning", "disk": "critical"}
    since = d["samples"][0]["t"]
    assert [s["cpu"] for s in logged_in.get("/api/server/live", params={"since": since}).json()["samples"]] == [51.0, 52.0]


def test_live_is_empty_and_quick_before_any_reading(monkeypatch, logged_in):
    monkeypatch.setattr(monitor, "_live", __import__("collections").deque(maxlen=monitor.LIVE_POINTS))
    d = logged_in.get("/api/server/live").json()
    assert d["samples"] == [] and d["levels"] is None
