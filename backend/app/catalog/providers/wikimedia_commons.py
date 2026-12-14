from __future__ import annotations

import json
import re
from dataclasses import dataclass
from html.parser import HTMLParser
from urllib.error import URLError
from urllib.parse import quote, urlencode, urlsplit
from urllib.request import Request, urlopen

COMMONS_API = "https://commons.wikimedia.org/w/api.php"
MAX_RESPONSE_BYTES = 2_000_000


class CommonsProviderError(ValueError):
    """Raised when Commons does not provide complete, usable source metadata."""


@dataclass(frozen=True)
class MovieCandidate:
    title: str
    description: str
    release_year: int | None
    source_provider: str
    source_url: str
    playback_url: str
    license_type: str
    license_url: str
    rights_holder: str
    attribution: str


class _TextExtractor(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.parts: list[str] = []

    def handle_data(self, data: str) -> None:
        self.parts.append(data)


def _plain_text(value: str) -> str:
    parser = _TextExtractor()
    parser.feed(value)
    return " ".join(" ".join(parser.parts).split())


def _ext_value(metadata: dict[str, object], name: str) -> str:
    item = metadata.get(name)
    if isinstance(item, dict):
        value = item.get("value")
    else:
        value = item
    return _plain_text(value) if isinstance(value, str) else ""


def _release_year(metadata: dict[str, object]) -> int | None:
    value = _ext_value(metadata, "DateTimeOriginal") or _ext_value(metadata, "DateTime")
    match = re.match(r"^(\d{4})", value)
    if match is None:
        return None
    year = int(match.group(1))
    return year if 1800 <= year <= 2200 else None


def normalize_commons_response(payload: dict[str, object]) -> MovieCandidate:
    """Convert a MediaWiki imageinfo/extmetadata response into an unapproved candidate."""
    query = payload.get("query")
    pages = query.get("pages") if isinstance(query, dict) else None
    if isinstance(pages, list):
        page = pages[0] if pages else None
    elif isinstance(pages, dict):
        page = next(iter(pages.values()), None)
    else:
        page = None
    if not isinstance(page, dict) or "missing" in page:
        raise CommonsProviderError("Commons file page was not found")

    title = page.get("title")
    image_infos = page.get("imageinfo")
    image_info = image_infos[0] if isinstance(image_infos, list) and image_infos else None
    if not isinstance(title, str) or not isinstance(image_info, dict):
        raise CommonsProviderError("Commons response is missing file metadata")

    mime = image_info.get("mime")
    playback_url = image_info.get("url")
    parsed_media = urlsplit(playback_url) if isinstance(playback_url, str) else None
    if (
        not isinstance(mime, str)
        or not mime.lower().startswith("video/")
        or parsed_media is None
        or parsed_media.scheme != "https"
        or parsed_media.hostname != "upload.wikimedia.org"
        or parsed_media.username is not None
        or parsed_media.password is not None
        or parsed_media.port not in (None, 443)
    ):
        raise CommonsProviderError("Commons file is not a direct HTTPS video on the authorized media host")

    extmetadata = image_info.get("extmetadata")
    if not isinstance(extmetadata, dict):
        raise CommonsProviderError("Commons response has no machine-readable license metadata")

    license_type = _ext_value(extmetadata, "LicenseShortName")
    license_url = _ext_value(extmetadata, "LicenseUrl")
    rights_holder = _ext_value(extmetadata, "Artist")
    attribution = _ext_value(extmetadata, "Attribution").replace("\ufffd", "").strip(" ,;")
    attribution = attribution or _ext_value(extmetadata, "Credit") or rights_holder
    parsed_license = urlsplit(license_url)
    if (
        not license_type
        or parsed_license.scheme != "https"
        or not parsed_license.hostname
        or not rights_holder
        or not attribution
    ):
        raise CommonsProviderError("Commons file needs manual rights research; required license/holder fields are absent")

    canonical_title = title.replace(" ", "_")
    display_title = title.partition(":")[2] if ":" in title else title
    display_title = re.sub(r"\.[^.]+$", "", display_title.replace("_", " ")).strip()
    if not display_title:
        raise CommonsProviderError("Commons file title is empty")

    return MovieCandidate(
        title=display_title,
        description=_ext_value(extmetadata, "ImageDescription"),
        release_year=_release_year(extmetadata),
        source_provider="wikimedia_commons",
        source_url=f"https://commons.wikimedia.org/wiki/{quote(canonical_title, safe=':_')}",
        playback_url=playback_url,
        license_type=license_type,
        license_url=license_url,
        rights_holder=rights_holder,
        attribution=attribution,
    )


def fetch_commons_candidate(file_title: str) -> MovieCandidate:
    """Fetch Commons file metadata. The returned record is always a review candidate."""
    normalized_title = file_title.strip().replace(" ", "_")
    if not normalized_title or len(normalized_title) > 240 or any(ord(char) < 32 for char in normalized_title):
        raise CommonsProviderError("Provide a valid Commons file title")
    if not normalized_title.startswith(("File:", "Image:")):
        normalized_title = f"File:{normalized_title}"

    query = urlencode(
        {
            "action": "query",
            "titles": normalized_title,
            "prop": "imageinfo",
            "iiprop": "url|mime|extmetadata",
            "format": "json",
            "formatversion": "2",
        }
    )
    request = Request(
        f"{COMMONS_API}?{query}",
        headers={"User-Agent": "Cinevora/0.1 (authorized catalog metadata import)"},
    )
    try:
        with urlopen(request, timeout=15) as response:
            if response.status != 200:
                raise CommonsProviderError(f"Commons metadata request returned HTTP {response.status}")
            raw = response.read(MAX_RESPONSE_BYTES + 1)
    except URLError as error:
        raise CommonsProviderError("Commons metadata request failed") from error

    if len(raw) > MAX_RESPONSE_BYTES:
        raise CommonsProviderError("Commons metadata response exceeded the 2 MB safety limit")
    try:
        payload = json.loads(raw)
    except (UnicodeDecodeError, json.JSONDecodeError) as error:
        raise CommonsProviderError("Commons returned invalid JSON metadata") from error
    if not isinstance(payload, dict):
        raise CommonsProviderError("Commons returned an unexpected metadata shape")
    return normalize_commons_response(payload)
