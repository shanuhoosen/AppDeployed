import socket
import subprocess
import sys
import time

import pytest

from app import monitor
from app.config import get_settings
from app.models import App, AppUsageSample


@pytest.fixture
def demo_app(tmp_path, monkeypatch, db):
    root = tmp_path / "apps"
    (root / "demo-folder" / "api").mkdir(parents=True)
    (root / "demo-folder" / "api" / "data.bin").write_bytes(b"x" * 5000)
    (root / "stray").mkdir()
    monkeypatch.setattr(get_settings(), "apps_dir", str(root))
    for name in ("_app_procs", "_app_dir_of", "_app_denied", "_app_usage", "_dir_sizes"):
        monkeypatch.setattr(monitor, name, {})
    monkeypatch.setattr(monitor, "_denied", set())
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    code = f"import socket,time; s=socket.socket(); s.bind(('127.0.0.1',{port})); s.listen(); time.sleep(60)"
    # on Windows a venv's python.exe is a launcher that starts the real Python as a second process; use the real one
    py = getattr(sys, "_base_executable", None) or sys.executable
    proc = subprocess.Popen([py, "-c", code], cwd=root / "demo-folder" / "api")
    stray = subprocess.Popen([py, "-c", "import time; time.sleep(60)"], cwd=root / "stray")
    a = App(slug="demo", name="Demo app", signing_secret="s", install_dir="demo-folder", in_production=True)
    db.add(a)
    db.commit()
    time.sleep(0.5)
    yield a, proc, port
    proc.kill()
    stray.kill()


def test_usage_per_app(demo_app, logged_in):
    a, proc, port = demo_app
    monitor.scan_app_usage()
    monitor.refresh_dir_sizes()
    d = logged_in.get("/api/server/apps").json()
    row = next(r for r in d["apps"] if r["slug"] == "demo")
    assert row["running"] and row["processes"] >= 1 and row["memory"] > 0 and row["folder"] == "demo-folder"
    assert row["disk"] >= 5000
    assert [u["folder"] for u in d["unregistered"]] == ["stray"]          # a folder no app is registered for


def test_app_detail_and_history(demo_app, logged_in, db):
    a, proc, port = demo_app
    monitor.scan_app_usage()
    monitor.store_app_samples()
    monitor.store_app_samples()
    assert db.query(AppUsageSample).filter_by(app_id=a.id).count() == 2
    d = logged_in.get(f"/api/server/apps/{a.id}").json()
    assert proc.pid in [p["pid"] for p in d["process_list"]]
    assert f"127.0.0.1:{port}" in d["ports"] and d["up_since"]
    assert len(d["history"]) == 2 and d["history"][0]["processes"] >= 1
    assert logged_in.get("/api/server/apps/9999").status_code == 404


def test_folder_matching():
    import os
    root = os.path.normcase(os.path.abspath("/srv/apps"))
    assert monitor._folder_of([os.path.join(root, "partners", "api")], root) == "partners"
    assert monitor._folder_of(["relative/path", "/elsewhere/x"], root) is None
    assert monitor._folder_of([root + "-other/x"], root) is None


def test_install_dir_is_a_plain_folder_name(logged_in):
    bad = logged_in.post("/api/apps", json={"slug": "bad-one", "name": "Bad", "install_dir": "../etc"})
    assert bad.status_code == 422
    ok = logged_in.post("/api/apps", json={"slug": "good-one", "name": "Good", "install_dir": "PartnerNetwork"})
    assert ok.status_code == 201 and ok.json()["install_dir"] == "PartnerNetwork"


def test_busy_list_skips_do_not_hide_an_app(demo_app):
    # the busiest-processes list marks slow processes in _denied; the per-app scan must still count them
    a, proc, port = demo_app
    monitor._denied.add(proc.pid)
    assert proc.pid in monitor.scan_app_usage()["demo-folder"]["pids"]


def test_failed_lookup_is_retried(demo_app, monkeypatch):
    a, proc, port = demo_app
    real = monitor._proc_folder
    monkeypatch.setattr(monitor, "_proc_folder", lambda p, root: (None, False))      # e.g. a moment it can't be read
    assert "demo-folder" not in monitor.scan_app_usage()
    monkeypatch.setattr(monitor, "_proc_folder", real)
    monkeypatch.setattr(monitor, "RECHECK_SECONDS", 0)
    assert proc.pid in monitor.scan_app_usage()["demo-folder"]["pids"]
