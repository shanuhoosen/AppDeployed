import os

from app.models import App, User
from app.security import verify_password
from scripts import init_db


def test_admin_password_comes_from_file(db):
    path = os.environ["ADMIN_PASSWORD_FILE"]
    if os.path.exists(path):
        os.remove(path)
    assert init_db.main() == 1                       # no file: refuses, creates no admin
    assert db.query(User).count() == 0
    with open(path, "w") as f:
        f.write("short\n")
    assert init_db.main() == 1
    with open(path, "w") as f:
        f.write("a long admin password from the file\n")
    assert init_db.main() == 0
    admin = db.query(User).one()
    assert admin.email == "shanu@changecubed" and admin.role == "admin"
    assert verify_password("a long admin password from the file", admin.password_hash)
    assert db.query(App).filter_by(slug="feedback-hub").count() == 1
    assert init_db.main() == 0                       # runs again without duplicating anything
    assert db.query(User).count() == 1 and db.query(App).count() == 1


def test_no_admin_password_in_code():
    root = os.path.join(os.path.dirname(__file__), "..", "app")
    for dirpath, _, files in os.walk(root):
        for name in files:
            if name.endswith(".py"):
                text = open(os.path.join(dirpath, name), encoding="utf-8").read()
                assert "admin_password =" not in text.lower().replace("admin_password_file", "")


def test_sql_schema_matches_models():
    from scripts import make_schema
    assert make_schema.OUT.read_text() == make_schema.render(), "run: python -m scripts.make_schema"


def test_dashboard_panel_follows_a_new_address(db, monkeypatch):
    from app.config import get_settings
    path = os.environ["ADMIN_PASSWORD_FILE"]
    with open(path, "w") as f:
        f.write("a long admin password from the file\n")
    init_db.main()
    monkeypatch.setattr(get_settings(), "frontend_origin", "http://localhost:3041")
    init_db.main()
    hub = db.query(App).filter_by(slug="feedback-hub").one()
    db.refresh(hub)
    assert hub.allowed_origins.splitlines() == ["http://dash.test", "http://localhost:3041"]


def test_adds_columns_new_versions_need(db):
    from sqlalchemy import inspect, text

    from app.db import engine
    from scripts import init_db
    with engine.begin() as conn:
        conn.execute(text("ALTER TABLE apps DROP COLUMN install_dir"))
    assert "install_dir" not in {c["name"] for c in inspect(engine).get_columns("apps")}
    assert init_db.add_missing_columns() == ["apps.install_dir"]
    assert "install_dir" in {c["name"] for c in inspect(engine).get_columns("apps")}
    assert init_db.add_missing_columns() == []
