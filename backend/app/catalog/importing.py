from sqlalchemy import select
from sqlalchemy.orm import Session

from app.catalog.models import Movie, VerificationStatus
from app.catalog.providers.base import MovieCandidate


def import_candidate(session: Session, candidate: MovieCandidate) -> tuple[Movie, bool]:
    """Persist source metadata idempotently, keeping it unavailable pending review."""
    existing = session.scalar(select(Movie).where(Movie.source_url == candidate.source_url))
    if existing is not None:
        return existing, False

    movie = Movie(
        title=candidate.title,
        description=candidate.description,
        release_year=candidate.release_year,
        genres="",
        poster_url=candidate.poster_url,
        playback_url=candidate.playback_url,
        source_provider=candidate.source_provider,
        source_url=candidate.source_url,
        license_type=candidate.license_type,
        license_url=candidate.license_url,
        rights_holder=candidate.rights_holder,
        attribution=candidate.attribution,
        verification_status=VerificationStatus.PENDING_REVIEW,
    )
    session.add(movie)
    session.commit()
    session.refresh(movie)
    return movie, True
