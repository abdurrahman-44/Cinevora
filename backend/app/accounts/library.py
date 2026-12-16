from datetime import UTC, timedelta

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy import and_, delete, func, literal, select, union_all
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.accounts.library_schemas import (
    EpisodeProgress,
    LibraryMoviePublic,
    LibrarySeriesPublic,
    ProgressInput,
    ProgressItem,
    ProgressResponse,
    ProgressState,
    SeasonProgress,
    SeriesProgress,
    WatchlistItem,
    WatchlistResponse,
    WatchlistState,
)
from app.accounts.models import (
    PlaybackProgress,
    SeriesWatchlistEntry,
    ViewerProfile,
    WatchlistEntry,
    utcnow,
)
from app.accounts.profiles import accessible_profile
from app.accounts.security import Principal, current_principal, trusted_origin
from app.catalog import repository
from app.catalog.models import Episode, Movie, Season, Series
from app.db import get_db

router = APIRouter(prefix="/profiles/{profile_id}", tags=["viewer library"])


def _movie_public(movie: Movie) -> LibraryMoviePublic:
    genres = [genre.name for genre in movie.normalized_genres]
    if not genres:
        genres = [name for name in movie.genres.split(",") if name]
    return LibraryMoviePublic(
        id=movie.id,
        title=movie.title,
        description=movie.description,
        release_year=movie.release_year,
        genres=genres,
        language_code=movie.language_code,
        duration_seconds=movie.duration_seconds,
        kind=movie.kind,
        poster_url=movie.poster_url,
        license_type=movie.license_type,
        license_url=movie.license_url,
        attribution=movie.attribution,
    )


def _progress_state(progress: PlaybackProgress) -> ProgressState:
    return ProgressState(
        movie_id=progress.movie_id,
        current_time=progress.current_time,
        duration=progress.duration,
        completed=progress.completed,
        last_watched_at=progress.last_watched_at,
        updated_at=progress.updated_at,
    )


def _series_public(series: Series) -> LibrarySeriesPublic:
    return LibrarySeriesPublic(
        id=series.id,
        title=series.title,
        description=series.description,
        release_year=series.release_year,
        genres=[genre.name for genre in series.normalized_genres],
        language_code=series.language_code,
    )


def _profile(profile_id: str, principal: Principal, db: Session) -> ViewerProfile:
    return accessible_profile(profile_id, principal, db)


@router.get("/watchlist", response_model=WatchlistResponse)
def list_watchlist(
    profile_id: str,
    response: Response,
    offset: int = Query(default=0, ge=0),
    limit: int = Query(default=24, ge=1, le=100),
    principal: Principal = Depends(current_principal),
    db: Session = Depends(get_db),
):
    profile = _profile(profile_id, principal, db)
    response.headers["Cache-Control"] = "no-store"
    movies = (
        select(WatchlistEntry.movie_id.label("resource_id"), literal("movie").label("resource_type"),
               WatchlistEntry.added_at.label("added_at"), WatchlistEntry.id.label("entry_id"))
        .join(Movie, Movie.id == WatchlistEntry.movie_id)
        .where(WatchlistEntry.profile_id == profile.id, *repository.verified_movie_conditions(profile.age_limit))
    )
    series = (
        select(SeriesWatchlistEntry.series_id.label("resource_id"), literal("series").label("resource_type"),
               SeriesWatchlistEntry.added_at.label("added_at"), SeriesWatchlistEntry.id.label("entry_id"))
        .join(Series, Series.id == SeriesWatchlistEntry.series_id)
        .where(SeriesWatchlistEntry.profile_id == profile.id, *repository.verified_series_conditions(profile.age_limit))
    )
    entries = union_all(movies, series).subquery()
    total = db.scalar(select(func.count()).select_from(entries)) or 0
    rows = db.execute(
        select(entries).order_by(entries.c.added_at.desc(), entries.c.entry_id).offset(offset).limit(limit)
    ).all()
    items = []
    for row in rows:
        if row.resource_type == "movie":
            movie = db.get(Movie, row.resource_id)
            if movie:
                items.append(WatchlistItem(movie=_movie_public(movie), added_at=row.added_at))
        else:
            item = db.get(Series, row.resource_id)
            if item:
                items.append(WatchlistItem(series=_series_public(item), added_at=row.added_at))
    return WatchlistResponse(
        items=items,
        total=total,
        offset=offset,
        limit=limit,
    )


