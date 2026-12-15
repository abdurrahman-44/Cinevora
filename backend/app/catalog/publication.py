from datetime import UTC, datetime

from sqlalchemy.orm import Session

from app.catalog.models import Movie, VerificationStatus
from app.catalog.repository import has_publication_evidence


def publish_verified_movie(session: Session, movie: Movie) -> None:
    """Publish only when current metadata matches all independently recorded evidence."""
    session.flush()
    if not has_publication_evidence(session, movie.id):
        raise ValueError("Publication requires matching rights, source and browser evidence")
    movie.verification_status = VerificationStatus.VERIFIED
    movie.verified_at = datetime.now(UTC)
    session.flush()
