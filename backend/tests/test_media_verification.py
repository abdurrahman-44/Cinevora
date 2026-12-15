from urllib.parse import urlsplit

import pytest

from app.media.verification import (
    MediaVerificationError,
    ProbeMetadata,
    TransportResult,
    validate_media_url,
    verify_direct_media,
)

PUBLIC_DNS = lambda _host, _port, **_kwargs: [(None, None, None, None, ("93.184.216.34", 443))]


@pytest.mark.parametrize(
    "url",
    [
        "http://upload.wikimedia.org/file.webm",
        "https://evil.example/file.webm",
        "https://user:secret@upload.wikimedia.org/file.webm",
        "https://upload.wikimedia.org:8443/file.webm",
        "https://127.0.0.1/file.webm",
    ],
)
def test_media_url_rejects_unsafe_schemes_hosts_and_authority(url: str) -> None:
    with pytest.raises(MediaVerificationError):
        validate_media_url(url, {"upload.wikimedia.org"}, PUBLIC_DNS)


def test_media_url_rejects_private_dns_results() -> None:
    resolver = lambda *_args, **_kwargs: [(None, None, None, None, ("192.168.1.20", 443))]
    with pytest.raises(MediaVerificationError, match="non-public"):
        validate_media_url("https://upload.wikimedia.org/file.webm", {"upload.wikimedia.org"}, resolver)


def test_verifier_requires_range_and_ffprobe_video_audio_metadata() -> None:
    transport = TransportResult(206, "video/webm", True, 1, 93_192_761)
    probe = ProbeMetadata(596.501, "vp9", "opus", 1280, 720)
    called: list[str] = []

    def fake_transport(parsed, pinned_ip: str, timeout: float) -> TransportResult:
        assert isinstance(parsed, type(urlsplit("https://example.com")))
        assert pinned_ip == "93.184.216.34"
        assert timeout == 20
        return transport

    def fake_probe(parsed, pinned_ip: str, total_bytes: int, executable: str, max_bytes: int, timeout: float) -> ProbeMetadata:
        called.append(parsed.geturl())
        assert pinned_ip == "93.184.216.34"
        assert total_bytes == 93_192_761
        assert executable == "ffprobe"
        assert max_bytes == 256 * 1024 * 1024
        assert timeout == 20
        return probe

    result = verify_direct_media(
        "https://upload.wikimedia.org/file.webm",
        allowed_hosts={"upload.wikimedia.org"},
        resolver=PUBLIC_DNS,
        transport_check=fake_transport,
        probe_runner=fake_probe,
        allow_temporary_download=True,
    )

    assert result.passed is True
    assert result.probe == probe
    assert called == ["https://upload.wikimedia.org/file.webm"]


def test_verifier_stops_before_ffprobe_when_transport_redirects() -> None:
    transport = TransportResult(302, "text/html", False, 0, None, "Redirects are not followed")
    called = False

    def fake_transport(_parsed, _pinned_ip: str, _timeout: float) -> TransportResult:
        return transport

    def fake_probe(*_args) -> ProbeMetadata:
        nonlocal called
        called = True
        raise AssertionError("FFprobe must not run after a redirect response")

    result = verify_direct_media(
        "https://upload.wikimedia.org/file.webm",
        allowed_hosts={"upload.wikimedia.org"},
        resolver=PUBLIC_DNS,
        transport_check=fake_transport,
        probe_runner=fake_probe,
        allow_temporary_download=True,
    )
    assert result.passed is False
    assert result.error == "Redirects are not followed"
    assert called is False


def test_direct_verifier_rejects_hls_even_when_range_is_supported() -> None:
    result = verify_direct_media(
        "https://upload.wikimedia.org/film.m3u8", allowed_hosts={"upload.wikimedia.org"},
        resolver=PUBLIC_DNS, allow_temporary_download=True,
        transport_check=lambda *_args: TransportResult(206, "application/vnd.apple.mpegurl", True, 1, 100),
        probe_runner=lambda *_args: pytest.fail("Direct probing must not open a playlist"),
    )
    assert not result.passed and "HLS verification" in (result.error or "")


def test_verifier_does_not_copy_without_explicit_permission() -> None:
    called = False

    def fake_transport(_parsed, _pinned_ip: str, _timeout: float) -> TransportResult:
        return TransportResult(206, "video/webm", True, 1, 100)

    def fake_probe(*_args) -> ProbeMetadata:
        nonlocal called
        called = True
        raise AssertionError("FFprobe must not run without explicit temporary-copy permission")

    result = verify_direct_media(
        "https://upload.wikimedia.org/file.webm",
        allowed_hosts={"upload.wikimedia.org"},
        resolver=PUBLIC_DNS,
        transport_check=fake_transport,
        probe_runner=fake_probe,
    )

    assert result.passed is False
    assert result.error == "FFprobe requires an explicitly authorized temporary source copy"
    assert called is False