@router.get("/watchlist/{movie_id}", response_model=WatchlistState)
def watchlist_state(
    profile_id: str,
    movie_id: str,
    response: Response,
    principal: Principal = Depends(current_principal),
    db: Session = Depends(get_db),
):
    profile = _profile(profile_id, principal, db)
    response.headers["Cache-Control"] = "no-store"
    if repository.get_verified_movie(db, movie_id, profile.age_limit) is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Movie not found")
    saved = db.scalar(
        select(WatchlistEntry.id).where(
            WatchlistEntry.profile_id == profile.id,
            WatchlistEntry.movie_id == movie_id,
        )
    )
    return WatchlistState(saved=saved is not None)


@router.put(
    "/watchlist/{movie_id}",
    response_model=WatchlistState,
    dependencies=[Depends(trusted_origin)],
)
def add_watchlist(
    profile_id: str,
    movie_id: str,
    response: Response,
    principal: Principal = Depends(current_principal),
    db: Session = Depends(get_db),
):
    profile = _profile(profile_id, principal, db)
    response.headers["Cache-Control"] = "no-store"
    if repository.get_verified_movie(db, movie_id, profile.age_limit) is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Movie not found")
    existing = db.scalar(
        select(WatchlistEntry).where(
            WatchlistEntry.profile_id == profile.id,
            WatchlistEntry.movie_id == movie_id,
        )
    )
    if existing is None:
        db.add(WatchlistEntry(profile_id=profile.id, movie_id=movie_id))
        try:
            db.commit()
        except IntegrityError:
            db.rollback()
            existing = db.scalar(
                select(WatchlistEntry).where(
                    WatchlistEntry.profile_id == profile.id,
                    WatchlistEntry.movie_id == movie_id,
                )
            )
            if existing is None:
                raise
    return WatchlistState(saved=True)


@router.delete(
    "/watchlist/{movie_id}",
    response_model=WatchlistState,
    dependencies=[Depends(trusted_origin)],
)
def remove_watchlist(
    profile_id: str,
    movie_id: str,
    response: Response,
    principal: Principal = Depends(current_principal),
    db: Session = Depends(get_db),
):
    profile = _profile(profile_id, principal, db)
    response.headers["Cache-Control"] = "no-store"
    db.execute(
        delete(WatchlistEntry).where(
            WatchlistEntry.profile_id == profile.id,
            WatchlistEntry.movie_id == movie_id,
        )
    )
    db.commit()
    return WatchlistState(saved=False)


@router.get("/series-watchlist/{series_id}", response_model=WatchlistState)
def series_watchlist_state(
    profile_id: str,
    series_id: str,
    response: Response,
    principal: Principal = Depends(current_principal),
    db: Session = Depends(get_db),
):
    profile = _profile(profile_id, principal, db)
    response.headers["Cache-Control"] = "no-store"
    if repository.get_verified_series(db, series_id, profile.age_limit) is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Series not found")
    saved = db.scalar(
        select(SeriesWatchlistEntry.id).where(
            SeriesWatchlistEntry.profile_id == profile.id,
            SeriesWatchlistEntry.series_id == series_id,
        )
    )
    return WatchlistState(saved=saved is not None)


