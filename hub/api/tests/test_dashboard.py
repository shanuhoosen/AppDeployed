import os
from email import message_from_bytes as _mfb, policy


from app.models import Item, TokenUsage


def add_item(db, app, **kw):
    i = Item(app_id=app.id, kind=kw.get("kind", "bug"), message=kw.get("message", "Broken save"),
             user_email=kw.get("email", "thandi@client.co.za"), user_name="Thandi", status=kw.get("status", "new"))
    db.add(i)
    db.commit()
    return i


def test_overview_counts_and_billable_tokens(logged_in, db, partner_app):
    add_item(db, partner_app)
    add_item(db, partner_app, kind="unanswered_ask")
    add_item(db, partner_app, status="closed")
    db.add(TokenUsage(app_id=partner_app.id, user_email="a@b.co", model="m", input_tokens=900, output_tokens=100))
    db.commit()
    data = logged_in.get("/api/overview").json()
    [row] = data["apps"]
    assert (row["open"], row["closed"], row["unanswered_asks"]) == (2, 1, 1)
    assert row["tokens_30d"] == 1000 and row["billable_tokens_30d"] == 16000   # default markup 16x
    assert data["token_markup"] == 16


def test_markup_is_a_setting_not_code(logged_in, db, partner_app):
    db.add(TokenUsage(app_id=partner_app.id, user_email="a@b.co", model="m", input_tokens=100, output_tokens=0))
    db.commit()
    logged_in.put("/api/settings", json={"values": {"token_markup": "10"}})
    assert logged_in.get("/api/overview").json()["apps"][0]["billable_tokens_30d"] == 1000
    assert logged_in.put("/api/settings", json={"values": {"token_markup": "lots"}}).status_code == 422


def test_filter_items(logged_in, db, partner_app):
    add_item(db, partner_app, message="Export fails")
    add_item(db, partner_app, message="Nice work", kind="feedback", status="closed")
    assert len(logged_in.get("/api/items?status=open").json()) == 1
    assert logged_in.get("/api/items?q=export").json()[0]["user_email"] == "thandi@client.co.za"
    assert len(logged_in.get("/api/items?app=partner-network").json()) == 2


def test_closing_emails_the_person_once(logged_in, db, partner_app, outbox):
    i = add_item(db, partner_app, message="The save button does nothing")
    r = logged_in.patch(f"/api/items/{i.id}", json={"status": "in_progress"})
    assert r.json()["status"] == "in_progress" and os.listdir(outbox) == []
    r = logged_in.patch(f"/api/items/{i.id}", json={"status": "closed", "reply": "Fixed in version 1.3."})
    assert r.json()["status"] == "closed"
    [f] = os.listdir(outbox)
    msg = message_from_bytes(open(os.path.join(outbox, f), "rb").read())
    assert msg["To"] == "thandi@client.co.za"
    assert msg["Subject"] == "Update on your feedback for Partner Network"
    assert "Fixed in version 1.3." in msg.get_body(("plain",)).get_content()
    db.refresh(i)
    assert i.notified_at is not None and i.closed_at is not None
    logged_in.patch(f"/api/items/{i.id}", json={"reply": "Typo fixed"})
    assert len(os.listdir(outbox)) == 1


def test_register_app_shows_secret_once(logged_in):
    r = logged_in.post("/api/apps", json={"slug": "lms", "name": "LMS", "allowed_origins": "https://lms.changecubed.co.za"})
    assert r.status_code == 201 and len(r.json()["signing_secret"]) > 30
    assert "signing_secret" not in logged_in.get("/api/apps").json()[0]
    assert logged_in.post("/api/apps", json={"slug": "lms", "name": "LMS again"}).status_code == 409
    assert logged_in.post("/api/apps", json={"slug": "Bad Slug!", "name": "x"}).status_code == 422


def test_staff_cannot_change_registry_or_users(client, db, partner_app):
    from app.models import User
    from app.security import hash_password
    db.add(User(email="staff@changecubed.co.za", full_name="Staff", role="staff", password_hash=hash_password("staff password 1")))
    db.commit()
    client.post("/api/auth/login", json={"email": "staff@changecubed.co.za", "password": "staff password 1"})
    assert client.get("/api/overview").status_code == 200
    assert client.post("/api/apps", json={"slug": "x-app", "name": "X"}).status_code == 403
    assert client.get("/api/users").status_code == 403


def test_invite_user_sends_set_password_link(logged_in, outbox):
    r = logged_in.post("/api/users", json={"email": "dev@changecubed.co.za", "full_name": "Dev Person"})
    assert r.status_code == 201
    assert len(os.listdir(outbox)) == 1
    assert logged_in.post("/api/users", json={"email": "dev@changecubed.co.za", "full_name": "Dup"}).status_code == 409


def test_cannot_remove_own_admin(logged_in, admin):
    assert logged_in.patch(f"/api/users/{admin.id}", json={"active": False}).status_code == 400


def test_widget_token_for_dashboard_itself(logged_in, db):
    from app.models import App
    db.add(App(slug="feedback-hub", name="Feedback dashboard", allowed_origins="http://dash.test", signing_secret="h" * 40))
    db.commit()
    token = logged_in.get("/api/auth/widget-token").json()["token"]
    r = logged_in.post("/v1/apps/feedback-hub/feedback", json={"kind": "idea", "message": "Add a CSV export"},
                       headers={"X-User-Token": token, "Origin": "http://dash.test"})
    assert r.status_code == 201


def message_from_bytes(b):
    return _mfb(b, policy=policy.default)
