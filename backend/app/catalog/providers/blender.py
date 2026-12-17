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
    license_type: str = "CC BY 3.0"
    preferred_resolution: int = 240
    rendition_files: tuple[tuple[int, str], ...] = ()
    license_confirmed: bool = True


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
    "0eb052d0-fd51-43e6-aa33-ecdbf77a5d40": Project(
        title="Sintel", video_name="Sintel - Third Open Movie by Blender Foundation", year=2010,
        license_url="https://creativecommons.org/licenses/by/3.0/",
        rights_holder="Blender Foundation", attribution="© Blender Foundation | durian.blender.org",
        rights_reference="https://durian.blender.org/about/",
        description="A young traveler searches for the dragon she once cared for.",
    ),
    "8533ea43-4271-4a57-9694-e9d0b35e1aa1": Project(
        title="Tears of Steel", video_name="Tears of Steel - Blender VFX Open Movie", year=2012,
        license_url="https://creativecommons.org/licenses/by/3.0/",
        rights_holder="Blender Foundation", attribution="© Blender Foundation | mango.blender.org",
        rights_reference="https://mango.blender.org/about/",
        description="In a future Amsterdam, a team reconstructs a decisive moment from the past.",
    ),
    "cccc3e60-0291-4ecc-aa56-39b2e2c7d0d5": Project(
        title="Elephants Dream", video_name="Elephants Dream", year=2006,
        license_type="CC BY 2.5", license_url="https://creativecommons.org/licenses/by/2.5/",
        rights_holder="Blender Foundation / Netherlands Media Art Institute",
        attribution="© 2006 Blender Foundation / Netherlands Media Art Institute | www.elephantsdream.org",
        rights_reference="https://orange.blender.org/blog/creative-commons-license-2/",
        description="Proog guides Emo through a strange machine whose rules are never quite clear.",
    ),
    "f507dfdc-e73e-45a4-9778-d758cbe1ce96": Project(
        title="Cosmos Laundromat: First Cycle",
        video_name="Cosmos Laundromat - First Cycle. Official Blender Foundation release.", year=2015,
        # The selected official film credits specify 4.0. The older project page refers to 3.0.
        license_type="CC BY 4.0", license_url="https://creativecommons.org/licenses/by/4.0/",
        rights_holder="Blender Foundation", attribution="© Blender Foundation | www.cosmoslaundromat.org",
        rights_reference="https://studio.blender.org/projects/cosmos-laundromat/gallery/?asset=1537",
        description="A sheep on a lonely island meets a salesman who offers him a new life.",
    ),
    "3d95fb3d-c866-42c8-9db1-fe82f48ccb95": Project(
        title="Spring", video_name="Spring - Blender Open Movie", year=2019,
        license_type="CC BY 4.0", license_url="https://creativecommons.org/licenses/by/4.0/",
        rights_holder="Blender Foundation", attribution="© Blender Foundation | cloud.blender.org/spring",
        rights_reference="https://studio.blender.org/projects/spring/pages/about/",
        description="A shepherd and her dog meet ancient spirits as winter gives way to spring.",
    ),
    "ff8fe61b-026f-4f07-b66b-2a790d6f6ab1": Project(
        title="Coffee Run", video_name="Coffee Run - Blender Open Movie", year=2020,
        license_type="CC BY 4.0", license_url="https://creativecommons.org/licenses/by/4.0/",
        rights_holder="Blender Foundation", attribution="(CC) Blender Foundation | studio.blender.org",
        rights_reference="https://studio.blender.org/projects/coffee-run/pages/licensing/",
        description="A woman runs through memories of a relationship over a cup of coffee.",
    ),
    "a69d68a5-a0e0-4a80-9d66-49f093c97aaf": Project(
        title="Sprite Fright", video_name="Sprite Fright - Open Movie by Blender Studio", year=2021,
        license_type="CC BY 1.0", license_url="https://creativecommons.org/licenses/by/1.0/",
        rights_holder="Blender Foundation", attribution="(CC) Blender Foundation | studio.blender.org",
        rights_reference="https://studio.blender.org/projects/sprite-fright/pages/about/",
        description="A group of teenagers ventures into an isolated forest and encounters its inhabitants.",
        preferred_resolution=720,
        license_confirmed=False,
    ),
    "bd0084a5-1d26-4816-ab5e-1bad9e2fb990": Project(
        title="Wing It!", video_name="WING IT! - Blender Open Movie", year=2023,
        license_type="CC BY 4.0", license_url="https://creativecommons.org/licenses/by/4.0/",
        rights_holder="Blender Foundation", attribution="(CC) Blender Foundation | studio.blender.org",
        rights_reference="https://studio.blender.org/projects/wing-it/pages/licensing/",
        description="An engineer and an eager companion set off on an unexpected flight.",
        preferred_resolution=480,
        rendition_files=(
            (480, "1be4c93c-1fd2-498d-adc7-50126823033e"),
            (1080, "9178581e-4d24-4a67-adf2-a30eadfaf32f"),
        ),
    ),
    "04da454b-9893-4184-98f3-248d00625efe": Project(
        title="Charge", video_name="Charge - Blender Open Movie", year=2022,
        license_type="Open license, release terms under review",
        license_url="https://studio.blender.org/projects/charge/",
        rights_holder="Blender Foundation", attribution="Blender Studio | studio.blender.org",
        rights_reference="https://studio.blender.org/projects/charge/",
        description="An action short set in a dystopian industrial complex.",
        preferred_resolution=720, rendition_files=((720, "70528f27-fd51-479f-8146-abb5a7a81fff"),),
        license_confirmed=False,
    ),
    "23f3ef79-15dc-44c5-aa45-cf92e78a4509": Project(
        title="Caminandes: Llamigos",
        video_name="Caminandes 3: Llamigos - Funny 3D Animated Short", year=2016,
        license_type="CC BY (version under review)",
        license_url="https://studio.blender.org/blog/caminandes-3-caminandes-on-creative-commons-blog/",
        rights_holder="Blender Foundation", attribution="Blender Foundation | caminandes.com",
        rights_reference="https://studio.blender.org/blog/caminandes-3-caminandes-on-creative-commons-blog/",
        description="Koro and a penguin compete for a berry during a Patagonian winter.",
        license_confirmed=False,
    ),
    "fb70d459-48d2-4db5-adba-813c84f9200a": Project(
        title="Caminandes: Gran Dillama",
        video_name='"Caminandes 2: Gran Dillama" - Blender Animated Short', year=2013,
        license_type="Creative Commons (release terms under review)",
        license_url="https://studio.blender.org/projects/caminandes-2/",
        rights_holder="Blender Foundation", attribution="Blender Foundation | caminandes.com",
        rights_reference="https://studio.blender.org/projects/caminandes-2/",
        description="Koro tries to reach a patch of grass beyond an electric fence.",
        license_confirmed=False,
    ),
}


