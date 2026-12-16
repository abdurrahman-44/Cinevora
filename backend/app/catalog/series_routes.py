from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response, status
from sqlalchemy import select, tuple_
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.accounts.profiles import selected_profile_age
from app.accounts.security import Principal, current_principal, require_permission, trusted_origin
from app.catalog import repository
from app.catalog.models import (
    AuditEvent,
    Episode,
    Genre,
    Language,
    Movie,
    MovieCredit,
    Person,
    Season,
    Series,
    VerificationStatus,
)
from app.catalog.schemas import (
    EpisodeInput,
    EpisodePublic,
    EpisodeUpdate,
    MovieMetadataInput,
    SeasonInput,
    SeasonSummary,
    SeriesInput,
    SeriesPublic,
)
from app.db import get_db

public = APIRouter(prefix="/series", tags=["series"])
episodes = APIRouter(prefix="/episodes", tags=["episodes"])
admin = APIRouter(prefix="/admin", tags=["catalog administration"])


def _audit(
    db: Session, actor: Principal, action: str, kind: str, resource_id: str, **details: object
) -> None:
    db.add(
        AuditEvent(
            actor_id=actor.user.id,
            action=action,
            resource_type=kind,
            resource_id=resource_id,
            details=details,
        )
    )


def _visible_seasons(db: Session, series_id: str, age_limit: str | None) -> list[SeasonSummary]:
    rows = db.scalars(
        select(Season).where(Season.series_id == series_id).order_by(Season.number)
    ).all()
    summaries = []
    for season in rows:
        count = len(repository.list_verified_episodes(db, season.id, limit=10_000, age_limit=age_limit))
        if count:
            summaries.append(
                SeasonSummary(
                    id=season.id, number=season.number, title=season.title, episode_count=count
                )
            )
    return summaries


def _series_public(db: Session, series: Series, age_limit: str | None) -> SeriesPublic:
    return SeriesPublic(
        id=series.id,
        title=series.title,
        description=series.description,
        release_year=series.release_year,
        language_code=series.language_code,
        genres=[genre.name for genre in series.normalized_genres],
        seasons=_visible_seasons(db, series.id, age_limit),
    )


def _neighbor_movie(db: Session, series_id: str, current: tuple[int, int], previous: bool,
                    age_limit: str | None) -> str | None:
    order = (Season.number, Episode.number)
    comparator = tuple_(*order) < tuple_(*current) if previous else tuple_(*order) > tuple_(*current)
    statement = (
        select(Movie.id)
        .join(Episode, Episode.movie_id == Movie.id)
        .join(Season, Episode.season_id == Season.id)
        .join(Series, Season.series_id == Series.id)
        .where(Series.id == series_id, Series.enabled.is_(True), comparator,
               Movie.kind == "episode", Movie.verification_status == VerificationStatus.VERIFIED,
               Movie.verified_at.is_not(None), *repository._rating_conditions(age_limit),
               *repository._publication_evidence_complete())
        .order_by(*([Season.number.desc(), Episode.number.desc()] if previous else [Season.number, Episode.number]))
        .limit(1)
    )
    return db.scalar(statement)


@public.get("", response_model=list[SeriesPublic])
def list_series(
    request: Request,
    response: Response,
    offset: int = Query(0, ge=0),
    limit: int = Query(24, ge=1, le=100),
    profile_id: str | None = Query(None),
    db: Session = Depends(get_db),
):
    age_limit = selected_profile_age(profile_id, request, db)
    response.headers["Cache-Control"] = "private, no-store" if profile_id else "public, max-age=30, stale-while-revalidate=60"
    return [
        _series_public(db, series, age_limit)
        for series in repository.list_verified_series(db, offset=offset, limit=limit, age_limit=age_limit)
    ]


@public.get("/{series_id}", response_model=SeriesPublic)
def get_series(series_id: str, request: Request, response: Response,
               profile_id: str | None = Query(None), db: Session = Depends(get_db)):
    age_limit = selected_profile_age(profile_id, request, db)
    series = db.scalar(select(Series).where(Series.id == series_id, Series.enabled.is_(True)))
    if not series:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Series not found")
    result = _series_public(db, series, age_limit)
    if not result.seasons:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Series not found")
    response.headers["Cache-Control"] = "private, no-store" if profile_id else "public, max-age=30, stale-while-revalidate=60"
    return result


