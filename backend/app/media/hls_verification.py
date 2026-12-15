"""Verify a deliberately limited subset of unencrypted HLS VOD over pinned HTTPS.

Unsupported features fail closed. FFprobe only receives local, bounded samples.
"""

from __future__ import annotations

import http.client
import json
import math
import re
import socket
import subprocess
import tempfile
import time
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import SplitResult, urljoin, urlsplit, urlunsplit

from app.media.verification import (
    AUDIO_CODECS,
    VIDEO_CODECS,
    MediaVerificationError,
    ProbeMetadata,
    SourceVerificationResult,
    TransportResult,
    _PinnedHTTPSConnection,
    validate_media_url,
)

MANIFEST_LIMIT = 256 * 1024
SAMPLE_LIMIT = 16 * 1024 * 1024
MAX_SEGMENTS = 1024
MAX_PLAYLISTS = 32
MANIFEST_TYPES = {"application/vnd.apple.mpegurl", "application/x-mpegurl", "audio/mpegurl", "audio/x-mpegurl"}
SEGMENT_TYPES = {"video/mp2t", "video/mp4", "audio/mp4", "audio/aac", "audio/mpeg", "application/octet-stream", "text/vtt"}
ALLOWED_TAGS = {
    "#EXTM3U", "#EXT-X-VERSION", "#EXT-X-TARGETDURATION", "#EXT-X-MEDIA-SEQUENCE",
    "#EXT-X-PLAYLIST-TYPE", "#EXT-X-ENDLIST", "#EXT-X-INDEPENDENT-SEGMENTS",
    "#EXT-X-STREAM-INF", "#EXT-X-MEDIA", "#EXT-X-MAP", "#EXTINF", "#EXT-X-ALLOW-CACHE",
}
ATTRIBUTE = re.compile(r'([A-Z0-9-]+)=("[^"\r\n]*"|[^,\r\n]+)(?:,|$)')


@dataclass(frozen=True)
class FetchResult:
    status: int
    content_type: str
    body: bytes


@dataclass(frozen=True)
class Playlist:
    segments: tuple[str, ...]
    duration: float
    init: str | None


@dataclass(frozen=True)
class StreamInfo:
    video_codec: str | None
    audio_codec: str | None
    width: int = 0
    height: int = 0


def _attributes(value: str) -> dict[str, str]:
    result: dict[str, str] = {}
    position = 0
    while position < len(value):
        match = ATTRIBUTE.match(value, position)
        if not match or match.group(1) in result:
            raise MediaVerificationError("Invalid HLS attribute list")
        result[match.group(1)] = match.group(2).strip('"')
        position = match.end()
    return result


def _lines(body: bytes) -> list[str]:
    try:
        lines = [line.strip() for line in body.decode("utf-8-sig").splitlines() if line.strip()]
    except UnicodeDecodeError as error:
        raise MediaVerificationError("HLS playlist is not UTF-8") from error
    if not lines or lines[0] != "#EXTM3U":
        raise MediaVerificationError("HLS playlist is missing its header")
    for line in lines:
        if line.startswith("#EXT") and line.split(":", 1)[0] not in ALLOWED_TAGS:
            raise MediaVerificationError("HLS playlist uses an unsupported tag")
    return lines


def _uri(base: str, value: str) -> str:
    if not value or any(ord(char) < 32 for char in value) or "{$" in value:
        raise MediaVerificationError("Invalid HLS resource URI")
    try:
        return urljoin(base, value)
    except ValueError as error:
        raise MediaVerificationError("Invalid HLS resource URI") from error


def _media_playlist(url: str, lines: list[str]) -> Playlist:
    if "#EXT-X-ENDLIST" not in lines:
        raise MediaVerificationError("Only finite HLS VOD playlists are supported")
    segments: list[str] = []
    duration = 0.0
    pending: float | None = None
    init = None
    for line in lines[1:]:
        if line.startswith("#EXTINF:"):
            if pending is not None:
                raise MediaVerificationError("HLS segment URI is missing")
            try:
                pending = float(line.split(":", 1)[1].split(",", 1)[0])
            except ValueError as error:
                raise MediaVerificationError("Invalid HLS segment duration") from error
            if not math.isfinite(pending) or pending <= 0:
                raise MediaVerificationError("Invalid HLS segment duration")
        elif line.startswith("#EXT-X-MAP:"):
            attrs = _attributes(line.split(":", 1)[1])
            if init is not None or set(attrs) != {"URI"} or segments:
                raise MediaVerificationError("Unsupported HLS initialization map")
            init = _uri(url, attrs["URI"])
        elif line.startswith(("#EXT-X-STREAM-INF", "#EXT-X-MEDIA:")):
            raise MediaVerificationError("Nested HLS master playlists are not supported")
        elif not line.startswith("#"):
            if pending is None:
                raise MediaVerificationError("HLS segment duration is missing")
            segments.append(_uri(url, line))
            duration += pending
            pending = None
    if not segments or pending is not None or duration > 86400:
        raise MediaVerificationError("Invalid or empty HLS media playlist")
    return Playlist(tuple(segments), duration, init)