class _NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        raise BlenderProviderError("Blender metadata redirects are not followed")


def expected_file(video_id: str, resolution: int) -> str:
    overrides = dict(PROJECTS[video_id].rendition_files)
    file_id = overrides.get(resolution, video_id)
    return f"https://video.blender.org/object-storage/web_videos/{file_id}-{resolution}.mp4"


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
    expected = expected_file(video_id, resolution)
    if playback_url != expected or urlsplit(playback_url).hostname != "video.blender.org":
        raise BlenderProviderError("Blender returned an unexpected playback URL")
    description = payload.get("description")
    if not isinstance(description, str) or not description.strip():
        raise BlenderProviderError("Blender video description is missing")
    return MovieCandidate(
        title=project.title, description=project.description, release_year=project.year,
        source_provider="blender_open_movies", source_url=f"https://video.blender.org/videos/watch/{video_id}",
        playback_url=playback_url, license_type=project.license_type, license_url=project.license_url,
        rights_holder=project.rights_holder, attribution=project.attribution,
        poster_url=project.poster_url,
    )


def fetch_blender_candidate(video_id: str, resolution: int | None = None) -> MovieCandidate:
    project = PROJECTS.get(video_id)
    if project is None:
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
    return normalize_blender_response(video_id, payload, resolution or project.preferred_resolution)
