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