def _master(url: str, lines: list[str]) -> tuple[list[tuple[str, bool]], list[tuple[str, str, str]]]:
    variants: list[tuple[str, dict[str, str]]] = []
    renditions: list[tuple[str, str, str]] = []
    pending: dict[str, str] | None = None
    for line in lines[1:]:
        if line.startswith("#EXT-X-STREAM-INF:"):
            if pending is not None:
                raise MediaVerificationError("HLS variant URI is missing")
            pending = _attributes(line.split(":", 1)[1])
        elif line.startswith("#EXT-X-MEDIA:"):
            attrs = _attributes(line.split(":", 1)[1])
            if attrs.get("TYPE") not in {"AUDIO", "SUBTITLES"} or not attrs.get("URI") or not attrs.get("GROUP-ID"):
                raise MediaVerificationError("Unsupported HLS rendition")
            renditions.append((attrs["TYPE"], attrs["GROUP-ID"], _uri(url, attrs["URI"])))
        elif not line.startswith("#"):
            if pending is None:
                raise MediaVerificationError("Unexpected HLS master URI")
            variants.append((_uri(url, line), pending))
            pending = None
        elif line.startswith(("#EXTINF", "#EXT-X-MAP", "#EXT-X-ENDLIST")):
            raise MediaVerificationError("Mixed HLS master and media playlist")
    if not variants or pending is not None:
        raise MediaVerificationError("Empty or incomplete HLS master playlist")
    groups = {(kind, group) for kind, group, _ in renditions}
    for _, attrs in variants:
        for key, kind in (("AUDIO", "AUDIO"), ("SUBTITLES", "SUBTITLES")):
            if key in attrs and (kind, attrs[key]) not in groups:
                raise MediaVerificationError("HLS variant refers to an unknown rendition group")
    return [(resource, "AUDIO" in attrs) for resource, attrs in variants], renditions


def _fetch(parsed: SplitResult, ip: str, timeout: float, limit: int, sample_only: bool) -> FetchResult:
    connection = _PinnedHTTPSConnection(parsed.hostname or "", ip, timeout)
    try:
        path = urlunsplit(("", "", parsed.path or "/", parsed.query, ""))
        headers = {"User-Agent": "Cinevora media verifier"}
        if sample_only:
            headers["Range"] = "bytes=0-0"
        connection.request("GET", path, headers=headers)
        response = connection.getresponse()
        if response.status not in ((200, 206) if sample_only else (200,)):
            raise MediaVerificationError(f"HLS resource returned HTTP {response.status}; redirects are forbidden")
        if response.status == 206 and not re.fullmatch(r"bytes 0-0/\d+", response.headers.get("Content-Range", "").strip()):
            raise MediaVerificationError("Invalid HLS resource Content-Range")
        body = response.read(1 if sample_only else limit + 1)
        if not body or len(body) > limit:
            raise MediaVerificationError("HLS resource is empty or exceeds its size limit")
        return FetchResult(response.status, response.headers.get_content_type().lower(), body)
    except (OSError, http.client.HTTPException) as error:
        raise MediaVerificationError(f"HLS transport failed: {type(error).__name__}") from error
    finally:
        connection.close()


def _probe(data: bytes, executable: str, timeout: float) -> StreamInfo:
    with tempfile.TemporaryDirectory(prefix="cinevora-hls-") as directory:
        path = Path(directory) / "sample.bin"
        path.write_bytes(data)
        args = [executable, "-v", "error", "-protocol_whitelist", "file", "-format_whitelist",
                "mov,mp4,mpegts,aac", "-show_entries", "stream=codec_type,codec_name,width,height",
                "-of", "json", "-i", str(path)]
        try:
            result = subprocess.run(args, capture_output=True, text=True, timeout=timeout, check=False)
        except (OSError, subprocess.TimeoutExpired) as error:
            raise MediaVerificationError("FFprobe could not inspect the HLS sample") from error
    if result.returncode != 0:
        raise MediaVerificationError("FFprobe rejected the HLS sample")
    try:
        streams = json.loads(result.stdout)["streams"]
        video = next((stream for stream in streams if stream.get("codec_type") == "video"), {})
        audio = next((stream for stream in streams if stream.get("codec_type") == "audio"), {})
        video_codec = video.get("codec_name")
        audio_codec = audio.get("codec_name")
        width, height = int(video.get("width", 0)), int(video.get("height", 0))
    except (ValueError, TypeError, KeyError) as error:
        raise MediaVerificationError("FFprobe returned incomplete HLS metadata") from error
    if (video_codec and (video_codec not in VIDEO_CODECS or width <= 0 or height <= 0)) or (
        audio_codec and audio_codec not in AUDIO_CODECS
    ):
        raise MediaVerificationError("HLS sample uses unsupported codecs or dimensions")
    return StreamInfo(video_codec, audio_codec, width, height)


