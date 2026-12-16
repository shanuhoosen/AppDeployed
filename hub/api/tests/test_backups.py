import json
from datetime import datetime, timedelta, timezone

from app.config import get_settings
from app.models import App


def _status(tmp_path, at=None, restore_ok=True):
    at = at or datetime.now(timezone.utc)
    data = {"version": 1, "backup": {
        "at": at.isoformat(timespec="seconds"), "snapshot": "c450e89b", "seconds": 35, "ok": True, "warnings": [],
        "repository": "s3:https://s3.ciphervault.online/backups/nextgrid", "apps_dir": "/home/shanu/apps",
        "stored_bytes": 1459000000, "snapshots": 1,
        "folders": [{"folder": "partner-network", "in_backup": True, "files": 120, "bytes": 5000000, "databases": ["PartnerNetwork"]},
                    {"folder": "app-store", "in_backup": True, "files": 30, "bytes": 90000, "databases": []}],
        "databases": [
            {"engine": "sqlserver", "server": "local", "name": "PartnerNetwork", "bytes": 9000000, "ok": True,
             "app_folder": "partner-network", "restore_ok": restore_ok, "restore_detail": "12 of 12 tables, integrity check OK"},
            {"engine": "postgres", "server": "docker:aimt-postgres", "name": "postiz", "bytes": 400000, "ok": True,
             "app_folder": None, "restore_ok": True, "restore_detail": "40 tables"}]},
        "restore_test": {"at": at.isoformat(timespec="seconds"), "ok": restore_ok, "restored": 3, "failed": 0, "results": []}}
    p = tmp_path / "status.json"
    p.write_text(json.dumps(data))
    return p


def _use(monkeypatch, path):
    monkeypatch.setattr(get_settings(), "backup_status_file", str(path))


def test_no_status_file_yet(monkeypatch, logged_in, tmp_path):
    _use(monkeypatch, tmp_path / "missing.json")
    assert logged_in.get("/api/backups").json()["available"] is False


def test_apps_matched_to_folders_and_databases(monkeypatch, logged_in, partner_app, db, tmp_path):
    db.add(App(slug="praxis", name="Praxis", signing_secret="p" * 40))
    db.commit()
    _use(monkeypatch, _status(tmp_path))
    d = logged_in.get("/api/backups").json()
    assert d["available"] and not d["stale"] and d["backup"]["snapshot"] == "c450e89b"
    rows = {r["slug"]: r for r in d["apps"]}
    pn = rows["partner-network"]
    assert pn["in_backup"] and pn["state"] == "ok" and [x["name"] for x in pn["databases"]] == ["PartnerNetwork"]
    assert rows["praxis"]["state"] == "missing" and not rows["praxis"]["in_backup"]   # folder not in the backup
    assert [f["folder"] for f in d["other_folders"]] == ["app-store"]
    assert [x["name"] for x in d["other_databases"]] == ["postiz"]


def test_old_backup_or_failed_restore_is_a_warning(monkeypatch, logged_in, partner_app, tmp_path):
    _use(monkeypatch, _status(tmp_path, at=datetime.now(timezone.utc) - timedelta(days=2)))
    d = logged_in.get("/api/backups").json()
    assert d["stale"] and d["apps"][0]["state"] == "warning"
    _use(monkeypatch, _status(tmp_path, restore_ok=False))
    assert logged_in.get("/api/backups").json()["apps"][0]["state"] == "warning"


def test_admins_only(client):
    assert client.get("/api/backups").status_code == 401
