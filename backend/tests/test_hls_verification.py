import os
import shutil
from pathlib import Path
from urllib.parse import urlsplit

import pytest

from app.media.hls_verification import FetchResult, StreamInfo, verify_hls_media
from app.media.verification import MediaVerificationError

FIXTURES = Path(__file__).resolve().parents[2] / "frontend" / "tests" / "fixtures" / "hls"
HOST = "media.example.invalid"
URL = f"https://{HOST}/master.m3u8"


def public_dns(_host, _port, **_kwargs):
    return [(None, None, None, None, ("93.184.216.34", 443))]


def fixture_fetch(parsed, _ip, _timeout, _limit, sample_only):
    name = Path(parsed.path).name
    path = FIXTURES / name
    if not path.is_file():
        raise MediaVerificationError("Missing HLS resource")
    body = path.read_bytes()
    content_type = "application/vnd.apple.mpegurl" if name.endswith(".m3u8") else (
        "text/vtt" if name.endswith(".vtt") else "video/mp4"
    )
    return FetchResult(206 if sample_only else 200, content_type, body[:1] if sample_only else body)


def fake_probe(data, _executable, _timeout):
    return StreamInfo("h264", None, 320, 180) if b"avc1" in data else StreamInfo(None, "aac")


def verify(fetcher=fixture_fetch, probe_runner=fake_probe, **kwargs):
    return verify_hls_media(
        URL, allowed_hosts={HOST}, allow_temporary_download=True,
        resolver=public_dns, fetcher=fetcher, probe_runner=probe_runner, **kwargs,
    )


def test_hls_checks_all_playlists_segments_and_tracks():
    requested = []

    def fetch(parsed, *args):
        requested.append(parsed.path)
        return fixture_fetch(parsed, *args)

    result = verify(fetch)
    assert result.passed, result.error
    assert result.manifest_verified and result.source_kind == "hls"
    assert result.manifest_count == 6
    assert result.segment_count == 15
    assert result.probe and result.probe.video_codec == "h264" and result.probe.audio_codec == "aac"
    assert "/subtitles.vtt" in requested and "/audio_ta_003.m4s" in requested


def test_hls_rejects_external_segment_before_fetching_it():
    def fetch(parsed, *args):
        if parsed.path == "/low.m3u8":
            body = (FIXTURES / "low.m3u8").read_bytes().replace(b"low_000.m4s", b"https://evil.invalid/file.m4s")
            return FetchResult(200, "application/vnd.apple.mpegurl", body)
        assert urlsplit(parsed.geturl()).hostname == HOST
        return fixture_fetch(parsed, *args)

    result = verify(fetch)
    assert not result.passed and "allowlist" in (result.error or "")


@pytest.mark.parametrize("replacement", [b"#EXT-X-KEY:METHOD=AES-128,URI=\"key\"\n", b"#EXT-X-BYTERANGE:10\n"])
def test_hls_rejects_encryption_and_byte_ranges(replacement):
    def fetch(parsed, *args):
        result = fixture_fetch(parsed, *args)
        if parsed.path == "/low.m3u8":
            return FetchResult(result.status, result.content_type, result.body + replacement)
        return result

    result = verify(fetch)
    assert not result.passed and "unsupported tag" in (result.error or "")


def test_hls_rejects_live_and_missing_segments():
    def fetch(parsed, *args):
        result = fixture_fetch(parsed, *args)
        if parsed.path == "/low.m3u8":
            return FetchResult(result.status, result.content_type, result.body.replace(b"#EXT-X-ENDLIST", b""))
        return result

    assert "finite" in (verify(fetch).error or "")

    def missing(parsed, *args):
        if parsed.path == "/high_002.m4s":
            raise MediaVerificationError("Missing HLS resource")
        return fixture_fetch(parsed, *args)

    assert "Missing" in (verify(missing).error or "")


def test_hls_requires_explicit_sample_permission():
    result = verify_hls_media(URL, allowed_hosts={HOST}, resolver=public_dns)
    assert not result.passed and "explicitly authorized" in (result.error or "")


def test_hls_with_real_ffprobe_when_available():
    executable = os.environ.get("CINEVORA_TEST_FFPROBE") or shutil.which("ffprobe")
    if not executable:
        pytest.skip("FFprobe is not installed")
    result = verify_hls_media(
        URL, allowed_hosts={HOST}, allow_temporary_download=True, resolver=public_dns,
        fetcher=fixture_fetch, ffprobe_path=executable,
    )
    assert result.passed, result.error
    assert result.probe and result.probe.video_codec == "h264" and result.probe.audio_codec == "aac"
