import secrets

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response, status
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.accounts.models import MovieRating, ViewerProfile, utcnow
from app.accounts.profiles import accessible_profile
from app.accounts.security import current_principal, throttle, trusted_origin
from app.catalog import repository
from app.core.config import get_settings
from app.db import get_db
from app.discovery import engine, finder
from app.discovery.schemas import (
    DiscoveryRail,
    FinderInput,
    FinderIntent,
    FinderResponse,
    RailsResponse,
    RatingInput,
    RatingSummary,
    RecommendationResponse,
    SurpriseInput,
    SurpriseResponse,
)

public = APIRouter(prefix="/discovery", tags=["discovery"])
private = APIRouter(prefix="/profiles/{profile_id}/ratings", tags=["viewer ratings"])


def _profile(profile_id: str | None, request: Request, db: Session) -> ViewerProfile | None:
    if not profile_id:
        return None
    return accessible_profile(profile_id, current_principal(request, db), db)


def _visible_movie(movie_id: str, profile: ViewerProfile | None, db: Session):
    movie = repository.get_verified_movie(db, movie_id, profile.age_limit if profile else None)
    if not movie:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Movie not found")
    return movie


@public.get("/recommendations", response_model=RecommendationResponse)
def recommendations(
    request: Request, response: Response,
    profile_id: str | None = Query(default=None, max_length=36),
    similar_to: str | None = Query(default=None, max_length=36),
    limit: int = Query(default=12, ge=1, le=50), db: Session = Depends(get_db),
):
    response.headers["Cache-Control"] = "no-store"
    profile = _profile(profile_id, request, db)
    similar = _visible_movie(similar_to, profile, db) if similar_to else None
    data = engine.snapshot(db, profile)
    return RecommendationResponse(items=engine.rank(data, limit=limit, similar=similar,
                                                     exclude_completed=bool(profile and not similar)))


@public.post("/finder", response_model=FinderResponse, dependencies=[Depends(trusted_origin)])
def find_movies(data: FinderInput, request: Request, response: Response, db: Session = Depends(get_db)):
    response.headers["Cache-Control"] = "no-store"
    profile = _profile(data.profile_id, request, db)
    catalog = engine.snapshot(db, profile)
    use_model = bool(get_settings().ollama_model)
    if use_model:
        try:
            throttle(db, request, "movie-finder", request.client.host if request.client else "unknown")
        except HTTPException as error:
            if error.status_code != 429:
                raise
            use_model = False
    intent, mode = finder.interpret([*data.context, data.query], catalog, use_model=use_model)
    items = engine.rank(catalog, intent=intent, limit=12)
    message = ("These verified titles match your request." if items else
               "No verified titles match these filters. Try changing your request.")
    return FinderResponse(items=items, intent=intent, mode=mode, message=message)


@public.post("/surprise", response_model=SurpriseResponse, dependencies=[Depends(trusted_origin)])
def surprise(data: SurpriseInput, request: Request, response: Response, db: Session = Depends(get_db)):
    response.headers["Cache-Control"] = "no-store"
    profile = _profile(data.profile_id, request, db)
    catalog = engine.snapshot(db, profile)
    intent = FinderIntent(genres=[data.genre] if data.genre else [],
                                 language_code=data.language_code, max_runtime_minutes=data.max_runtime_minutes,
                                 exclude_watched=data.exclude_watched)
    candidates = engine.rank(catalog, intent=intent, limit=10)
    return SurpriseResponse(item=secrets.choice(candidates) if candidates else None)


@public.get("/ratings/{movie_id}", response_model=RatingSummary)
def rating_summary(movie_id: str, request: Request, response: Response,
                   profile_id: str | None = Query(default=None, max_length=36),
                   db: Session = Depends(get_db)):
    response.headers["Cache-Control"] = "no-store"
    profile = _profile(profile_id, request, db)
    _visible_movie(movie_id, profile, db)
    average, count = db.execute(select(func.avg(MovieRating.rating), func.count())
                                .where(MovieRating.movie_id == movie_id)).one()
    yours = db.scalar(select(MovieRating.rating).where(
        MovieRating.profile_id == profile.id, MovieRating.movie_id == movie_id
    )) if profile else None
    return RatingSummary(average=float(average) if average is not None else None, count=count, yours=yours)


