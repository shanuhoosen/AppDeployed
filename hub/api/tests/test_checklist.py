from app.models import ChecklistItem
from scripts.guidelines import GUIDELINES


def seed(db, n=3):
    for i in range(1, n + 1):
        db.add(ChecklistItem(number=i, title=f"Guideline {i}", description=""))
    db.commit()


def test_matrix_and_progress(logged_in, db, partner_app):
    seed(db)
    data = logged_in.get("/api/checklist").json()
    assert [i["number"] for i in data["items"]] == [1, 2, 3]
    [app] = data["apps"]
    assert (app["passed"], app["total"], app["complete"]) == (0, 3, False)
    ids = [i["id"] for i in data["items"]]
    assert logged_in.put(f"/api/checklist/apps/{partner_app.id}/items/{ids[0]}", json={"status": "pass"}).status_code == 200
    logged_in.put(f"/api/checklist/apps/{partner_app.id}/items/{ids[1]}", json={"status": "na", "note": "No AI in this app"})
    r = logged_in.put(f"/api/checklist/apps/{partner_app.id}/items/{ids[2]}", json={"status": "fail", "note": "No CI yet"})
    assert r.json()["checked_by"] == "Shanu"
    app = logged_in.get("/api/checklist").json()["apps"][0]
    assert (app["passed"], app["failed"], app["total"]) == (1, 1, 2)
    assert app["checks"][str(ids[1])]["note"] == "No AI in this app"
    logged_in.put(f"/api/checklist/apps/{partner_app.id}/items/{ids[2]}", json={"status": "pass"})
    assert logged_in.get("/api/checklist").json()["apps"][0]["complete"] is True
    assert logged_in.get("/api/overview").json()["apps"][0]["checklist"]["passed"] == 2


def test_production_flag_and_filter(logged_in, db, partner_app):
    seed(db, 1)
    assert logged_in.get("/api/checklist?production_only=true").json()["apps"] == []
    r = logged_in.patch(f"/api/apps/{partner_app.id}", json={"in_production": True})
    assert r.json()["in_production"] is True and r.json()["production_at"] is not None
    assert len(logged_in.get("/api/checklist?production_only=true").json()["apps"]) == 1


def test_guidelines_grow_from_dashboard(logged_in, db, partner_app):
    seed(db, 2)
    r = logged_in.post("/api/checklist/items", json={"title": "Backups tested", "description": "Restore works"})
    assert r.status_code == 201 and r.json()["number"] == 3
    logged_in.patch(f"/api/checklist/items/{r.json()['id']}", json={"active": False})
    assert len(logged_in.get("/api/checklist").json()["items"]) == 2
    assert len(logged_in.get("/api/checklist?include_inactive=true").json()["items"]) == 3


def test_staff_can_view_not_change(client, db, partner_app):
    from app.models import User
    from app.security import hash_password
    seed(db, 1)
    db.add(User(email="staff@changecubed.co.za", full_name="Staff", role="staff", password_hash=hash_password("staff password 1")))
    db.commit()
    client.post("/api/auth/login", json={"email": "staff@changecubed.co.za", "password": "staff password 1"})
    data = client.get("/api/checklist").json()
    assert client.put(f"/api/checklist/apps/{partner_app.id}/items/{data['items'][0]['id']}",
                      json={"status": "pass"}).status_code == 403


def test_init_db_loads_the_guidelines_once_and_adds_new_ones(db):
    import os
    from scripts import init_db
    with open(os.environ["ADMIN_PASSWORD_FILE"], "w") as f:
        f.write("a long admin password from the file\n")
    init_db.main()
    init_db.main()
    assert db.query(ChecklistItem).count() == len(GUIDELINES) == 22
    last = db.query(ChecklistItem).filter_by(title="Light and dark mode").one()
    db.delete(last)
    db.commit()
    db.add(ChecklistItem(number=20, title="Something Shanu added", description=""))
    db.commit()
    init_db.main()                                   # an install from before guideline 17 gets it as number 18
    assert db.query(ChecklistItem).filter_by(title="Light and dark mode").one().number == 23


def test_record_checks_from_file(db, tmp_path):
    import json
    import os
    from pathlib import Path

    from app.models import App, AppCheck
    from scripts import init_db, record_checks
    with open(os.environ["ADMIN_PASSWORD_FILE"], "w") as f:
        f.write("a long admin password from the file\n")
    init_db.main()
    src = Path(__file__).resolve().parents[2] / "checklist" / "feedback-hub.json"
    assert record_checks.main(str(src)) == 0                      # every title in the file matches a guideline
    hub = db.query(App).filter_by(slug="feedback-hub").one()
    checks = db.query(AppCheck).filter_by(app_id=hub.id).all()
    assert len(checks) == 20 and {c.status for c in checks} <= {"pass", "fail", "na"}
    bad = tmp_path / "bad.json"
    bad.write_text(json.dumps({"app": "feedback-hub", "results": {"No such guideline": ["pass", "x"]}}))
    assert record_checks.main(str(bad)) == 1
