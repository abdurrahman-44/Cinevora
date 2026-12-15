"""Blender's official video channel, restricted to individually reviewed projects.

The PeerTube API does not always include a license version. The curated entry
links to the project's published license; imports still require rights review.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from urllib.error import URLError
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener

from app.catalog.providers.base import MovieCandidate

API = "https://video.blender.org/api/v1/videos/"
MAX_RESPONSE_BYTES = 2_000_000


class BlenderProviderError(ValueError):
    """The video cannot be normalized with the required provenance."""


@dataclass(frozen=True)
class Project:
    title: str
    video_name: str
    year: int
    license_url: str
    rights_holder: str
    attribution: str
    rights_reference: str
    description: str
    poster_url: str | None = None


# Curated from the project license page and the official channel. Add new entries
# only after reviewing each project's own license and attribution requirements.
PROJECTS = {
    "6402b77c-b61f-4a06-96ca-c8420a2becf4": Project(
        title="Big Buck Bunny",
        video_name="Big Buck Bunny 60fps 4K - Official Blender Foundation Short Film",
        year=2008,
        license_url="https://creativecommons.org/licenses/by/3.0/",
        rights_holder="Blender Foundation",
        attribution="© copyright 2008, Blender Foundation / www.bigbuckbunny.org",
        rights_reference="https://peach.blender.org/about/",
        description="A gentle giant rabbit faces three mischievous rodents who disrupt his peaceful day.",
        poster_url="/artwork/big-buck-bunny-90s.webp",
    ),
}


class _NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        raise BlenderProviderError("Blender metadata redirects are not followed")


def normalize_blender_response(video_id: str, payload: dict, resolution: int = 480) -> MovieCandidate:
    project = PROJECTS.get(video_id)
    if project is None:
        raise BlenderProviderError("This Blender project has not been individually reviewed")
    account = payload.get("account") or {}
    channel = payload.get("channel") or {}
    privacy = payload.get("privacy") or {}
    if (
        payload.get("uuid") != video_id or payload.get("name") != project.video_name
        or account.get("name") != "blender" or account.get("host") != "video.blender.org"
        or channel.get("name") != "blender_open_movies" or privacy.get("id") != 1
        or payload.get("isLocal") is not True
    ):
        raise BlenderProviderError("Video does not match the reviewed official Blender source")
    files = payload.get("files")
    if not isinstance(files, list):
        raise BlenderProviderError("Blender video has no direct files")
    selected = next((item for item in files if isinstance(item, dict)
                     and isinstance(item.get("resolution"), dict)
                     and item["resolution"].get("id") == resolution), None)
    if not selected or not isinstance(selected.get("fileUrl"), str):
        raise BlenderProviderError("Requested Blender resolution is unavailable")
    playback_url = selected["fileUrl"]
    expected = f"https://video.blender.org/object-storage/web_videos/{video_id}-{resolution}.mp4"
    if playback_url != expected or urlsplit(playback_url).hostname != "video.blender.org":
        raise BlenderProviderError("Blender returned an unexpected playback URL")
    description = payload.get("description")
    if not isinstance(description, str) or not description.strip():
        raise BlenderProviderError("Blender video description is missing")
    return MovieCandidate(
        title=project.title, description=project.description, release_year=project.year,
        source_provider="blender_open_movies", source_url=f"https://video.blender.org/videos/watch/{video_id}",
        playback_url=playback_url, license_type="CC BY 3.0", license_url=project.license_url,
        rights_holder=project.rights_holder, attribution=project.attribution,
        poster_url=project.poster_url,
    )


def fetch_blender_candidate(video_id: str, resolution: int = 480) -> MovieCandidate:
    if video_id not in PROJECTS:
        raise BlenderProviderError("This Blender project has not been individually reviewed")
    request = Request(API + video_id, headers={"User-Agent": "Cinevora/0.1 (catalog metadata import)"})
    try:
        with build_opener(_NoRedirect()).open(request, timeout=20) as response:
            raw = response.read(MAX_RESPONSE_BYTES + 1)
    except (URLError, OSError) as error:
        raise BlenderProviderError("Official Blender metadata request failed") from error
    if len(raw) > MAX_RESPONSE_BYTES:
        raise BlenderProviderError("Blender metadata exceeded the response size limit")
    try:
        payload = json.loads(raw)
    except (UnicodeDecodeError, json.JSONDecodeError) as error:
        raise BlenderProviderError("Blender returned invalid JSON") from error
    if not isinstance(payload, dict):
        raise BlenderProviderError("Blender returned unexpected metadata")
    return normalize_blender_response(video_id, payload, resolution)
