import os
import re
from email import message_from_bytes as _mfb, policy


from tests.conftest import ADMIN_PW


def test_unknown_email_says_invalid_username(client, admin):
    r = client.post("/api/auth/login", json={"email": "nobody@changecubed.co.za", "password": "x"})
    assert r.status_code == 401
    assert r.json()["detail"] == "invalid username"


def test_badly_formed_email_says_invalid_username(client, admin):
    for bad in ["not-an-email", "a@b@c", "", " @x"]:
        r = client.post("/api/auth/login", json={"email": bad, "password": "x"})
        assert r.json()["detail"] == "invalid username", bad


def test_check_email_endpoint(client, admin):
    assert client.post("/api/auth/check-email", json={"email": "SHANU@changecubed"}).status_code == 200
    r = client.post("/api/auth/check-email", json={"email": "who@changecubed.co.za"})
    assert r.status_code == 404 and r.json()["detail"] == "invalid username"


def test_wrong_password_then_lockout(client, admin):
    for _ in range(5):
        r = client.post("/api/auth/login", json={"email": "shanu@changecubed", "password": "wrong"})
        assert r.status_code == 401 and r.json()["detail"] == "Incorrect password."
    r = client.post("/api/auth/login", json={"email": "shanu@changecubed", "password": ADMIN_PW})
    assert r.status_code == 423


def test_login_me_logout(logged_in):
    assert logged_in.get("/api/auth/me").json()["role"] == "admin"
    logged_in.post("/api/auth/logout")
    assert logged_in.get("/api/auth/me").status_code == 401


def test_dashboard_needs_login(client):
    assert client.get("/api/overview").status_code == 401
    assert client.get("/api/items").status_code == 401


def test_forgot_and_reset_password(client, admin, outbox):
    r = client.post("/api/auth/forgot", json={"email": "nobody@x.co"})
    assert r.status_code == 404 and r.json()["detail"] == "invalid username"
    assert client.post("/api/auth/forgot", json={"email": "shanu@changecubed"}).status_code == 200
    [f] = os.listdir(outbox)
    body = message_from_bytes(open(os.path.join(outbox, f), "rb").read()).get_body(("plain",)).get_content()
    token = re.search(r"reset\?token=([\w-]+)", body).group(1)
    assert "info@changecubed.co.za" in body
    assert client.post("/api/auth/reset", json={"token": token, "password": "a brand new password"}).status_code == 200
    assert client.post("/api/auth/reset", json={"token": token, "password": "another new password"}).status_code == 400
    r = client.post("/api/auth/login", json={"email": "shanu@changecubed", "password": "a brand new password"})
    assert r.status_code == 200


def test_cross_site_change_refused(logged_in):
    r = logged_in.put("/api/settings", json={"values": {"token_markup": "20"}}, headers={"Origin": "https://evil.example"})
    assert r.status_code == 403
    r = logged_in.put("/api/settings", json={"values": {"token_markup": "20"}}, headers={"Origin": "http://dash.test"})
    assert r.status_code == 200


def message_from_bytes(b):
    return _mfb(b, policy=policy.default)
