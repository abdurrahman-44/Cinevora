from __future__ import annotations

import http.client
import ipaddress
import json
import math
import re
import socket
import ssl
import subprocess
import tempfile
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import SplitResult, urlsplit, urlunsplit

RANGE_HEADER = "bytes=0-0"
CONTENT_RANGE_PATTERN = re.compile(r"^bytes\s+0-0/(\d+)$", re.IGNORECASE)
VIDEO_CODECS = {"av1", "h264", "vp8", "vp9"}
AUDIO_CODECS = {"aac", "mp3", "opus", "vorbis"}
DEFAULT_MAX_PROBE_BYTES = 256 * 1024 * 1024


class MediaVerificationError(ValueError):
    """Raised when a media source fails an input safety check."""


@dataclass(frozen=True)
class ProbeMetadata:
    duration_seconds: float
    video_codec: str
    audio_codec: str | None
    width: int
    height: int


@dataclass(frozen=True)
class TransportResult:
    status_code: int | None
    content_type: str | None
    range_supported: bool
    byte_count: int
    total_bytes: int | None
    error: str | None = None


@dataclass(frozen=True)
class SourceVerificationResult:
    passed: bool
    source_host: str
    transport: TransportResult
    probe: ProbeMetadata | None
    error: str | None
    source_kind: str = "direct"
    manifest_verified: bool = False
    manifest_count: int = 0
    segment_count: int = 0
    source_media_url: str | None = None
    asset_sha256: str | None = None


def _host_is_allowed(host: str, allowed_hosts: set[str]) -> bool:
    for allowed in allowed_hosts:
        normalized = allowed.strip().lower().rstrip(".")
        if normalized.startswith("*."):
            suffix = normalized[1:]
            if host.endswith(suffix) and host != normalized[2:]:
                return True
        elif host == normalized:
            return True
    return False


def validate_media_url(
    url: str,
    allowed_hosts: set[str],
    resolver=socket.getaddrinfo,
) -> tuple[SplitResult, list[str]]:
    try:
        parsed = urlsplit(url)
    except ValueError as error:
        raise MediaVerificationError("Media URL is malformed") from error
    if parsed.scheme != "https" or not parsed.hostname:
        raise MediaVerificationError("Media URLs must use HTTPS and include a hostname")
    if parsed.username is not None or parsed.password is not None or parsed.fragment:
        raise MediaVerificationError("Media URLs cannot contain credentials or fragments")
    try:
        port = parsed.port
    except ValueError as error:
        raise MediaVerificationError("Media URL has an invalid port") from error
    if port not in (None, 443):
        raise MediaVerificationError("Media URLs may only use port 443")

    host = parsed.hostname.lower().rstrip(".")
    if not _host_is_allowed(host, allowed_hosts):
        raise MediaVerificationError("Media URL host is not on the configured allowlist")
    try:
        ipaddress.ip_address(host)
    except ValueError:
        pass
    else:
        raise MediaVerificationError("Media URL must use an allowlisted DNS hostname, not an IP literal")

    try:
        records = resolver(host, 443, type=socket.SOCK_STREAM)
    except OSError as error:
        raise MediaVerificationError("Media URL host could not be resolved") from error
    addresses = sorted({record[4][0] for record in records})
    if not addresses:
        raise MediaVerificationError("Media URL host resolved to no addresses")
    try:
        resolved_ips = [ipaddress.ip_address(address) for address in addresses]
    except ValueError as error:
        raise MediaVerificationError("Media URL host resolved to an invalid address") from error
    if any(not address.is_global for address in resolved_ips):
        raise MediaVerificationError("Media URL host resolved to a non-public address")
    return parsed, addresses


class _PinnedHTTPSConnection(http.client.HTTPSConnection):
    def __init__(self, host: str, pinned_ip: str, timeout: float) -> None:
        super().__init__(host, port=443, timeout=timeout, context=ssl.create_default_context())
        self.pinned_ip = pinned_ip

    def connect(self) -> None:
        if self._tunnel_host is not None:
            raise OSError("Proxy tunnels are not supported by the pinned media verifier")
        raw_socket = socket.create_connection((self.pinned_ip, self.port), self.timeout)
        self.sock = self._context.wrap_socket(raw_socket, server_hostname=self.host)


