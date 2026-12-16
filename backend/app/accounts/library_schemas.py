from datetime import datetime
from typing import Annotated

from pydantic import BaseModel, Field, StringConstraints


class LibraryMoviePublic(BaseModel):
    id: str
    title: str
    description: str
    release_year: int | None
    genres: list[str]
    language_code: str | None
    duration_seconds: float | None
    kind: str
    poster_url: str | None
    license_type: str
    license_url: str
    attribution: str


class LibrarySeriesPublic(BaseModel):
    id: str
    title: str
    description: str
    release_year: int | None
    genres: list[str]
    language_code: str | None
    kind: str = "series"
    poster_url: str | None = None


class WatchlistItem(BaseModel):
    movie: LibraryMoviePublic | None = None
    series: LibrarySeriesPublic | None = None
    added_at: datetime


class WatchlistResponse(BaseModel):
    items: list[WatchlistItem]
    total: int
    offset: int
    limit: int


class WatchlistState(BaseModel):
    saved: bool


class ProgressInput(BaseModel):
    current_time: float = Field(ge=0, le=86_400)
    duration: float | None = Field(default=None, ge=0, le=86_400)
    completed: bool = False
    flush: bool = False


class ProgressState(BaseModel):
    movie_id: Annotated[str, StringConstraints(min_length=36, max_length=36)]
    current_time: float
    duration: float
    completed: bool
    last_watched_at: datetime
    updated_at: datetime


class ProgressItem(ProgressState):
    movie: LibraryMoviePublic


class ProgressResponse(BaseModel):
    items: list[ProgressItem]
    total: int
    offset: int
    limit: int


class EpisodeProgress(BaseModel):
    movie_id: str
    current_time: float
    duration: float
    completed: bool


class SeasonProgress(BaseModel):
    season_id: str
    total: int
    completed: int
    episodes: list[EpisodeProgress]


class SeriesProgress(BaseModel):
    series_id: str
    seasons: list[SeasonProgress]