@router.put(
    "/series-watchlist/{series_id}", response_model=WatchlistState,
    dependencies=[Depends(trusted_origin)],
)
def add_series_watchlist(
    profile_id: str,
    series_id: str,
    response: Response,
    principal: Principal = Depends(current_principal),
    db: Session = Depends(get_db),
):
    profile = _profile(profile_id, principal, db)
    response.headers["Cache-Control"] = "no-store"
    if repository.get_verified_series(db, series_id, profile.age_limit) is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Series not found")
    existing = db.scalar(
        select(SeriesWatchlistEntry).where(
            SeriesWatchlistEntry.profile_id == profile.id,
            SeriesWatchlistEntry.series_id == series_id,
        )
    )
    if existing is None:
        db.add(SeriesWatchlistEntry(profile_id=profile.id, series_id=series_id))
        try:
            db.commit()
        except IntegrityError:
            db.rollback()
            existing = db.scalar(
                select(SeriesWatchlistEntry).where(
                    SeriesWatchlistEntry.profile_id == profile.id,
                    SeriesWatchlistEntry.series_id == series_id,
                )
            )
            if existing is None:
                raise
    return WatchlistState(saved=True)


@router.delete(
    "/series-watchlist/{series_id}", response_model=WatchlistState,
    dependencies=[Depends(trusted_origin)],
)
def remove_series_watchlist(
    profile_id: str,
    series_id: str,
    response: Response,
    principal: Principal = Depends(current_principal),
    db: Session = Depends(get_db),
):
    profile = _profile(profile_id, principal, db)
    response.headers["Cache-Control"] = "no-store"
    db.execute(
        delete(SeriesWatchlistEntry).where(
            SeriesWatchlistEntry.profile_id == profile.id,
            SeriesWatchlistEntry.series_id == series_id,
        )
    )
    db.commit()
    return WatchlistState(saved=False)


@router.get("/series-progress/{series_id}", response_model=SeriesProgress)
def series_progress(
    profile_id: str,
    series_id: str,
    response: Response,
    principal: Principal = Depends(current_principal),
    db: Session = Depends(get_db),
):
    profile = _profile(profile_id, principal, db)
    response.headers["Cache-Control"] = "no-store"
    if repository.get_verified_series(db, series_id, profile.age_limit) is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Series not found")
    rows = db.execute(
        select(Season.id, Movie.id, PlaybackProgress, Movie.duration_seconds)
        .join(Episode, Episode.season_id == Season.id)
        .join(Movie, Movie.id == Episode.movie_id)
        .outerjoin(PlaybackProgress, and_(
            PlaybackProgress.movie_id == Movie.id, PlaybackProgress.profile_id == profile.id,
        ))
        .where(Season.series_id == series_id, *repository.verified_movie_conditions(profile.age_limit))
        .order_by(Season.number, Episode.number)
    ).all()
    seasons: dict[str, list[EpisodeProgress]] = {}
    for season_id, movie_id, progress, duration in rows:
        seasons.setdefault(season_id, []).append(EpisodeProgress(
            movie_id=movie_id,
            current_time=progress.current_time if progress else 0,
            duration=progress.duration if progress else duration or 0,
            completed=progress.completed if progress else False,
        ))
    return SeriesProgress(series_id=series_id, seasons=[
        SeasonProgress(season_id=season_id, total=len(items),
                       completed=sum(item.completed for item in items), episodes=items)
        for season_id, items in seasons.items()
    ])


@router.get("/progress", response_model=ProgressResponse)
def list_progress(
    profile_id: str,
    response: Response,
    continue_watching: bool = False,
    offset: int = Query(default=0, ge=0),
    limit: int = Query(default=24, ge=1, le=100),
    principal: Principal = Depends(current_principal),
    db: Session = Depends(get_db),
):
    profile = _profile(profile_id, principal, db)
    response.headers["Cache-Control"] = "no-store"
    conditions = [PlaybackProgress.profile_id == profile.id, *repository.verified_movie_conditions(profile.age_limit)]
    if continue_watching:
        conditions.extend((PlaybackProgress.completed.is_(False), PlaybackProgress.current_time >= 2))
    base = select(PlaybackProgress).join(Movie, Movie.id == PlaybackProgress.movie_id).where(*conditions)
    total = db.scalar(select(func.count()).select_from(base.subquery())) or 0
    rows = db.execute(
        select(PlaybackProgress, Movie)
        .join(Movie, Movie.id == PlaybackProgress.movie_id)
        .where(*conditions)
        .order_by(PlaybackProgress.last_watched_at.desc(), PlaybackProgress.id)
        .offset(offset)
        .limit(limit)
    ).all()
    items = [
        ProgressItem(**_progress_state(progress).model_dump(), movie=_movie_public(movie))
        for progress, movie in rows
    ]
    return ProgressResponse(items=items, total=total, offset=offset, limit=limit)


