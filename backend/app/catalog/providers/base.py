from dataclasses import dataclass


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
    poster_url: str | None = None
