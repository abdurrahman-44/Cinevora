from sqlalchemy import select
from sqlalchemy.orm import Session

from app.catalog.models import Movie, VerificationStatus


def list_verified_movies(session: Session) -> list[Movie]:
    statement = (
        select(Movie)
        .where(Movie.verification_status == VerificationStatus.VERIFIED)
        .order_by(Movie.title.asc())
    )
    return list(session.scalars(statement))


def get_verified_movie(session: Session, movie_id: str) -> Movie | None:
    statement = select(Movie).where(
        Movie.id == movie_id,
        Movie.verification_status == VerificationStatus.VERIFIED,
    )
    return session.scalar(statement)
