from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.catalog import repository
from app.catalog.schemas import MoviePublic
from app.db import get_db

router = APIRouter(prefix="/movies", tags=["catalog"])


def public_movie(movie) -> MoviePublic:
    return MoviePublic(
        id=movie.id, title=movie.title, description=movie.description, release_year=movie.release_year,
        genres=[genre for genre in movie.genres.split(",") if genre], poster_url=movie.poster_url,
        playback_url=movie.playback_url, source_provider=movie.source_provider, source_url=movie.source_url,
        license_type=movie.license_type, license_url=movie.license_url, rights_holder=movie.rights_holder,
        attribution=movie.attribution,
    )


@router.get("", response_model=list[MoviePublic])
def list_movies(session: Session = Depends(get_db)) -> list[MoviePublic]:  # noqa: B008
    movies = repository.list_verified_movies(session)
    return [public_movie(movie) for movie in movies]


@router.get("/{movie_id}", response_model=MoviePublic)
def get_movie(movie_id: str, session: Session = Depends(get_db)) -> MoviePublic:  # noqa: B008
    movie = repository.get_verified_movie(session, movie_id)
    if movie is None:
        raise HTTPException(status_code=404, detail="Movie not found")
    return public_movie(movie)