@public.get("/{series_id}/seasons/{season_id}/episodes", response_model=list[EpisodePublic])
def list_episodes(
    series_id: str,
    season_id: str,
    request: Request,
    response: Response,
    offset: int = Query(0, ge=0),
    limit: int = Query(50, ge=1, le=100),
    profile_id: str | None = Query(None),
    db: Session = Depends(get_db),
):
    season = db.scalar(
        select(Season).where(
            Season.id == season_id,
            Season.series_id == series_id,
            Series.id == Season.series_id,
            Series.enabled.is_(True),
        )
    )
    if not season:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Season not found")
    age_limit = selected_profile_age(profile_id, request, db)
    rows = repository.list_verified_episodes(db, season_id, offset=offset, limit=limit, age_limit=age_limit)
    series = db.get(Series, series_id)
    if not series:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Series not found")
    response.headers["Cache-Control"] = "private, no-store" if profile_id else "public, max-age=30, stale-while-revalidate=60"
    return [
        EpisodePublic(
            id=episode.id,
            series_id=series.id,
            series_title=series.title,
            season_id=season.id,
            season_number=season.number,
            season_title=season.title,
            number=episode.number,
            title=episode.title,
            description=episode.description,
            movie_id=movie.id,
            duration_seconds=movie.duration_seconds,
        )
        for episode, movie in rows
    ]


@episodes.get("/by-movie/{movie_id}", response_model=EpisodePublic)
def get_episode_for_movie(movie_id: str, request: Request, response: Response,
                          profile_id: str | None = Query(None), db: Session = Depends(get_db)):
    age_limit = selected_profile_age(profile_id, request, db)
    row = db.execute(
        select(Episode, Season, Movie)
        .join(Season, Episode.season_id == Season.id)
        .join(Series, Season.series_id == Series.id)
        .join(Movie, Episode.movie_id == Movie.id)
        .where(Episode.movie_id == movie_id, Series.enabled.is_(True))
    ).first()
    if not row or not repository.get_verified_movie(db, movie_id, age_limit):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Episode not found")
    episode, season, movie = row
    series = db.get(Series, season.series_id)
    if not series:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Series not found")
    response.headers["Cache-Control"] = "private, no-store"
    return EpisodePublic(
        id=episode.id,
        series_id=series.id,
        series_title=series.title,
        season_id=season.id,
        season_number=season.number,
        season_title=season.title,
        number=episode.number,
        title=episode.title,
        description=episode.description,
        movie_id=movie.id,
        duration_seconds=movie.duration_seconds,
        previous_movie_id=_neighbor_movie(db, series.id, (season.number, episode.number), True, age_limit),
        next_movie_id=_neighbor_movie(db, series.id, (season.number, episode.number), False, age_limit),
    )


def _editable_series(db: Session, series_id: str) -> Series:
    series = db.get(Series, series_id)
    if not series:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Series not found")
    return series


def _genres(db: Session, names: list[str]) -> list:
    result, seen = [], set()
    for supplied in names:
        name = supplied.strip()
        key = name.casefold()
        if key in seen:
            continue
        seen.add(key)
        genre = db.get(Genre, key)
        if not genre:
            genre = Genre(key=key, name=name)
            db.add(genre)
            db.flush()
        result.append(genre)
    return result


def _credits(db: Session, people: list[tuple[str, str]]) -> list[MovieCredit]:
    result = []
    seen = set()
    for supplied_name, role in people:
        name = supplied_name.strip()
        key = (name.casefold(), role)
        if key in seen:
            continue
        seen.add(key)
        person = db.scalar(select(Person).where(Person.name == name).order_by(Person.id).limit(1))
        if person is None:
            person = Person(name=name)
            db.add(person)
            db.flush()
        result.append(MovieCredit(person=person, role=role))
    return result


