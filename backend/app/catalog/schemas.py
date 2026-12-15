from pydantic import BaseModel, ConfigDict


class MoviePublic(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    title: str
    description: str
    release_year: int | None
    genres: list[str]
    poster_url: str | None
    playback_url: str
    source_provider: str
    source_url: str
    license_type: str
    license_url: str
    rights_holder: str
    attribution: str
