from dataclasses import replace
from datetime import timedelta
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from app import manage
from app.auth_middleware import COOKIE
from app.config import Settings
from app.database import AuthSession, User, utcnow
from app.main import create_app
from app.services import auth


@pytest.fixture
def secured(settings):
    app = create_app(replace(settings, auth_enabled=True, auth_session_hours=2))
    with TestClient(app) as client:
        client.headers["X-Tide-CSRF"] = client.get("/api/session").json()["csrf_token"]
        with app.state.sessions.begin() as db:
            db.add(User(username="keeper", password_hash=auth.hash_password("蝦池密碼")))
        yield client


def login(client, name="keeper", password="蝦池密碼"):
    return client.post("/api/auth/login", json={"username": name, "password": password})


def test_default_mode(client):
    assert not client.get("/api/session").json()["auth_enabled"]
    assert client.get("/api/jobs").status_code == 200
    assert client.get("/api/auth/me").status_code == 404
    assert "access-control-allow-credentials" not in client.get(
        "/api/jobs", headers={"Origin": "http://localhost:3000"}).headers


@pytest.mark.parametrize("method,path", [
    ("GET", "/api/jobs"), ("POST", "/api/jobs"), ("GET", "/api/overview"),
    ("GET", "/api/assistant/capabilities?demo=1"), ("GET", "/api/auth/me"), ("POST", "/api/auth/logout"),
    ("GET", "/api/jobs/00000000-0000-0000-0000-000000000001/video"),
    ("HEAD", "/api/jobs/00000000-0000-0000-0000-000000000001/thumbnail"),
    ("GET", "/api/jobs/00000000-0000-0000-0000-000000000001/artifacts/tracks"),
])
def test_session_required(secured, method, path):
    response = secured.request(method, path)
    assert response.status_code == 401
    if method != "HEAD":
        assert "登入" in response.json()["detail"]


def test_cookie_lifecycle_csrf_and_cors(secured):
    assert secured.get("/api/health").json()["database"] == "connected"
    assert secured.get("/api/session").json()["auth_enabled"]
    assert secured.get("/api/session").json()["user"] is None
    origin = {"Origin": "http://localhost:3000"}
    response = secured.get("/api/auth/me", headers=origin)
    assert response.headers["access-control-allow-credentials"] == "true"
    assert response.headers["access-control-allow-origin"] == origin["Origin"]
    assert secured.options("/api/auth/login", headers={**origin, "Access-Control-Request-Method": "POST",
                           "Access-Control-Request-Headers": "x-tide-csrf,content-type"}).status_code == 200
    csrf = secured.headers.pop("X-Tide-CSRF")
    assert login(secured).status_code == 403
    secured.headers["X-Tide-CSRF"] = csrf
    response = login(secured)
    assert response.json() == {"username": "keeper"}
    cookie = response.headers["set-cookie"]
    assert all(flag in cookie for flag in ("HttpOnly", "SameSite=lax", "Max-Age=7200", "Path=/api"))
    assert "Secure" not in cookie
    token = secured.cookies[COOKIE]
    with secured.app.state.sessions.begin() as db:
        session = db.scalars(select(AuthSession)).one()
        assert session.token_hash == auth.token_hash(token) and token != session.token_hash
        old_seen = utcnow() - timedelta(minutes=55)
        session.last_seen_at = old_seen
        session.expires_at = utcnow() + timedelta(minutes=1)
    me = secured.get("/api/auth/me")
    assert me.json() == {"username": "keeper"} and "Max-Age=7200" in me.headers["set-cookie"]
    with secured.app.state.sessions() as db:
        session = db.get(AuthSession, auth.token_hash(token))
        assert session.expires_at.replace(tzinfo=old_seen.tzinfo) > utcnow() + timedelta(minutes=119)
        assert session.last_seen_at.replace(tzinfo=old_seen.tzinfo) > old_seen
    assert secured.get("/api/session").json()["user"] == me.json()
    assert secured.post("/api/auth/logout").status_code == 204
    assert COOKIE not in secured.cookies
    assert secured.get("/api/auth/me", headers={"Cookie": f"{COOKIE}={token}"}).status_code == 401


@pytest.mark.parametrize("changed", ["expired", "disabled"])
def test_invalidated_session(secured, changed):
    assert login(secured).status_code == 200
    with secured.app.state.sessions.begin() as db:
        if changed == "expired":
            db.scalars(select(AuthSession)).one().expires_at = utcnow() - timedelta(seconds=1)
        else:
            db.scalars(select(User)).one().disabled = True
    assert secured.get("/api/jobs").status_code == 401
    if changed == "disabled":
        assert login(secured).status_code == 401


def test_bad_password_and_unknown_user_both_hash(secured):
    with patch.object(auth, "_derive", wraps=auth._derive) as derive:
        missing = login(secured, "missing")
        incorrect = login(secured, password="wrong")
        assert missing.status_code == incorrect.status_code == 401
        assert missing.json() == incorrect.json()
        assert derive.call_count == 2


def test_backoff_by_username_and_address(secured, monkeypatch):
    clock = [5000]
    monkeypatch.setattr(auth, "monotonic", lambda: clock[0])
    for _ in range(3):
        assert login(secured, password="wrong").status_code == 401
    blocked = login(secured)
    assert blocked.status_code == 429 and blocked.headers["retry-after"] == "1"
    assert secured.app.state.login_throttle.reserve(("keeper", "another-ip")) == 0
    assert login(secured, "someone-else").status_code == 401
    clock[0] += 1
    assert login(secured, password="wrong").status_code == 401
    assert login(secured).headers["retry-after"] == "2"
    clock[0] += 2
    assert login(secured).status_code == 200


def test_secure_cookie_setting(settings):
    app = create_app(replace(settings, auth_enabled=True, auth_cookie_secure=True))
    with TestClient(app, base_url="https://testserver") as client:
        client.headers["X-Tide-CSRF"] = client.get("/api/session").json()["csrf_token"]
        with app.state.sessions.begin() as db:
            db.add(User(username="keeper", password_hash=auth.hash_password("蝦池密碼")))
        assert "Secure" in login(client).headers["set-cookie"]
        assert client.get("/api/auth/me").status_code == 200


def test_manage_accounts(secured, settings, monkeypatch, capsys):
    monkeypatch.setattr(Settings, "from_env", lambda: settings)
    monkeypatch.setattr(manage, "getpass", lambda _: "new-password")
    manage.main(["create-user", "new"])
    with secured.app.state.sessions() as db:
        user = db.scalar(select(User).where(User.username == "new"))
        assert user.password_hash.startswith("scrypt$v1$") and "new-password" not in user.password_hash
        assert user.password_hash != auth.hash_password("new-password")
    assert login(secured, "new", "new-password").status_code == 200
    monkeypatch.setattr(manage, "getpass", lambda _: "changed-password")
    manage.main(["set-password", "new"])
    assert secured.get("/api/auth/me").status_code == 401
    assert login(secured, "new", "new-password").status_code == 401
    assert login(secured, "new", "changed-password").status_code == 200
    manage.main(["disable-user", "new"])
    assert secured.get("/api/auth/me").status_code == 401
    assert login(secured, "new", "changed-password").status_code == 401
    manage.main(["list-users"])
    listing = capsys.readouterr().out
    assert "new\t已停用" in listing and "keeper\t啟用" in listing and "password" not in listing
