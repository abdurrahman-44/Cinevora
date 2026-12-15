"""Authorized local MP4 storage. Files are addressed by their SHA-256 digest."""

import hashlib
import os
import re
import tempfile
from pathlib import Path

from app.media.verification import (
    DEFAULT_MAX_PROBE_BYTES,
    MediaVerificationError,
    SourceVerificationResult,
    _download_probe,
    _request_first_byte,
    probe_local_media,
    validate_media_url,
)

SHA256 = re.compile(r"^[0-9a-f]{64}$")


def asset_path(storage_dir: str | Path, digest: str) -> Path:
    if not SHA256.fullmatch(digest):
        raise ValueError("Invalid media digest")
    return Path(storage_dir).resolve() / f"{digest}.mp4"


def asset_url(digest: str) -> str:
    if not SHA256.fullmatch(digest):
        raise ValueError("Invalid media digest")
    return f"/api/v1/media/{digest}"


def file_digest(path: Path) -> str:
    with path.open("rb") as source:
        return hashlib.file_digest(source, "sha256").hexdigest()


def ingest_authorized_mp4(
    url: str, *, allowed_hosts: set[str], storage_dir: str | Path, allow_persistent_copy: bool,
    ffprobe_path: str = "ffprobe", timeout: float = 20, max_bytes: int = DEFAULT_MAX_PROBE_BYTES,
) -> SourceVerificationResult:
    if not allow_persistent_copy:
        raise MediaVerificationError("A licensed persistent copy must be explicitly authorized")
    parsed, addresses = validate_media_url(url, allowed_hosts)
    transport = _request_first_byte(parsed, addresses[0], timeout)
    if (transport.error or not transport.range_supported or transport.content_type != "video/mp4"
            or not transport.total_bytes or transport.total_bytes > max_bytes):
        raise MediaVerificationError(transport.error or "Source is not a bounded, range-enabled MP4")
    directory = Path(storage_dir).resolve()
    directory.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix=".ingest-", dir=directory) as temporary:
        path = Path(temporary) / "source.mp4"
        _download_probe(parsed, addresses[0], transport.total_bytes, path, timeout)
        probe = probe_local_media(path, ffprobe_path, timeout)
        if not probe.audio_codec:
            raise MediaVerificationError("Media source has no audio stream")
        digest = file_digest(path)
        target = asset_path(directory, digest)
        if target.exists():
            if file_digest(target) != digest:
                raise MediaVerificationError("Existing media asset failed its checksum")
        else:
            os.replace(path, target)
    return SourceVerificationResult(
        True, parsed.hostname or "", transport, probe, None, source_kind="local",
        source_media_url=url, asset_sha256=digest,
    )
