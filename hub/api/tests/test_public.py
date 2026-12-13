import time
from unittest.mock import patch

from app import assistant
from app.models import Item, TokenUsage
from app.security import sign_user_token
from tests.conftest import ORIGIN

SECRET = "s" * 40


def headers(email="thandi@client.co.za", name="Thandi", secret=SECRET, app="partner-network", origin=ORIGIN):
    h = {"X-User-Token": sign_user_token(secret, app, email, name)}
    if origin:
        h["Origin"] = origin
    return h


def test_config_is_public_and_from_db(client, partner_app):
    r = client.get("/v1/apps/partner-network/config", headers={"Origin": ORIGIN})
    assert r.status_code == 200
    assert r.json()["suggested_questions"] == ["How do I approve a new sign-up?", "How does it all work?"]
    assert r.headers["access-control-allow-origin"] == ORIGIN


def test_preflight_only_for_listed_origins(client, partner_app):
    ok = client.options("/v1/apps/partner-network/feedback", headers={"Origin": ORIGIN})
    assert ok.status_code == 204 and ok.headers["access-control-allow-origin"] == ORIGIN
    assert client.options("/v1/apps/partner-network/feedback", headers={"Origin": "https://evil.example"}).status_code == 403


def test_feedback_stores_the_username(client, db, partner_app):
    r = client.post("/v1/apps/partner-network/feedback", headers=headers(),
                    json={"kind": "bug", "message": "The save button does nothing", "page": "/pipeline"})
    assert r.status_code == 201, r.text
    item = db.query(Item).one()
    assert (item.user_email, item.user_name, item.kind, item.status) == ("thandi@client.co.za", "Thandi", "bug", "new")
    mine = client.get("/v1/apps/partner-network/feedback/mine", headers=headers()).json()
    assert [m["message"] for m in mine] == ["The save button does nothing"]
    assert client.get("/v1/apps/partner-network/feedback/mine", headers=headers(email="other@x.co")).json() == []


def test_feedback_rejects_forged_or_expired_tokens(client, partner_app):
    body = {"kind": "bug", "message": "hello there"}
    assert client.post("/v1/apps/partner-network/feedback", json=body, headers={"Origin": ORIGIN}).status_code == 401
    assert client.post("/v1/apps/partner-network/feedback", json=body, headers=headers(secret="x" * 40)).status_code == 401
    assert client.post("/v1/apps/partner-network/feedback", json=body, headers=headers(app="other")).status_code == 401
    with patch("app.security.time.time", return_value=time.time() - 7200):
        old = sign_user_token(SECRET, "partner-network", "a@b.co")
    r = client.post("/v1/apps/partner-network/feedback", json=body, headers={"X-User-Token": old, "Origin": ORIGIN})
    assert r.status_code == 401


def test_feedback_from_unlisted_site_refused(client, partner_app):
    r = client.post("/v1/apps/partner-network/feedback", json={"kind": "bug", "message": "hello there"},
                    headers=headers(origin="https://evil.example"))
    assert r.status_code == 403


def test_ask_without_assistant_logs_the_question(client, db, partner_app):
    r = client.post("/v1/apps/partner-network/ask", headers=headers(),
                    json={"messages": [{"role": "user", "text": "How do I export to Excel?"}]})
    assert r.status_code == 200 and r.json()["logged"] is True
    item = db.query(Item).one()
    assert item.kind == "unanswered_ask" and item.message.startswith("How do I export to Excel?")
    assert item.user_email == "thandi@client.co.za"


def test_ask_answered_records_tokens(client, db, partner_app):
    reply = assistant.Reply(True, "Open Admin > Users and press Approve.", "claude-opus-5-5", 1200, 80)
    with patch.object(assistant, "enabled", return_value=True), patch.object(assistant, "ask", return_value=reply):
        r = client.post("/v1/apps/partner-network/ask", headers=headers(),
                        json={"messages": [{"role": "user", "text": "How do I approve a new sign-up?"}]})
    assert r.json() == {"answer": "Open Admin > Users and press Approve.", "logged": False, "item_id": None}
    assert db.query(Item).count() == 0
    u = db.query(TokenUsage).one()
    assert (u.input_tokens, u.output_tokens, u.user_email) == (1200, 80, "thandi@client.co.za")


def test_ask_not_in_guide_is_logged_as_bug(client, db, partner_app):
    reply = assistant.Reply(False, "I couldn't find that in the guide; I've passed it to the team.", "m", 10, 5)
    with patch.object(assistant, "enabled", return_value=True), patch.object(assistant, "ask", return_value=reply):
        r = client.post("/v1/apps/partner-network/ask", headers=headers(),
                        json={"messages": [{"role": "user", "text": "Why is my commission wrong?"}]})
    assert r.json()["logged"] is True
    assert db.query(Item).one().kind == "unanswered_ask"


def test_heartbeat_and_server_items_need_the_secret(client, db, partner_app):
    assert client.post("/v1/apps/partner-network/heartbeat", json={"version": "1.2"}).status_code == 401
    r = client.post("/v1/apps/partner-network/heartbeat", json={"version": "1.2"}, headers={"X-App-Secret": SECRET})
    assert r.status_code == 200
    db.refresh(partner_app)
    assert partner_app.version == "1.2" and partner_app.last_seen_at is not None
    r = client.post("/v1/apps/partner-network/items", headers={"X-App-Secret": SECRET},
                    json={"kind": "broken", "message": "Nightly import failed", "user_email": "Ops@Client.co.za"})
    assert r.status_code == 201
    assert db.query(Item).one().user_email == "ops@client.co.za"


def test_token_format_matches_widget_signer():
    """The same vector is checked in the widget repo's tests, so both signers stay compatible."""
    from app.models import App
    from app.security import verify_user_token
    a = App(slug="demo", signing_secret="test-secret-0123456789")
    payload = "eyJhcHAiOiJkZW1vIiwiZW1haWwiOiJhQGIuY28iLCJuYW1lIjoiQSIsImV4cCI6NDEwMjQ0NDgwMH0"
    import base64
    import hashlib
    import hmac
    sig = base64.urlsafe_b64encode(hmac.new(b"test-secret-0123456789", f"v1.{payload}".encode(), hashlib.sha256)
                                   .digest()).rstrip(b"=").decode()
    with patch("app.security.time.time", return_value=4102444800 - 60):
        u = verify_user_token(a, f"v1.{payload}.{sig}")
    assert (u.email, u.name) == ("a@b.co", "A")


def test_brand_footer_is_public_and_editable(client, logged_in):
    import datetime
    b = client.get("/v1/brand", headers={"Origin": "https://any-app.example"})
    assert b.headers["access-control-allow-origin"] == "*"
    d = b.json()
    assert d["copyright"] == f"© {datetime.datetime.now().year} Change³. All rights reserved."
    assert (d["email"], d["site_url"], d["store_url"]) == ("info@changecubed.co.za", "https://www.changecubed.co.za",
                                                          "https://apps.changecubed.co.za")
    assert client.get("/brand/logo-on-dark.svg").headers["content-type"] == "image/svg+xml"
    assert client.get("/brand/..%2Fapp%2Fconfig.py").status_code == 404
    logged_in.put("/api/settings", json={"values": {"footer_store_url": "https://store.changecubed.co.za"}})
    assert client.get("/v1/brand").json()["store_url"] == "https://store.changecubed.co.za"
