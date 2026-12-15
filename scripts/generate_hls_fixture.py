"""Generate a small, synthetic HLS fixture for browser tests using FFmpeg."""

import argparse
import subprocess
from pathlib import Path


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--ffmpeg", default="ffmpeg")
    parser.add_argument("--output", type=Path, default=Path("frontend/tests/fixtures/hls"))
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    args.output = args.output.resolve()

    def encode(name: str, options: list[str]) -> None:
        subprocess.run(
            [args.ffmpeg, "-hide_banner", "-loglevel", "error", "-y", *options,
             "-t", "12", "-f", "hls", "-hls_time", "4", "-hls_playlist_type", "vod",
             "-hls_segment_type", "fmp4", "-hls_fmp4_init_filename", f"{name}_init.m4s",
             "-hls_segment_filename", f"{name}_%03d.m4s", f"{name}.m3u8"],
            check=True, cwd=args.output,
        )

    for name, size in (("low", "160x90"), ("high", "320x180")):
        encode(name, ["-f", "lavfi", "-i", f"testsrc2=size={size}:rate=24", "-an",
                      "-c:v", "libx264", "-profile:v", "baseline", "-level:v", "3.0",
                      "-pix_fmt", "yuv420p", "-preset", "fast", "-crf", "27",
                      "-g", "96", "-keyint_min", "96", "-sc_threshold", "0"])
    for name, frequency in (("audio_en", 440), ("audio_ta", 660)):
        encode(name, ["-f", "lavfi", "-i", f"sine=frequency={frequency}:sample_rate=44100",
                      "-vn", "-c:a", "aac", "-b:a", "64k"])

    master = '''#EXTM3U
#EXT-X-VERSION:7
#EXT-X-MEDIA:TYPE=AUDIO,GROUP-ID="audio",NAME="English",LANGUAGE="en",DEFAULT=YES,AUTOSELECT=YES,URI="audio_en.m3u8"
#EXT-X-MEDIA:TYPE=AUDIO,GROUP-ID="audio",NAME="Tamil",LANGUAGE="ta",DEFAULT=NO,AUTOSELECT=YES,URI="audio_ta.m3u8"
#EXT-X-MEDIA:TYPE=SUBTITLES,GROUP-ID="subs",NAME="English",LANGUAGE="en",DEFAULT=NO,AUTOSELECT=YES,URI="subs.m3u8"
#EXT-X-STREAM-INF:BANDWIDTH=250000,CODECS="avc1.42e01e,mp4a.40.2",RESOLUTION=160x90,AUDIO="audio",SUBTITLES="subs"
low.m3u8
#EXT-X-STREAM-INF:BANDWIDTH=700000,CODECS="avc1.42e01e,mp4a.40.2",RESOLUTION=320x180,AUDIO="audio",SUBTITLES="subs"
high.m3u8
'''
    (args.output / "master.m3u8").write_text(master, encoding="utf-8", newline="\n")
    (args.output / "subs.m3u8").write_text(
        "#EXTM3U\n#EXT-X-VERSION:3\n#EXT-X-TARGETDURATION:12\n#EXT-X-MEDIA-SEQUENCE:0\n"
        "#EXTINF:12.0,\nsubtitles.vtt\n#EXT-X-ENDLIST\n", encoding="utf-8", newline="\n",
    )
    (args.output / "subtitles.vtt").write_text(
        "WEBVTT\n\n00:00:01.000 --> 00:00:10.000\nSynthetic subtitle test.\n",
        encoding="utf-8", newline="\n",
    )


if __name__ == "__main__":
    main()
