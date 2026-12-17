import pytest

from app.catalog.providers.blender import (
    PROJECTS,
    BlenderProviderError,
    expected_file,
    normalize_blender_response,
)

VIDEO_ID = "6402b77c-b61f-4a06-96ca-c8420a2becf4"


def payload():
    return {
        "uuid": VIDEO_ID,
        "name": "Big Buck Bunny 60fps 4K - Official Blender Foundation Short Film",
        "description": "A short film from Blender Institute.\nMore information.",
        "account": {"name": "blender", "host": "video.blender.org"},
        "channel": {"name": "blender_open_movies"},
        "privacy": {"id": 1}, "isLocal": True,
        "files": [{"resolution": {"id": 480}, "fileUrl":
                   f"https://video.blender.org/object-storage/web_videos/{VIDEO_ID}-480.mp4"}],
    }


def test_blender_source_is_a_review_candidate_with_provenance():
    candidate = normalize_blender_response(VIDEO_ID, payload())
    assert candidate.title == "Big Buck Bunny"
    assert candidate.license_type == "CC BY 3.0"
    assert candidate.rights_holder == "Blender Foundation"
    assert candidate.source_provider == "blender_open_movies"
    assert candidate.playback_url.endswith("-480.mp4")
    assert candidate.poster_url == "/artwork/big-buck-bunny-90s.webp"


@pytest.mark.parametrize("field,value", [
    ("uuid", "other"), ("account", {"name": "imposter", "host": "video.blender.org"}),
    ("privacy", {"id": 2}), ("isLocal", False),
    ("files", [{"resolution": {"id": 480}, "fileUrl": "https://evil.invalid/video.mp4"}]),
])
def test_blender_rejects_mismatched_sources(field, value):
    data = payload()
    data[field] = value
    with pytest.raises(BlenderProviderError):
        normalize_blender_response(VIDEO_ID, data)


def test_blender_rejects_unreviewed_projects():
    with pytest.raises(BlenderProviderError, match="individually reviewed"):
        normalize_blender_response("unknown", payload())


def test_blender_rendition_has_an_individually_curated_file_identifier():
    video_id = "bd0084a5-1d26-4816-ab5e-1bad9e2fb990"
    data = payload()
    data["uuid"], data["name"] = video_id, PROJECTS[video_id].video_name
    data["files"][0]["fileUrl"] = expected_file(video_id, 480)
    film = normalize_blender_response(video_id, data)
    assert film.license_type == "CC BY 4.0"
    assert film.playback_url.endswith("1be4c93c-1fd2-498d-adc7-50126823033e-480.mp4")
    data["files"][0]["fileUrl"] = expected_file(VIDEO_ID, 480)
    with pytest.raises(BlenderProviderError, match="unexpected playback URL"):
        normalize_blender_response(video_id, data)
