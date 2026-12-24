import os
import tempfile

_tmp = tempfile.mkdtemp()
os.environ.update({
    "DATABASE_URL": "sqlite://", "APP_ENV": "test", "COOKIE_SECURE": "false",
    "FRONTEND_ORIGIN": "http://dash.test", "OUTBOX_DIR": os.path.join(_tmp, "outbox"),
    "ADMIN_EMAIL": "shanu@changecubed", "ADMIN_PASSWORD_FILE": os.path.join(_tmp, "admin_password"),
    "ASSISTANT_API_KEY": "", "SMTP_HOST": "", "MONITOR_INTERVAL_SECONDS": "0",
})

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app.db import Base, SessionLocal, engine  # noqa: E402
from app.main import app  # noqa: E402
from app.models import App, User  # noqa: E402
from app.security import hash_password, limiter  # noqa: E402

ADMIN_PW = "correct horse battery staple"
ORIGIN = "https://partners.example.com"


@pytest.fixture(autouse=True)
def fresh_db():
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    limiter.reset()
    yield


@pytest.fixture
def db():
    with SessionLocal() as s:
        yield s


@pytest.fixture
def client():
    return TestClient(app, base_url="http://dash.test")


@pytest.fixture
def admin(db):
    u = User(email="shanu@changecubed", full_name="Shanu", role="admin", password_hash=hash_password(ADMIN_PW))
    db.add(u)
    db.commit()
    return u


@pytest.fixture
def logged_in(client, admin):
    r = client.post("/api/auth/login", json={"email": "shanu@changecubed", "password": ADMIN_PW})
    assert r.status_code == 200, r.text
    return client


@pytest.fixture
def partner_app(db):
    a = App(slug="partner-network", name="Partner Network", allowed_origins=ORIGIN + "\n", signing_secret="s" * 40,
            help_guide="To approve a sign-up, open Admin > Users and press Approve.",
            suggested_questions="How do I approve a new sign-up?\n\nHow does it all work?")
    db.add(a)
    db.commit()
    return a


@pytest.fixture
def outbox():
    path = os.environ["OUTBOX_DIR"]
    os.makedirs(path, exist_ok=True)
    for f in os.listdir(path):
        os.remove(os.path.join(path, f))
    return path
