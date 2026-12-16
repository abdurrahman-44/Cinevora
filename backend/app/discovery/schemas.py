from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

TextQuery = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=500)]


class RecommendationTitle(BaseModel):
    id: str
    title: str
    description: str
    release_year: int | None
    genres: list[str]
    language_code: str | None
    duration_seconds: float | None
    poster_url: str | None
    license_type: str
    license_url: str
    attribution: str
    reasons: list[str]


class RecommendationResponse(BaseModel):
    items: list[RecommendationTitle]


class RatingInput(BaseModel):
    rating: int = Field(ge=1, le=5)


class RatingSummary(BaseModel):
    average: float | None
    count: int
    yours: int | None = None


class FinderIntent(BaseModel):
    model_config = ConfigDict(extra="forbid")
    genres: list[Annotated[str, StringConstraints(max_length=60)]] = Field(default_factory=list, max_length=5)
    language_code: Annotated[str | None, StringConstraints(max_length=12)] = None
    max_runtime_minutes: int | None = Field(default=None, ge=1, le=1440)
    family_friendly: bool = False
    keywords: list[Annotated[str, StringConstraints(max_length=40)]] = Field(default_factory=list, max_length=6)
    exclude_watched: bool = False


class FinderInput(BaseModel):
    query: TextQuery
    context: list[TextQuery] = Field(default_factory=list, max_length=3)
    profile_id: str | None = Field(default=None, max_length=36)


class FinderResponse(RecommendationResponse):
    intent: FinderIntent
    mode: Literal["rules", "ollama"]
    message: str


class SurpriseInput(BaseModel):
    profile_id: str | None = Field(default=None, max_length=36)
    genre: Annotated[str | None, StringConstraints(max_length=60)] = None
    language_code: Annotated[str | None, StringConstraints(max_length=12)] = None
    max_runtime_minutes: int | None = Field(default=None, ge=1, le=1440)
    exclude_watched: bool = True


class SurpriseResponse(BaseModel):
    item: RecommendationTitle | None


class DiscoveryRail(BaseModel):
    key: str
    title: str
    items: list[RecommendationTitle]


class RailsResponse(BaseModel):
    rails: list[DiscoveryRail]