@admin.patch(
    "/movies/{movie_id}/metadata",
    dependencies=[Depends(require_permission("catalog:manage")), Depends(trusted_origin)],
)
def update_movie_metadata(
    movie_id: str,
    data: MovieMetadataInput,
    actor: Principal = Depends(current_principal),
    db: Session = Depends(get_db),
):
    movie = db.get(Movie, movie_id)
    if not movie:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Movie not found")
    changed = sorted(data.model_fields_set - {"review_reference"})
    if "title" in data.model_fields_set and data.title is not None:
        movie.title = data.title
    if "description" in data.model_fields_set and data.description is not None:
        movie.description = data.description
    if "release_year" in data.model_fields_set:
        movie.release_year = data.release_year
    if "language_code" in data.model_fields_set:
        if data.language_code and not db.get(Language, data.language_code):
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Unknown language code")
        movie.language_code = data.language_code
    if "genres" in data.model_fields_set:
        movie.normalized_genres = _genres(db, data.genres)
        movie.genres = ",".join(genre.name for genre in movie.normalized_genres)
    if "cast" in data.model_fields_set or "directors" in data.model_fields_set:
        names = [(name, "actor") for name in data.cast] + [(name, "director") for name in data.directors]
        movie.credit_links = _credits(db, names)
    if "content_rating" in data.model_fields_set:
        if data.content_rating is not None and data.review_reference is None:
            raise HTTPException(
                status.HTTP_422_UNPROCESSABLE_CONTENT,
                "An age rating requires a written editorial review reference",
            )
        movie.content_rating = data.content_rating
        movie.review_reference = data.review_reference if data.content_rating is not None else None
    elif "review_reference" in data.model_fields_set:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Include a content rating with its review")
    _audit(db, actor, "movie.metadata.update", "movie", movie.id, updated_fields=changed)
    db.commit()
    return {"id": movie.id, "updated_fields": changed}


@admin.post(
    "/series",
    response_model=SeriesPublic,
    status_code=201,
    dependencies=[Depends(require_permission("catalog:manage")), Depends(trusted_origin)],
)
def create_series(
    data: SeriesInput,
    response: Response,
    actor: Principal = Depends(current_principal),
    db: Session = Depends(get_db),
):
    if data.language_code and not db.get(Language, data.language_code):
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Unknown language code")
    series = Series(
        title=data.title,
        description=data.description,
        release_year=data.release_year,
        language_code=data.language_code,
        enabled=data.enabled,
    )
    db.add(series)
    db.flush()
    series.normalized_genres = _genres(db, data.genres)
    _audit(db, actor, "series.create", "series", series.id, title=series.title)
    db.commit()
    db.refresh(series)
    response.headers["Cache-Control"] = "no-store"
    return _series_public(db, series, None)


@admin.patch(
    "/series/{series_id}",
    response_model=SeriesPublic,
    dependencies=[Depends(require_permission("catalog:manage")), Depends(trusted_origin)],
)
def update_series(
    series_id: str,
    data: SeriesInput,
    response: Response,
    actor: Principal = Depends(current_principal),
    db: Session = Depends(get_db),
):
    series = _editable_series(db, series_id)
    if data.language_code and not db.get(Language, data.language_code):
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Unknown language code")
    series.title, series.description = data.title, data.description
    series.release_year, series.language_code, series.enabled = (
        data.release_year,
        data.language_code,
        data.enabled,
    )
    series.normalized_genres = _genres(db, data.genres)
    _audit(
        db, actor, "series.update", "series", series.id, title=series.title, enabled=series.enabled
    )
    db.commit()
    response.headers["Cache-Control"] = "no-store"
    return _series_public(db, series, None)


@admin.delete(
    "/series/{series_id}",
    dependencies=[Depends(require_permission("catalog:manage")), Depends(trusted_origin)],
)
def delete_series(
    series_id: str, actor: Principal = Depends(current_principal), db: Session = Depends(get_db)
):
    series = _editable_series(db, series_id)
    _audit(db, actor, "series.delete", "series", series.id, title=series.title)
    db.delete(series)
    db.commit()
    return {"ok": True}