def verify_hls_media(
    url: str, *, allowed_hosts: set[str], allow_temporary_download: bool = False,
    ffprobe_path: str = "ffprobe", timeout: float = 20, total_timeout: float = 120,
    resolver=socket.getaddrinfo, fetcher=_fetch, probe_runner=_probe,
) -> SourceVerificationResult:
    """Check every referenced VOD segment and probe a local sample per rendition."""
    try:
        host = urlsplit(url).hostname or ""
    except ValueError:
        host = ""
    transport = TransportResult(None, None, False, 0, None)
    manifests = 0
    segments = 0
    deadline = time.monotonic() + total_timeout

    def fetch(resource: str, limit: int, sample_only: bool = False) -> FetchResult:
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            raise MediaVerificationError("HLS verification exceeded its time limit")
        parsed, addresses = validate_media_url(resource, allowed_hosts, resolver)
        return fetcher(parsed, addresses[0], min(timeout, remaining), limit, sample_only)

    def manifest(resource: str) -> list[str]:
        nonlocal manifests, transport
        manifests += 1
        if manifests > MAX_PLAYLISTS:
            raise MediaVerificationError("HLS playlist count exceeds the limit")
        response = fetch(resource, MANIFEST_LIMIT)
        if manifests == 1:
            transport = TransportResult(response.status, response.content_type, False, len(response.body), None)
        if response.content_type not in MANIFEST_TYPES:
            raise MediaVerificationError("HLS manifest has an unsupported content type")
        return _lines(response.body)

    try:
        if not allow_temporary_download:
            raise MediaVerificationError("HLS probing requires an explicitly authorized temporary sample")
        root = manifest(url)
        if any(line.startswith("#EXT-X-STREAM-INF:") for line in root):
            variants, renditions = _master(url, root)
            entries = [("VIDEO_AUDIO_GROUP" if has_audio else "VIDEO", item, manifest(item))
                       for item, has_audio in variants]
            entries += [(kind, item, manifest(item)) for kind, _, item in renditions]
        else:
            entries = [("VIDEO", url, root)]

        videos: list[tuple[Playlist, StreamInfo, bool]] = []
        audio_durations: list[float] = []
        audio_codec = None
        for kind, resource, lines in entries:
            playlist = _media_playlist(resource, lines)
            segments += len(playlist.segments)
            if segments > MAX_SEGMENTS:
                raise MediaVerificationError("HLS segment count exceeds the limit")
            init = b""
            if playlist.init:
                init_response = fetch(playlist.init, SAMPLE_LIMIT)
                if init_response.content_type not in SEGMENT_TYPES:
                    raise MediaVerificationError("HLS initialization segment has an unsupported content type")
                init = init_response.body
            first = fetch(playlist.segments[0], SAMPLE_LIMIT)
            if first.content_type not in SEGMENT_TYPES:
                raise MediaVerificationError("HLS segment has an unsupported content type")
            for segment in playlist.segments[1:]:
                response = fetch(segment, 1, True)
                if response.content_type not in SEGMENT_TYPES:
                    raise MediaVerificationError("HLS segment has an unsupported content type")
            if kind == "SUBTITLES":
                if not first.body.lstrip(b"\xef\xbb\xbf").startswith(b"WEBVTT"):
                    raise MediaVerificationError("HLS subtitles are not WebVTT")
                continue
            info = probe_runner(init + first.body, ffprobe_path, min(timeout, max(0.1, deadline - time.monotonic())))
            if kind == "AUDIO":
                if not info.audio_codec:
                    raise MediaVerificationError("HLS audio rendition has no audio stream")
                audio_codec = info.audio_codec
                audio_durations.append(playlist.duration)
            else:
                if not info.video_codec:
                    raise MediaVerificationError("HLS video rendition has no video stream")
                videos.append((playlist, info, kind == "VIDEO_AUDIO_GROUP"))
        if not videos or any(not info.audio_codec and not (group and audio_codec) for _, info, group in videos):
            raise MediaVerificationError("HLS video requires a verified audio stream")
        duration = videos[0][0].duration
        if any(abs(playlist.duration - duration) > max(3, duration * 0.02) for playlist, _, _ in videos):
            raise MediaVerificationError("HLS video renditions have inconsistent durations")
        if any(abs(audio_duration - duration) > max(3, duration * 0.02) for audio_duration in audio_durations):
            raise MediaVerificationError("HLS audio and video durations are inconsistent")
        info = videos[0][1]
        audio_codec = next((item.audio_codec for _, item, _ in videos if item.audio_codec), audio_codec)
        probe = ProbeMetadata(duration, info.video_codec or "", audio_codec, info.width, info.height)
        return SourceVerificationResult(True, host, transport, probe, None, "hls", True, manifests, segments)
    except MediaVerificationError as error:
        return SourceVerificationResult(False, host, transport, None, str(error), "hls", False, manifests, segments)
