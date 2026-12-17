from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, HttpUrl, field_validator


class StudioInput(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")


class CreatorInput(StudioInput):
    name: str = Field(min_length=2, max_length=120)
    bio: str = Field(min_length=10, max_length=2000)
    website: HttpUrl | None = None


class FilmMetadata(StudioInput):
    title: str = Field(min_length=1, max_length=240)
    description: str = Field(min_length=1, max_length=6000)
    language_code: str | None = Field(default=None, max_length=12)
    genres: list[Annotated[str, Field(min_length=1, max_length=60)]] = Field(default_factory=list, max_length=8)


class FilmInput(FilmMetadata):
    release_year: int | None = Field(default=None, ge=1888, le=2100)
    source_url: HttpUrl
    license_type: str = Field(min_length=2, max_length=120)
    license_url: HttpUrl
    rights_holder: str = Field(min_length=2, max_length=240)
    attribution: str = Field(min_length=2, max_length=2000)
    declaration: str = Field(min_length=20, max_length=4000)
    rights_reference: HttpUrl
    grants_distribution: Literal[True]

    @field_validator("source_url", "license_url", "rights_reference")
    @classmethod
    def secure_reference(cls, value: HttpUrl) -> HttpUrl:
        if value.scheme != "https" or value.username or value.password:
            raise ValueError("Use a public HTTPS reference without credentials")
        return value


class ReviewInput(StudioInput):
    action: Literal["approve", "reject", "publish"]
    notes: str = Field(min_length=10, max_length=4000)