def _request_first_byte(parsed: SplitResult, pinned_ip: str, timeout: float) -> TransportResult:
    path = urlunsplit(("", "", parsed.path or "/", parsed.query, ""))
    connection = _PinnedHTTPSConnection(parsed.hostname or "", pinned_ip, timeout)
    try:
        connection.request(
            "GET",
            path,
            headers={"Range": RANGE_HEADER, "User-Agent": "Cinevora/0.1 media verifier"},
        )
        response = connection.getresponse()
        status = response.status
        content_type = response.headers.get_content_type().lower()
        content_range = response.headers.get("Content-Range", "")
        match = CONTENT_RANGE_PATTERN.match(content_range.strip())
        sample = response.read(1)
        range_supported = status == 206 and match is not None
        total_bytes = int(match.group(1)) if match is not None else None
        error = None
        if 300 <= status < 400:
            error = "Redirects are not followed by the media verifier"
        elif status not in (200, 206):
            error = f"Media source returned HTTP {status}"
        elif not content_type.startswith(("video/", "application/vnd.apple.mpegurl", "application/x-mpegurl")):
            error = f"Media source returned unsupported content type {content_type}"
        elif status == 206 and not range_supported:
            error = "Media source returned an invalid Content-Range header"
        elif not sample:
            error = "Media source returned an empty response"
        return TransportResult(status, content_type, range_supported, len(sample), total_bytes, error)
    except (OSError, http.client.HTTPException, ssl.SSLError) as error:
        return TransportResult(None, None, False, 0, None, f"Media transport failed: {type(error).__name__}")
    finally:
        connection.close()


def _download_probe(parsed: SplitResult, pinned_ip: str, total_bytes: int, path: Path, timeout: float) -> None:
    """Download bounded, exact ranges so interrupted CDN transfers can be retried."""
    request_path = urlunsplit(("", "", parsed.path or "/", parsed.query, ""))
    chunk_size = 4 * 1024 * 1024
    with path.open("wb") as output:
        for start in range(0, total_bytes, chunk_size):
            end = min(start + chunk_size, total_bytes) - 1
            for attempt in range(3):
                connection = _PinnedHTTPSConnection(parsed.hostname or "", pinned_ip, timeout)
                try:
                    connection.request("GET", request_path, headers={
                        "Range": f"bytes={start}-{end}", "User-Agent": "Cinevora media verifier",
                    })
                    response = connection.getresponse()
                    if response.status != 206 or response.headers.get("Content-Range", "").strip() != (
                        f"bytes {start}-{end}/{total_bytes}"
                    ):
                        raise MediaVerificationError("Media source did not honor the bounded probe range")
                    if not response.headers.get_content_type().lower().startswith("video/"):
                        raise MediaVerificationError("Media source returned a non-video response during probe download")
                    chunk = response.read(end - start + 2)
                    if len(chunk) != end - start + 1:
                        raise http.client.IncompleteRead(chunk, end - start + 1)
                    output.write(chunk)
                    break
                except (OSError, http.client.HTTPException, ssl.SSLError) as error:
                    if attempt == 2:
                        raise MediaVerificationError(
                            f"Temporary media probe download failed: {type(error).__name__}"
                        ) from error
                finally:
                    connection.close()


def _run_ffprobe(
    parsed: SplitResult,
    pinned_ip: str,
    total_bytes: int,
    executable: str,
    max_probe_bytes: int,
    timeout: float,
) -> ProbeMetadata:
    if total_bytes <= 0 or total_bytes > max_probe_bytes:
        raise MediaVerificationError("Media source exceeds the configured temporary probe size limit")
    with tempfile.TemporaryDirectory(prefix="cinevora-ffprobe-") as temporary_directory:
        media_path = Path(temporary_directory) / "source.media"
        _download_probe(parsed, pinned_ip, total_bytes, media_path, timeout)
        return probe_local_media(media_path, executable, timeout)