@router.get("/progress/{movie_id}", response_model=ProgressState | None)
def get_progress(
    profile_id: str,
    movie_id: str,
    response: Response,
    principal: Principal = Depends(current_principal),
    db: Session = Depends(get_db),
):
    profile = _profile(profile_id, principal, db)
    response.headers["Cache-Control"] = "no-store"
    if repository.get_verified_movie(db, movie_id, profile.age_limit) is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Movie not found")
    progress = db.scalar(
        select(PlaybackProgress).where(
            PlaybackProgress.profile_id == profile.id,
            PlaybackProgress.movie_id == movie_id,
        )
    )
    return _progress_state(progress) if progress else None


@router.put(
    "/progress/{movie_id}",
    response_model=ProgressState,
    dependencies=[Depends(trusted_origin)],
)
def save_progress(
    profile_id: str,
    movie_id: str,
    data: ProgressInput,
    response: Response,
    principal: Principal = Depends(current_principal),
    db: Session = Depends(get_db),
):
    profile = _profile(profile_id, principal, db)
    response.headers["Cache-Control"] = "no-store"
    movie = repository.get_verified_movie(db, movie_id, profile.age_limit)
    if movie is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Movie not found")
    progress = db.scalar(
        select(PlaybackProgress).where(
            PlaybackProgress.profile_id == profile.id,
            PlaybackProgress.movie_id == movie_id,
        )
    )
    now = utcnow()
    if progress is not None:
        updated_at = progress.updated_at
        if updated_at.tzinfo is None:
            updated_at = updated_at.replace(tzinfo=UTC)
        if not data.flush and now - updated_at < timedelta(seconds=5):
            return _progress_state(progress)

    duration = data.duration if data.duration is not None and data.duration > 0 else movie.duration_seconds or 0
    if progress is not None and duration <= 0:
        duration = progress.duration
    current_time = min(data.current_time, duration) if duration > 0 else data.current_time
    completed = data.completed or (duration > 0 and current_time >= duration * 0.95)
    if completed and duration > 0:
        current_time = duration
    if progress is None:
        progress = PlaybackProgress(
            profile_id=profile.id,
            movie_id=movie_id,
            current_time=current_time,
            duration=duration,
            completed=completed,
            last_watched_at=now,
            updated_at=now,
        )
        db.add(progress)
    else:
        progress.current_time = current_time
        progress.duration = duration
        progress.completed = completed
        progress.last_watched_at = now
        progress.updated_at = now
    db.commit()
    db.refresh(progress)
    return _progress_state(progress)


@router.delete("/progress", dependencies=[Depends(trusted_origin)])
def clear_progress(
    profile_id: str,
    response: Response,
    principal: Principal = Depends(current_principal),
    db: Session = Depends(get_db),
):
    profile = _profile(profile_id, principal, db)
    response.headers["Cache-Control"] = "no-store"
    db.execute(delete(PlaybackProgress).where(PlaybackProgress.profile_id == profile.id))
    db.commit()
    return {"ok": True}


@router.delete("/progress/{movie_id}", dependencies=[Depends(trusted_origin)])
def remove_progress(
    profile_id: str,
    movie_id: str,
    response: Response,
    principal: Principal = Depends(current_principal),
    db: Session = Depends(get_db),
):
    profile = _profile(profile_id, principal, db)
    response.headers["Cache-Control"] = "no-store"
    db.execute(
        delete(PlaybackProgress).where(
            PlaybackProgress.profile_id == profile.id,
            PlaybackProgress.movie_id == movie_id,
        )
    )
    db.commit()
    return {"ok": True}
