import pytest
from test_catalog_api import add_movie, client_with_test_db, make_movie

from app.accounts.models import User
from app.catalog.models import VerificationStatus
from app.main import app
from app.subtitles.timed_text import parse_timed_text, render_webvtt


def test_srt_conversion_preserves_unicode_and_escapes_non_caption_markup():
    srt = "1\r\n00:00:01,120 --> 00:00:02,250\r\n<i>வணக்கம்</i> & hello <extra>\r\n"
    cues = parse_timed_text(srt, "srt", duration_seconds=3)
    assert (cues[0].start_ms, cues[0].end_ms, cues[0].text) == (1120, 2250, "வணக்கம் & hello <extra>")
    webvtt = render_webvtt(cues)
    assert "00:00:01.120 --> 00:00:02.250" in webvtt
    assert "வணக்கம் &amp; hello &lt;extra&gt;" in webvtt
    assert parse_timed_text(webvtt, "vtt") == cues


@pytest.mark.parametrize("data", [
    "WEBVTT\n\n00:00:02.250 --> 00:00:01.120\nBackwards",
    "WEBVTT\n\n00:01:00.000 --> 00:01:01.000\nPast end",
    "WEBVTT\n\nSTYLE\nUnsupported stylesheet",
    "WEBVTT\n\n00:00:01.100 --> 00:00:02.500\nBad control\x00",
])
def test_invalid_caption_payloads(data):
    with pytest.raises(ValueError):
        parse_timed_text(data, "vtt", duration_seconds=10)


def test_caption_source_approval_and_movie_visibility_gate():
    client, factory = client_with_test_db()
    origin = {"Origin": "http://localhost:3000"}
    try:
        with client:
            registered = client.post("/api/v1/auth/register", headers=origin, json={
                "email": "caption-review@example.com", "password": "Caption test lantern 835!",
                "display_name": "Caption reviewer",
            }).json()
            with factory() as db:
                film = make_movie("Caption test film", VerificationStatus.VERIFIED)
                film.duration_seconds = 90
                add_movie(db, film)
                db.commit()
                movie_id = film.id
            endpoint = f"/api/v1/admin/movies/{movie_id}/subtitles"
            public = f"/api/v1/movies/{movie_id}/subtitles"
            subtitle = {
                "language_code": "ta", "label": "Tamil", "format": "srt",
                "text": "1\n00:00:02,000 --> 00:00:05,000\nவணக்கம்", "source_url": "https://example.com/subtitles",
                "license_type": "CC BY 4.0", "license_url": "https://creativecommons.org/licenses/by/4.0/",
                "rights_holder": "Subtitle test author", "attribution": "Synthetic subtitle fixture",
                "grants_distribution": True,
            }
            assert client.post(endpoint, headers=origin, json=subtitle).status_code == 403
            with factory() as db:
                db.get(User, registered["id"]).role_key = "administrator"
                db.commit()
            track = client.post(endpoint, headers=origin, json=subtitle)
            assert track.status_code == 201, track.text
            track_id = track.json()["id"]
            assert client.get(public).json() == []
            assert client.get(f"{public}/{track_id}.vtt").status_code == 404
            assert client.post(f"{endpoint}/{track_id}/review", headers=origin, json={
                "approved": True, "notes": "Checked the track license and text.",
            }).status_code == 200
            result = client.get(f"{public}/{track_id}.vtt")
            assert result.status_code == 200
            assert result.headers["content-type"].startswith("text/vtt")
            assert "வணக்கம்" in result.text
            assert client.get(public).json()[0]["license_type"] == "CC BY 4.0"
            assert client.post(f"/api/v1/admin/movies/{movie_id}/disable", headers=origin, json={
                "reason": "Withdrawn for catalog review",
            }).status_code == 200
            assert client.get(f"{public}/{track_id}.vtt").status_code == 404
    finally:
        app.dependency_overrides.clear()
        client.close()
