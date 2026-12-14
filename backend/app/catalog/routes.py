from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.catalog import repository
from app.catalog.schemas import MoviePublic
from app.db import get_db

router = APIRouter(prefix="/movies", tags=["catalog"])


@router.get("", response_model=list[MoviePublic])
def list_movies(session: Session = Depends(get_db)) -> list[MoviePublic]:  # noqa: B008
    movies = repository.list_verified_movies(session)
    return [
        MoviePublic(
            id=movie.id,
            title=movie.title,
            description=movie.description,
            release_year=movie.release_year,
            genres=[genre for genre in movie.genres.split(",") if genre],
            poster_url=movie.poster_url,
            playback_url=movie.playback_url,
        )
        for movie in movies
    ]


@router.get("/{movie_id}", response_model=MoviePublic)
def get_movie(movie_id: str, session: Session = Depends(get_db)) -> MoviePublic:  # noqa: B008
    movie = repository.get_verified_movie(session, movie_id)
    if movie is None:
        raise HTTPException(status_code=404, detail="Movie not found")
    return MoviePublic(
        id=movie.id,
        title=movie.title,
        description=movie.description,
        release_year=movie.release_year,
        genres=[genre for genre in movie.genres.split(",") if genre],
        poster_url=movie.poster_url,
        playback_url=movie.playback_url,
    )