@admin.post(
    "/series/{series_id}/seasons",
    status_code=201,
    dependencies=[Depends(require_permission("catalog:manage")), Depends(trusted_origin)],
)
def create_season(
    series_id: str,
    data: SeasonInput,
    actor: Principal = Depends(current_principal),
    db: Session = Depends(get_db),
):
    _editable_series(db, series_id)
    season = Season(series_id=series_id, number=data.number, title=data.title)
    db.add(season)
    try:
        db.flush()
        _audit(
            db,
            actor,
            "season.create",
            "season",
            season.id,
            number=season.number,
            series_id=series_id,
        )
        db.commit()
    except IntegrityError as error:
        db.rollback()
        raise HTTPException(
            status.HTTP_409_CONFLICT, "That season number already exists"
        ) from error
    return {"id": season.id, "series_id": series_id, "number": season.number, "title": season.title}


@admin.post(
    "/seasons/{season_id}/episodes",
    response_model=EpisodePublic,
    status_code=201,
    dependencies=[Depends(require_permission("catalog:manage")), Depends(trusted_origin)],
)
def create_episode(
    season_id: str,
    data: EpisodeInput,
    actor: Principal = Depends(current_principal),
    db: Session = Depends(get_db),
):
    season = db.get(Season, season_id)
    movie = db.get(Movie, data.movie_id)
    if not season or not movie:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Season or source record not found")
    if movie.kind != "film" or movie.verification_status == VerificationStatus.VERIFIED:
        raise HTTPException(
            status.HTTP_409_CONFLICT, "Only an unlinked, unpublished source record may be added"
        )
    movie.kind = "episode"
    episode = Episode(
        season_id=season.id,
        movie_id=movie.id,
        number=data.number,
        title=data.title,
        description=data.description,
    )
    db.add(episode)
    try:
        db.flush()
        _audit(
            db,
            actor,
            "episode.create",
            "episode",
            episode.id,
            movie_id=movie.id,
            number=episode.number,
        )
        db.commit()
    except IntegrityError as error:
        db.rollback()
        raise HTTPException(
            status.HTTP_409_CONFLICT, "Episode, movie, or season number already linked"
        ) from error
    return EpisodePublic(
        id=episode.id,
        series_id=season.series_id,
        series_title=db.get(Series, season.series_id).title,
        season_id=season.id,
        season_number=season.number,
        season_title=season.title,
        number=episode.number,
        title=episode.title,
        description=episode.description,
        movie_id=movie.id,
        duration_seconds=movie.duration_seconds,
    )


@admin.patch(
    "/episodes/{episode_id}",
    response_model=EpisodePublic,
    dependencies=[Depends(require_permission("catalog:manage")), Depends(trusted_origin)],
)
def update_episode(
    episode_id: str,
    data: EpisodeUpdate,
    actor: Principal = Depends(current_principal),
    db: Session = Depends(get_db),
):
    episode = db.get(Episode, episode_id)
    target = db.get(Season, data.season_id)
    movie = db.get(Movie, episode.movie_id) if episode else None
    if not episode or not target or not movie:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Episode or target season not found")
    old_series = db.get(Season, episode.season_id).series_id
    if target.series_id != old_series:
        raise HTTPException(status.HTTP_409_CONFLICT, "An episode cannot be moved between series")
    episode.season_id, episode.number = target.id, data.number
    episode.title, episode.description = data.title, data.description
    try:
        _audit(
            db,
            actor,
            "episode.update",
            "episode",
            episode.id,
            season_id=target.id,
            number=episode.number,
        )
        db.commit()
    except IntegrityError as error:
        db.rollback()
        raise HTTPException(
            status.HTTP_409_CONFLICT, "That episode number already exists"
        ) from error
    return EpisodePublic(
        id=episode.id,
        season_id=target.id,
        season_number=target.number,
        number=episode.number,
        title=episode.title,
        description=episode.description,
        movie_id=movie.id,
        duration_seconds=movie.duration_seconds,
    )


@admin.delete(
    "/episodes/{episode_id}",
    dependencies=[Depends(require_permission("catalog:manage")), Depends(trusted_origin)],
)
def delete_episode(
    episode_id: str, actor: Principal = Depends(current_principal), db: Session = Depends(get_db)
):
    episode = db.get(Episode, episode_id)
    if not episode:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Episode not found")
    _audit(db, actor, "episode.delete", "episode", episode.id, movie_id=episode.movie_id)
    db.delete(episode)
    db.commit()
    return {"ok": True}
