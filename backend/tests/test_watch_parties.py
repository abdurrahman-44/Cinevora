import pytest
from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect
from test_catalog_api import add_movie, client_with_test_db, make_movie

from app.catalog.models import VerificationStatus
from app.main import app
from app.parties import routes

ORIGIN = {"Origin": "http://localhost:3000"}


def join_account(client: TestClient, name: str) -> str:
    result = client.post("/api/v1/auth/register", headers=ORIGIN, json={
        "email": f"{name}@example.com", "password": "Playwright lantern 625! Solar", "display_name": name,
    })
    assert result.status_code == 201
    return client.get("/api/v1/profiles").json()[0]["id"]


def test_watch_party_membership_origin_playback_and_moderation(monkeypatch):
    host, factory = client_with_test_db()
    guest = TestClient(app)
    monkeypatch.setattr(routes, "SessionLocal", factory)
    try:
        with host, guest:
            host_profile = join_account(host, "host")
            guest_profile = join_account(guest, "guest")
            with factory() as db:
                film = make_movie("Watch party film", VerificationStatus.VERIFIED)
                film.duration_seconds = 90.0
                add_movie(db, film)
                db.commit()
                film_id = film.id
            create = host.post("/api/v1/parties", headers=ORIGIN, json={"profile_id": host_profile, "movie_id": film_id})
            assert create.status_code == 201, create.text
            root = f"/api/v1/parties/{create.json()['code']}"
            assert guest.get(root).status_code == 403
            assert guest.post(f"{root}/join", headers=ORIGIN, json={"profile_id": host_profile}).status_code == 404
            assert guest.post(f"{root}/join", headers=ORIGIN, json={"profile_id": guest_profile}).status_code == 200
            with pytest.raises(WebSocketDisconnect), host.websocket_connect(
                f"{root}/socket", headers={"Origin": "https://untrusted.example"},
            ):
                pytest.fail("Untrusted origin connected")
            with host.websocket_connect(f"{root}/socket", headers=ORIGIN) as first:
                assert first.receive_json()["host"] is True
                with guest.websocket_connect(f"{root}/socket", headers=ORIGIN) as second:
                    other = second.receive_json()
                    assert other["host"] is False
                    second.send_json({"type": "seek", "position": 30})
                    assert second.receive_json()["type"] == "error"
                    first.send_json({"type": "seek", "position": 40.5})
                    assert first.receive_json()["position"] == 40.5
                    second.send_json({"type": "chat", "text": "Good timing."})
                    assert second.receive_json()["chat"][0]["text"] == "Good timing."
                    first.send_json({"type": "mute", "member_id": other["member_id"]})
                    assert any(member["muted"] for member in first.receive_json()["members"])
                    second.send_json({"type": "chat", "text": "Moderated."})
                    assert second.receive_json()["type"] == "error"
                    first.send_json({"type": "kick", "member_id": other["member_id"]})
                    assert len(first.receive_json()["members"]) == 1
                    assert guest.post(f"{root}/join", headers=ORIGIN, json={"profile_id": guest_profile}).status_code == 403
                first.send_json({"type": "end"})
                with pytest.raises(WebSocketDisconnect):
                    first.receive_json()
            assert host.get(root).status_code == 404
    finally:
        app.dependency_overrides.clear()
        host.close()
        guest.close()
