from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session

from app.accounts import models as account_models  # noqa: F401
from app.catalog.importing import import_candidate
from app.catalog.models import Movie, VerificationStatus
from app.catalog.providers.wikimedia_commons import (
    CommonsProviderError,
    normalize_commons_response,
)
from app.db import Base


def commons_payload(*, mime: str = "video/webm", license_present: bool = True) -> dict[str, object]:
    metadata: dict[str, object] = {
        "Artist": {"value": "Blender Foundation"},
        "Attribution": {"value": "\ufffd copyright 2008, Blender Foundation / www.bigbuckbunny.org"},
        "ImageDescription": {"value": "<p>Big Buck Bunny is an animated short.</p>"},
        "DateTimeOriginal": {"value": "2008-05-30"},
    }
    if license_present:
        metadata.update(
            {
                "LicenseShortName": {"value": "CC BY 3.0"},
                "LicenseUrl": {"value": "https://creativecommons.org/licenses/by/3.0/"},
            }
        )
    return {
        "query": {
            "pages": [
                {
                    "title": "File:Big_Buck_Bunny_alt.webm",
                    "imageinfo": [
                        {
                            "mime": mime,
                            "url": "https://upload.wikimedia.org/wikipedia/commons/example/bbb.webm",
                            "extmetadata": metadata,
                        }
                    ],
                }
            ]
        }
    }


def test_commons_video_becomes_provenance_complete_review_candidate() -> None:
    candidate = normalize_commons_response(commons_payload())

    assert candidate.title == "Big Buck Bunny alt"
    assert candidate.release_year == 2008
    assert candidate.description == "Big Buck Bunny is an animated short."
    assert candidate.license_type == "CC BY 3.0"
    assert candidate.rights_holder == "Blender Foundation"
    assert candidate.attribution.startswith("copyright 2008, Blender Foundation")
    assert "\ufffd" not in candidate.attribution
    assert candidate.playback_url.startswith("https://upload.wikimedia.org/")
    assert candidate.source_url == "https://commons.wikimedia.org/wiki/File:Big_Buck_Bunny_alt.webm"


def test_commons_provider_rejects_non_video_and_incomplete_rights_metadata() -> None:
    for payload in (commons_payload(mime="image/jpeg"), commons_payload(license_present=False)):
        try:
            normalize_commons_response(payload)
        except CommonsProviderError:
            pass
        else:
            raise AssertionError("ineligible Commons metadata must not be imported")


def test_import_is_idempotent_and_keeps_candidate_hidden() -> None:
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    candidate = normalize_commons_response(commons_payload())

    with Session(engine) as session:
        first, created = import_candidate(session, candidate)
        second, created_again = import_candidate(session, candidate)
        rows = session.scalars(select(Movie)).all()

    assert created is True
    assert created_again is False
    assert first.id == second.id
    assert len(rows) == 1
    assert rows[0].verification_status == VerificationStatus.PENDING_REVIEW
    assert rows[0].source_provider == "wikimedia_commons"