@private.put("/{movie_id}", response_model=RatingSummary, dependencies=[Depends(trusted_origin)])
def rate_movie(profile_id: str, movie_id: str, data: RatingInput,
               request: Request, response: Response, db: Session = Depends(get_db)):
    profile = _profile(profile_id, request, db)
    _visible_movie(movie_id, profile, db)
    rating = db.scalar(select(MovieRating).where(MovieRating.profile_id == profile_id,
                                                  MovieRating.movie_id == movie_id))
    if rating:
        rating.rating, rating.updated_at = data.rating, utcnow()
    else:
        db.add(MovieRating(profile_id=profile_id, movie_id=movie_id, rating=data.rating))
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        rating = db.scalar(select(MovieRating).where(MovieRating.profile_id == profile_id,
                                                      MovieRating.movie_id == movie_id))
        if not rating:
            raise
        rating.rating, rating.updated_at = data.rating, utcnow()
        db.commit()
    return rating_summary(movie_id, request, response, profile_id, db)


@private.delete("/{movie_id}", response_model=RatingSummary, dependencies=[Depends(trusted_origin)])
def remove_rating(profile_id: str, movie_id: str, request: Request, response: Response,
                  db: Session = Depends(get_db)):
    profile = _profile(profile_id, request, db)
    _visible_movie(movie_id, profile, db)
    rating = db.scalar(select(MovieRating).where(MovieRating.profile_id == profile_id,
                                                  MovieRating.movie_id == movie_id))
    if rating:
        db.delete(rating)
        db.commit()
    return rating_summary(movie_id, request, response, profile_id, db)


@public.get("/rails", response_model=RailsResponse)
def discovery_rails(request: Request, response: Response,
                    profile_id: str | None = Query(default=None, max_length=36),
                    db: Session = Depends(get_db)):
    response.headers["Cache-Control"] = "no-store"
    profile = _profile(profile_id, request, db)
    data = engine.snapshot(db, profile)
    rails: list[DiscoveryRail] = []

    def add(key, label, movies, reason):
        items = [engine.title(movie, [reason]) for movie in movies[:12]]
        if items:
            rails.append(DiscoveryRail(key=key, title=label, items=items))

    if profile:
        items = engine.rank(data, limit=12, exclude_completed=True)
        if items:
            rails.append(DiscoveryRail(key="recommended", title="Recommended for you", items=items))
    add("recent", "Recently added", data.movies, "Recently added to the catalog")
    for key, label, counts, reason in (
        ("trending", "Trending this week", data.trending, "Watched this week"),
        ("popular", "Popular with viewers", data.popular, "Watched by viewers"),
    ):
        selected = [movie for movie in data.movies if counts.get(movie.id, 0)]
        selected.sort(key=lambda movie: counts[movie.id], reverse=True)
        add(key, label, selected, reason)
    rated = [movie for movie in data.movies if movie.id in data.ratings]
    rated.sort(key=lambda movie: (data.ratings[movie.id][0], data.ratings[movie.id][1]), reverse=True)
    add("top-rated", "Top rated", rated, "Rated by viewers")
    add("regional", "Regional cinema", [movie for movie in data.movies if movie.language_code
        and movie.language_code != "en"], "Available in a regional language")
    add("short", "Short films", [movie for movie in data.movies if movie.duration_seconds
        and movie.duration_seconds <= 2400], "Under 40 minutes")
    for key, label, matching in (
        ("animated", "Animated films", lambda movie: "animation" in {g.casefold() for g in engine.genres(movie)}),
        ("documentary", "Documentaries", lambda movie: "documentary" in {g.casefold() for g in engine.genres(movie)}),
        ("independent", "Independent cinema", lambda movie: "independent" in {g.casefold() for g in engine.genres(movie)}),
        ("public-domain", "Public domain classics", lambda movie: "public domain" in movie.license_type.casefold()),
    ):
        add(key, label, [movie for movie in data.movies if matching(movie)], "Matches this collection")
    genres = sorted({genre for movie in data.movies for genre in engine.genres(movie)})[:4]
    for genre in genres:
        add(f"genre-{genre}", genre, [movie for movie in data.movies if genre in engine.genres(movie)],
            f"From the {genre} collection")
    return RailsResponse(rails=rails)
