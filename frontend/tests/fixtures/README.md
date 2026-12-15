# Playback fixture

`playback-smoke.mp4` is a synthetic 20-second H.264/AAC test pattern generated locally with FFmpeg. It is served only by the development-only `/api/test-media` route and is never included in the catalog. It contains no film footage or user media.

The `hls/` fixture contains two synthetic H.264 video renditions, two sine-wave audio tracks, and a WebVTT subtitle. It is served only by the development-only `/api/test-hls/` route. Regenerate it from the repository root with `python scripts/generate_hls_fixture.py` when FFmpeg with libx264 and AAC is on the PATH. The language labels are test data; the audio contains tones, not speech.
