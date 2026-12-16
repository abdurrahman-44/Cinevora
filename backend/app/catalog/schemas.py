from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints


class MoviePublic(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    title: str
    description: str
    release_year: int | None
    genres: list[str]
    language_code: str | None
    content_rating: Literal["all", "teen", "adult"] | None
    duration_seconds: float | None
    kind: Literal["film", "episode"]
    cast: list[str]
    directors: list[str]
    poster_url: str | None
    playback_url: str
    source_provider: str
    source_url: str
    license_type: str
    license_url: str
    rights_holder: str
    attribution: str


class SeasonSummary(BaseModel):
    id: str
    number: int
    title: str
    episode_count: int


class SeriesPublic(BaseModel):
    id: str
    title: str
    description: str
    release_year: int | None
    language_code: str | None
    genres: list[str]
    seasons: list[SeasonSummary]


class EpisodePublic(BaseModel):
    id: str
    series_id: str
    series_title: str
    season_id: str
    season_number: int
    season_title: str
    number: int
    title: str
    description: str
    movie_id: str
    duration_seconds: float | None
    previous_movie_id: str | None = None
    next_movie_id: str | None = None


class SeriesInput(BaseModel):
    title: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=240)]
    description: Annotated[str, StringConstraints(max_length=4000)] = ""
    release_year: int | None = Field(default=None, ge=1880, le=2200)
    language_code: Annotated[str | None, StringConstraints(min_length=2, max_length=12)] = None
    genres: list[
        Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=60)]
    ] = Field(default_factory=list, max_length=20)
    enabled: bool = True


class SeasonInput(BaseModel):
    number: int = Field(ge=1, le=1000)
    title: Annotated[str, StringConstraints(strip_whitespace=True, max_length=240)] = ""


class EpisodeInput(BaseModel):
    number: int = Field(ge=1, le=10000)
    movie_id: Annotated[str, StringConstraints(min_length=36, max_length=36)]
    title: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=240)]
    description: Annotated[str, StringConstraints(max_length=4000)] = ""


class EpisodeUpdate(BaseModel):
    number: int = Field(ge=1, le=10000)
    season_id: Annotated[str, StringConstraints(min_length=36, max_length=36)]
    title: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=240)]
    description: Annotated[str, StringConstraints(max_length=4000)] = ""


class CreditInput(BaseModel):
    name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=160)]
    role: Literal["actor", "director"]


class MovieMetadataInput(BaseModel):
    title: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=240)] | None = None
    description: Annotated[str, StringConstraints(max_length=4000)] | None = None
    release_year: int | None = Field(default=None, ge=1880, le=2200)
    language_code: Annotated[str | None, StringConstraints(min_length=2, max_length=12)] = None
    genres: list[Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=60)]] = Field(default_factory=list)
    cast: list[Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=160)]] = Field(default_factory=list)
    directors: list[Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=160)]] = Field(default_factory=list)
    content_rating: Literal["all", "teen", "adult"] | None = None
    review_reference: Annotated[str, StringConstraints(strip_whitespace=True, min_length=20, max_length=1000)] | None = None


class SearchItem(BaseModel):
    id: str
    kind: Literal["film", "series"]
    title: str
    description: str
    release_year: int | None
    genres: list[str]
    language_code: str | None
    duration_seconds: float | None = None
    content_rating: Literal["all", "teen", "adult"] | None = None
    poster_url: str | None = None
    license_type: str | None = None
    license_url: str | None = None
    rights_holder: str | None = None
    attribution: str | None = None
    cast: list[str] = Field(default_factory=list)
    directors: list[str] = Field(default_factory=list)


class SearchResponse(BaseModel):
    items: list[SearchItem]
    total: int
    offset: int
    limit: int


class SearchSuggestion(BaseModel):
    id: str
    kind: Literal["film", "series"]
    title: str


class SearchLanguage(BaseModel):
    code: str
    name: str


class SearchOptions(BaseModel):
    genres: list[str]
    languages: list[SearchLanguage]
    year_min: int | None
    year_max: int | None
    runtime_max_minutes: int | None


class PopularSearch(BaseModel):
    term: str
    search_count: int
