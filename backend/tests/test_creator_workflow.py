import os
import struct
import zlib
from pathlib import Path

from fastapi.testclient import TestClient
from test_catalog_api import client_with_test_db

from app.accounts.models import User
from app.core.config import get_settings
from app.creators.poster import SIGNATURE, chunk
from app.main import app
from app.media import worker

ORIGIN = {"Origin": "http://localhost:3000"}
PASSWORD = "Mountain lanterns travel 527!"
MOVIE = Path(__file__).resolve().parents[2] / "frontend" / "tests" / "fixtures" / "playback-smoke.mp4"


def register(client: TestClient, email: str) -> str:
    account = client.post("/api/v1/auth/register", headers=ORIGIN, json={
        "email": email, "password": PASSWORD, "display_name": "Studio tester",
    })
    assert account.status_code == 201, account.text
    return account.json()["id"]


def test_creator_workflow_requires_rights_technical_and_browser_review(tmp_path, monkeypatch):
    creator, factory = client_with_test_db()
    operator = TestClient(app)
    outsider = TestClient(app)
    monkeypatch.setattr(get_settings(), "media_storage_dir", str(tmp_path))
    monkeypatch.setattr(worker, "SessionLocal", factory)
    executable = os.environ.get("CINEVORA_TEST_FFPROBE")
    try:
        with creator, operator, outsider:
            creator_id = register(creator, "studio-tester@example.com")
            operator_id = register(operator, "studio-operator@example.com")
            register(outsider, "studio-outsider@example.com")
            assert creator.put("/api/v1/creators/profile", headers=ORIGIN,
                               json={"name": "Studio", "bio": "An independent film studio."}).status_code == 200
            assert creator.get("/api/v1/creators/submissions").status_code == 403
            with factory() as db:
                db.get(User, operator_id).role_key = "administrator"
                db.commit()
            assert operator.post(f"/api/v1/admin/creators/applications/{creator_id}", headers=ORIGIN,
                                 json={"action": "approve", "notes": "Confirmed the creator profile."}).status_code == 200
            draft = creator.post("/api/v1/creators/submissions", headers=ORIGIN, json={
                "title": "Synthetic playback fixture", "description": "A generated test pattern.",
                "release_year": 2026, "language_code": "en", "genres": ["Experimental"],
                "source_url": "https://example.com/film", "license_type": "CC BY 4.0",
                "license_url": "https://creativecommons.org/licenses/by/4.0/",
                "rights_holder": "Cinevora test", "attribution": "Test fixture",
                "rights_reference": "https://example.com/rights",
                "declaration": "Synthetic asset generated for this test.",
                "grants_distribution": True,
            })
            assert draft.status_code == 201, draft.text
            movie_id = draft.json()["id"]
            root = f"/api/v1/creators/submissions/{movie_id}"
            review = f"/api/v1/admin/creators/submissions/{movie_id}"
            assert outsider.post(f"{root}/withdraw", headers=ORIGIN).status_code == 404
            assert creator.post(f"{root}/submit", headers=ORIGIN).status_code == 409
            poster_headers = {**ORIGIN, "Content-Type": "image/png"}
            assert creator.put(f"{root}/poster", headers=poster_headers, content=b"corrupt").status_code == 422
            png = (SIGNATURE + chunk(b"IHDR", struct.pack(">IIBBBBB", 1, 1, 8, 2, 0, 0, 0))
                   + chunk(b"IDAT", zlib.compress(b"\x00\x2e\x55\xc4")) + chunk(b"IEND", b""))
            assert creator.put(f"{root}/poster", headers=poster_headers, content=png).json()["has_poster"]
            assert outsider.get(f"/api/v1/creators/posters/{movie_id}").status_code == 404
            upload_headers = {**ORIGIN, "Content-Type": "video/mp4"}
            assert creator.put(f"{root}/media", headers=upload_headers, content=b"x" * 128).status_code == 415
            upload = creator.put(f"{root}/media", headers=upload_headers, content=MOVIE.read_bytes())
            assert upload.status_code == 200 and upload.json()["has_video"], upload.text
            asset = next(tmp_path.glob("*.mp4")).stem
            assert outsider.get(f"/api/v1/media/{asset}").status_code == 404
            assert creator.put(f"{root}/media", headers=upload_headers, content=MOVIE.read_bytes()).status_code == 409
            assert creator.post(f"{root}/submit", headers=ORIGIN).json()["status"] == "submitted"
            assert operator.get(f"{review}/poster").content == png
            rights = {"action": "approve", "notes": "Reviewed the declared rights for the synthetic fixture."}
            assert creator.post(review, headers=ORIGIN, json=rights).status_code == 403
            decision = operator.post(review, headers=ORIGIN, json=rights)
            assert decision.status_code == 200 and decision.json()["processing_status"] == "queued", decision.text
            assert operator.get(f"{review}/preview").status_code == 404
            if executable:
                monkeypatch.setattr(get_settings(), "ffprobe_path", executable)
                assert worker.run_once()
                result = operator.get("/api/v1/admin/creators/submissions").json()[0]
                assert result["processing_status"] == "succeeded", result
                assert operator.get(f"{review}/preview", headers={"Range": "bytes=0-15"}).status_code == 206
                assert outsider.get(f"{review}/preview").status_code == 403
            assert operator.post(review, headers=ORIGIN, json={
                "action": "publish", "notes": "Attempt without browser evidence.",
            }).status_code == 409
            assert creator.get(f"/api/v1/movies/{movie_id}").status_code == 404
            assert creator.get(f"{root}/analytics").json() == {"viewing_records": 0, "completed_records": 0}
            assert creator.post(f"{root}/withdraw", headers=ORIGIN).json()["status"] == "withdrawn"
            assert operator.get(f"{review}/preview").status_code == 404
    finally:
        app.dependency_overrides.clear()
        creator.close()
        operator.close()
        outsider.close()
