from collections.abc import Iterator
from datetime import timedelta
from pathlib import Path

import pytest
from alembic.config import Config
from fastapi import HTTPException
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event, func, select
from sqlalchemy.orm import Session, sessionmaker

from alembic import command
from app.accounts.models import AuthAttempt, ResetToken, User, UserSession, ViewerProfile, utcnow
from app.accounts.security import Principal, digest, require_permission
from app.db import get_db
from app.main import app

ORIGIN = {"Origin": "http://localhost:3000"}
PASSWORD = "Violet lanterns drift 427!"


@pytest.fixture
def accounts(tmp_path: Path, monkeypatch) -> Iterator[tuple[TestClient, sessionmaker[Session]]]:
    url = f"sqlite:///{(tmp_path / 'accounts.db').as_posix()}"
    config = Config(str(Path(__file__).parents[1] / "alembic.ini"))
    config.set_main_option("sqlalchemy.url", url)
    command.upgrade(config, "head")
    engine = create_engine(url, connect_args={"check_same_thread": False})

    @event.listens_for(engine, "connect")
    def foreign_keys(connection, _record):
        connection.execute("PRAGMA foreign_keys=ON")

    factory = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)

    def override():
        with factory() as db:
            yield db

    monkeypatch.setitem(app.dependency_overrides, get_db, override)
    with TestClient(app) as client:
        yield client, factory
    engine.dispose()


def register(client: TestClient, email: str = "viewer@example.com") -> dict:
    response = client.post(
        "/api/v1/auth/register",
        headers=ORIGIN,
        json={
            "email": email,
            "password": PASSWORD,
            "display_name": "Viewer",
        },
    )
    assert response.status_code == 201, response.text
    return response.json()


def test_registration_login_csrf_and_permissions(accounts):
    client, factory = accounts
    assert (
        client.post(
            "/api/v1/auth/register",
            json={
                "email": "viewer@example.com",
                "password": PASSWORD,
                "display_name": "Viewer",
            },
        ).status_code
        == 403
    )
    user = register(client, "Viewer@example.com")
    assert user["email"] == "viewer@example.com" and user["role"] == "viewer"
    assert user["permissions"] == ["library:use"]
    assert client.get("/api/v1/auth/me").headers["cache-control"] == "no-store"
    assert client.post("/api/v1/auth/logout", headers=ORIGIN).status_code == 200
    assert client.get("/api/v1/auth/me").status_code == 401
    assert (
        client.post(
            "/api/v1/auth/login",
            headers=ORIGIN,
            json={
                "email": user["email"],
                "password": "wrong",
            },
        ).status_code
        == 401
    )
    response = client.post(
        "/api/v1/auth/login",
        headers=ORIGIN,
        json={
            "email": user["email"],
            "password": PASSWORD,
        },
    )
    assert response.status_code == 200
    assert all(
        "HttpOnly" in cookie and "SameSite=lax" in cookie
        for cookie in response.headers.get_list("set-cookie")
    )
    with factory() as db:
        stored = db.get(User, user["id"])
        assert stored and stored.password_hash.startswith("$argon2id$")
        session = db.scalar(
            select(UserSession).where(
                UserSession.user_id == user["id"], UserSession.revoked_at.is_(None)
            )
        )
        assert session
        principal = Principal(stored, session)
        assert require_permission("library:use")(principal) == principal
        with pytest.raises(HTTPException) as exc:
            require_permission("catalog:manage")(principal)
        assert exc.value.status_code == 403


def test_refresh_rotates_and_reuse_revokes_session(accounts):
    client, _ = accounts
    register(client)
    old = client.cookies.get("cinevora_refresh")
    assert old
    assert client.post("/api/v1/auth/refresh", headers=ORIGIN).status_code == 200
    assert client.cookies.get("cinevora_refresh") != old
    replay = client.post(
        "/api/v1/auth/refresh", headers={**ORIGIN, "Cookie": f"cinevora_refresh={old}"}
    )
    assert replay.status_code == 401
    assert client.get("/api/v1/auth/me").status_code == 401


def test_profiles_are_owned_and_pin_protected(accounts):
    client, _ = accounts
    register(client)
    data = {
        "display_name": "Family",
        "avatar": "comet",
        "languages": ["English"],
        "genres": ["Animation"],
        "age_limit": "all",
        "pin": "2468",
        "account_password": PASSWORD,
    }
    response = client.post("/api/v1/profiles", headers=ORIGIN, json=data)
    assert response.status_code == 201, response.text
    profile = response.json()
    assert profile["has_pin"] and "pin_hash" not in profile
    path = f"/api/v1/profiles/{profile['id']}"
    assert client.get(path).status_code == 403
    assert client.post(path + "/unlock", headers=ORIGIN, json={"pin": "1111"}).status_code == 403
    assert client.post(path + "/unlock", headers=ORIGIN, json={"pin": "2468"}).status_code == 200
    assert client.get(path).json()["age_limit"] == "all"
    assert (
        client.put(path, headers=ORIGIN, json={**data, "account_password": "incorrect"}).status_code
        == 403
    )
    assert client.put(path, headers=ORIGIN, json={**data, "pin": "9876"}).status_code == 200
    assert client.get(path).status_code == 403
    client.post("/api/v1/auth/logout", headers=ORIGIN)
    register(client, "other@example.com")
    assert client.get(path).status_code == 404
    assert (
        client.request("DELETE", path, headers=ORIGIN, json={"password": PASSWORD}).status_code
        == 404
    )


def test_reset_is_single_use_and_revokes_sessions(accounts):
    client, factory = accounts
    user = register(client)
    token = "reset-test-token-" + "x" * 32
    with factory() as db:
        db.add(
            ResetToken(
                token_hash=digest(token),
                user_id=user["id"],
                expires_at=utcnow() + timedelta(minutes=30),
            )
        )
        db.commit()
    payload = {"token": token, "password": "A different forest path 789!"}
    assert (
        client.post("/api/v1/auth/password-reset/confirm", headers=ORIGIN, json=payload).status_code
        == 200
    )
    assert (
        client.post("/api/v1/auth/password-reset/confirm", headers=ORIGIN, json=payload).status_code
        == 400
    )
    assert client.get("/api/v1/auth/me").status_code == 401
    assert (
        client.post(
            "/api/v1/auth/login",
            headers=ORIGIN,
            json={"email": user["email"], "password": payload["password"]},
        ).status_code
        == 200
    )


def test_sessions_account_deletion_and_throttling(accounts):
    client, factory = accounts
    user = register(client)
    sessions = client.get("/api/v1/auth/sessions").json()
    assert len(sessions) == 1 and sessions[0]["current"]
    assert (
        client.post(
            "/api/v1/auth/delete-account", headers=ORIGIN, json={"password": PASSWORD}
        ).status_code
        == 200
    )
    with factory() as db:
        assert db.get(User, user["id"]) is None
        assert db.scalar(select(func.count()).select_from(ViewerProfile)) == 0
        assert db.scalar(select(func.count()).select_from(UserSession)) == 0
        for _ in range(10):
            db.add(
                AuthAttempt(
                    action="login",
                    subject_hash=digest("limited@example.com"),
                    address_hash=digest("test-address"),
                )
            )
        db.commit()
    assert (
        client.post(
            "/api/v1/auth/login",
            headers=ORIGIN,
            json={
                "email": "limited@example.com",
                "password": PASSWORD,
            },
        ).status_code
        == 429
    )
