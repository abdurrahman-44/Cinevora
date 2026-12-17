import re
from dataclasses import dataclass
from html import escape, unescape

MAX_SUBTITLE_BYTES = 300_000
MAX_CUES = 5000
TIMESTAMP = re.compile(r"(?:(\d{2,3}):)?([0-5]\d):([0-5]\d)[.,](\d{3})\Z")
FORMAT_TAG = re.compile(r"</?(?:i|b|u|font)(?:\s+[^<>]{0,100})?>", re.IGNORECASE)


@dataclass(frozen=True)
class Cue:
    start_ms: int
    end_ms: int
    text: str


def milliseconds(value: str) -> int:
    match = TIMESTAMP.fullmatch(value)
    if not match:
        raise ValueError("A subtitle cue has an invalid timestamp")
    hours, minutes, seconds, fraction = (int(part or 0) for part in match.groups())
    return ((hours * 60 + minutes) * 60 + seconds) * 1000 + fraction


def timestamp(value: int) -> str:
    whole, fraction = divmod(value, 1000)
    minutes, seconds = divmod(whole, 60)
    hours, minutes = divmod(minutes, 60)
    return f"{hours:02d}:{minutes:02d}:{seconds:02d}.{fraction:03d}"


def parse_timed_text(data: str, kind: str, *, duration_seconds: float | None = None) -> list[Cue]:
    if len(data.encode("utf-8")) > MAX_SUBTITLE_BYTES:
        raise ValueError("Subtitle exceeds 300 KB")
    data = data.removeprefix("\ufeff").replace("\r\n", "\n").replace("\r", "\n").strip()
    if any(ord(ch) < 32 and ch not in "\n\t" for ch in data):
        raise ValueError("Subtitle includes unsupported control characters")
    if kind == "vtt":
        if not re.match(r"WEBVTT(?:[ \t][^\n]*)?\n", data):
            raise ValueError("WebVTT subtitles must begin with a WEBVTT header")
        header, blank, body = data.partition("\n\n")
        if not blank or "\n" in header:
            raise ValueError("A blank line must follow the WEBVTT header")
        data = body
    elif kind != "srt":
        raise ValueError("Use WebVTT or SRT subtitle text")

    limit = int((duration_seconds + 2) * 1000) if duration_seconds else 24 * 60 * 60 * 1000
    cues = []
    for block in re.split(r"\n[ \t]*\n+", data):
        lines = block.strip().splitlines()
        if not lines or (kind == "vtt" and (lines[0] == "NOTE" or lines[0].startswith("NOTE "))):
            continue
        has_srt_index = kind == "srt" and lines[0].strip().isdecimal()
        has_vtt_id = kind == "vtt" and len(lines) > 1 and "-->" in lines[1] and "-->" not in lines[0]
        if has_srt_index or has_vtt_id:
            lines = lines[1:]
        if len(lines) < 2 or "-->" not in lines[0]:
            raise ValueError("Each subtitle cue needs a start, end, and text")
        left, right = lines[0].split("-->", 1)
        right_parts = right.split()
        if not right_parts:
            raise ValueError("Subtitle is missing the cue end time")
        start, end = milliseconds(left.strip()), milliseconds(right_parts[0])
        if not start < end <= limit:
            raise ValueError("Subtitle timing falls outside the title or has an empty cue")
        cleaned = unescape(FORMAT_TAG.sub("", "\n".join(lines[1:]))).strip()
        if not cleaned or len(cleaned) > 600 or len(lines) > 9 or "\x00" in cleaned:
            raise ValueError("Subtitle cue text is empty or too long")
        cues.append(Cue(start, end, cleaned))
        if len(cues) > MAX_CUES:
            raise ValueError("Subtitle exceeds the supported number of cues")
    if not cues:
        raise ValueError("The subtitle has no cues")
    return sorted(cues, key=lambda cue: (cue.start_ms, cue.end_ms))


def render_webvtt(cues: list[Cue]) -> str:
    parts = []
    for cue in cues:
        text = "\n".join(escape(line, quote=False) or "\u00a0" for line in cue.text.split("\n"))
        parts.append(f"{timestamp(cue.start_ms)} --> {timestamp(cue.end_ms)}\n{text}")
    return "WEBVTT\n\n" + "\n\n".join(parts) + "\n"
