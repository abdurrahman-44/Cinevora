from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response
from sqlalchemy.orm import Session

from app.accounts.profiles import selected_profile_age
from app.catalog import repository
from app.catalog.schemas import MoviePublic
from app.db import get_db

router = APIRouter(prefix="/movies", tags=["catalog"])


def public_movie(movie) -> MoviePublic:
    genres = [genre.name for genre in movie.normalized_genres]
    if not genres:
        genres = [genre for genre in movie.genres.split(",") if genre]
    return MoviePublic(
        id=movie.id,
        title=movie.title,
        description=movie.description,
        release_year=movie.release_year,
        genres=genres,
        language_code=movie.language_code,
        content_rating=movie.content_rating,
        duration_seconds=movie.duration_seconds,
        kind=movie.kind,
        cast=[link.person.name for link in movie.credit_links if link.role == "actor"],
        directors=[link.person.name for link in movie.credit_links if link.role == "director"],
        poster_url=movie.poster_url,
        playback_url=movie.playback_url,
        source_provider=movie.source_provider,
        source_url=movie.source_url,
        license_type=movie.license_type,
        license_url=movie.license_url,
        rights_holder=movie.rights_holder,
        attribution=movie.attribution,
    )


@router.get("", response_model=list[MoviePublic])
def list_movies(request: Request, response: Response, profile_id: str | None = Query(None),
                session: Session = Depends(get_db)) -> list[MoviePublic]:
    age_limit = selected_profile_age(profile_id, request, session)
    response.headers["Cache-Control"] = "private, no-store" if profile_id else "public, max-age=30, stale-while-revalidate=60"
    movies = repository.list_verified_movies(session, age_limit)
    return [public_movie(movie) for movie in movies]


@router.get("/{movie_id}", response_model=MoviePublic)
def get_movie(movie_id: str, request: Request, response: Response, profile_id: str | None = Query(None),
              session: Session = Depends(get_db)) -> MoviePublic:
    age_limit = selected_profile_age(profile_id, request, session)
    response.headers["Cache-Control"] = "private, no-store" if profile_id else "public, max-age=30, stale-while-revalidate=60"
    movie = repository.get_verified_movie(session, movie_id, age_limit)
    if movie is None:
        raise HTTPException(status_code=404, detail="Movie not found")
    return public_movie(movie)