def probe_local_media(media_path: Path, executable: str = "ffprobe", timeout: float = 20) -> ProbeMetadata:
    args = [executable, "-v", "error", "-protocol_whitelist", "file", "-format_whitelist",
            "mov,mp4,matroska,webm", "-show_entries", "format=duration:stream=codec_type,codec_name,width,height",
            "-of", "json", "-i", str(media_path)]
    try:
        result = subprocess.run(args, capture_output=True, text=True, check=False, timeout=timeout)
    except FileNotFoundError as error:
        raise MediaVerificationError("FFprobe executable was not found") from error
    except subprocess.TimeoutExpired as error:
        raise MediaVerificationError("FFprobe exceeded the configured time limit") from error
    if result.returncode != 0:
        raise MediaVerificationError("FFprobe could not inspect the media source")
    try:
        data = json.loads(result.stdout)
        streams = data["streams"]
        format_data = data["format"]
        video = next(stream for stream in streams if stream.get("codec_type") == "video")
        audio = next((stream for stream in streams if stream.get("codec_type") == "audio"), None)
        duration = float(format_data["duration"])
        codec = str(video["codec_name"]).lower()
        audio_codec = str(audio["codec_name"]).lower() if audio is not None else None
        width = int(video["width"])
        height = int(video["height"])
    except (KeyError, StopIteration, TypeError, ValueError, json.JSONDecodeError) as error:
        raise MediaVerificationError("FFprobe returned incomplete stream metadata") from error
    if (
        not math.isfinite(duration)
        or duration <= 0
        or width <= 0
        or height <= 0
        or codec not in VIDEO_CODECS
        or (audio_codec is not None and audio_codec not in AUDIO_CODECS)
    ):
        raise MediaVerificationError("Media streams are missing required metadata or use unsupported codecs")
    return ProbeMetadata(duration, codec, audio_codec, width, height)


def verify_direct_media(
    url: str,
    *,
    allowed_hosts: set[str],
    ffprobe_path: str = "ffprobe",
    timeout: float = 20,
    resolver=socket.getaddrinfo,
    transport_check=_request_first_byte,
    probe_runner=_run_ffprobe,
    allow_temporary_download: bool = False,
    max_probe_bytes: int = DEFAULT_MAX_PROBE_BYTES,
) -> SourceVerificationResult:
    parsed, addresses = validate_media_url(url, allowed_hosts, resolver)
    transport = transport_check(parsed, addresses[0], timeout)
    host = parsed.hostname or ""
    if parsed.path.lower().endswith(".m3u8") or transport.content_type in {
        "application/vnd.apple.mpegurl", "application/x-mpegurl", "audio/mpegurl", "audio/x-mpegurl",
    }:
        return SourceVerificationResult(False, host, transport, None, "HLS sources require HLS verification")
    if transport.error is not None:
        return SourceVerificationResult(False, host, transport, None, transport.error)
    if not transport.range_supported:
        error = "Media source did not prove byte-range support"
        return SourceVerificationResult(False, host, transport, None, error)
    if not allow_temporary_download:
        error = "FFprobe requires an explicitly authorized temporary source copy"
        return SourceVerificationResult(False, host, transport, None, error)
    if transport.total_bytes is None or transport.total_bytes > max_probe_bytes:
        error = "Media source exceeds the configured temporary probe size limit"
        return SourceVerificationResult(False, host, transport, None, error)
    try:
        probe = probe_runner(parsed, addresses[0], transport.total_bytes, ffprobe_path, max_probe_bytes, timeout)
    except MediaVerificationError as error:
        return SourceVerificationResult(False, host, transport, None, str(error))
    if probe.audio_codec is None:
        error = "Media source has no audio stream"
        return SourceVerificationResult(False, host, transport, probe, error)
    return SourceVerificationResult(True, host, transport, probe, None)
