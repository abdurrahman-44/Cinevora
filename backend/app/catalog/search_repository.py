from __future__ import annotations

from sqlalchemy import case, exists, func, or_, select, text
from sqlalchemy.orm import Session

from app.catalog import repository
from app.catalog.models import (
    Episode,
    Genre,
    Language,
    Movie,
    MovieCredit,
    MovieGenre,
    Person,
    Season,
    Series,
    SeriesGenre,
    VerificationStatus,
)
from app.catalog.schemas import SearchItem


def _escaped(value: str) -> str:
    return value.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


def _pattern(value: str) -> str:
    escaped = _escaped(value)
    return f"%{escaped}%"


def _full_text(column, term: str, dialect: str):
    if dialect != "postgresql":
        return None
    expression = (
        f"to_tsvector('simple', coalesce({column}, '') || ' ' || "
        f"coalesce({column.replace('title', 'description')}, '')) "
        "@@ websearch_to_tsquery('simple', :search_term)"
    )
    return text(expression).bindparams(search_term=term)


def _term_conditions(term: str, dialect: str, *, series: bool = False) -> tuple:
    pattern = _pattern(term)
    if series:
        conditions = [
            Series.title.ilike(pattern, escape="\\"),
            Series.description.ilike(pattern, escape="\\"),
            exists(
                select(SeriesGenre.series_id)
                .join(Genre, Genre.key == SeriesGenre.genre_key)
                .where(
                    SeriesGenre.series_id == Series.id,
                    Genre.name.ilike(pattern, escape="\\"),
                )
            ),
        ]
        full_text = _full_text("series.title", term, dialect)
    else:
        conditions = [
            Movie.title.ilike(pattern, escape="\\"),
            Movie.description.ilike(pattern, escape="\\"),
            Movie.genres.ilike(pattern, escape="\\"),
            exists(
                select(MovieGenre.movie_id)
                .join(Genre, Genre.key == MovieGenre.genre_key)
                .where(
                    MovieGenre.movie_id == Movie.id,
                    Genre.name.ilike(pattern, escape="\\"),
                )
            ),
            exists(
                select(MovieCredit.movie_id)
                .join(Person, Person.id == MovieCredit.person_id)
                .where(
                    MovieCredit.movie_id == Movie.id,
                    Person.name.ilike(pattern, escape="\\"),
                )
            ),
        ]
        full_text = _full_text("movies.title", term, dialect)
    if full_text is not None:
        conditions.append(full_text)
    return (or_(*conditions),)


def _film_conditions(
    *, term: str, genre: str | None, language_code: str | None, year_from: int | None,
    year_to: int | None, min_runtime: float | None, max_runtime: float | None,
    age_limit: str | None, dialect: str,
) -> tuple:
    conditions = [
        Movie.kind == "film",
        Movie.verification_status == VerificationStatus.VERIFIED,
        Movie.verified_at.is_not(None),
        *repository._rating_conditions(age_limit),
        *repository._publication_evidence_complete(),
    ]
    if term:
        conditions.extend(_term_conditions(term, dialect))
    if genre:
        pattern = _pattern(genre.strip())
        conditions.append(
            or_(
                exists(
                    select(MovieGenre.movie_id)
                    .join(Genre, Genre.key == MovieGenre.genre_key)
                    .where(
                        MovieGenre.movie_id == Movie.id,
                        Genre.key == genre.strip().casefold(),
                    )
                ),
                Movie.genres.ilike(pattern, escape="\\"),
            )
        )
    if language_code:
        conditions.append(Movie.language_code == language_code)
    if year_from is not None:
        conditions.append(Movie.release_year >= year_from)
    if year_to is not None:
        conditions.append(Movie.release_year <= year_to)
    if min_runtime is not None:
        conditions.extend((Movie.duration_seconds.is_not(None), Movie.duration_seconds >= min_runtime * 60))
    if max_runtime is not None:
        conditions.extend((Movie.duration_seconds.is_not(None), Movie.duration_seconds <= max_runtime * 60))
    return tuple(conditions)


def _series_conditions(
    *, term: str, genre: str | None, language_code: str | None, year_from: int | None,
    year_to: int | None, min_runtime: float | None, max_runtime: float | None,
    age_limit: str | None, dialect: str,
) -> tuple:
    playable_episode = exists(
        select(Episode.id)
        .join(Season, Episode.season_id == Season.id)
        .join(Movie, Episode.movie_id == Movie.id)
        .where(
            Season.series_id == Series.id,
            Movie.kind == "episode",
            Movie.verification_status == VerificationStatus.VERIFIED,
            Movie.verified_at.is_not(None),
            *repository._rating_conditions(age_limit),
            *repository._publication_evidence_complete(),
            *(
                [Movie.duration_seconds.is_not(None)]
                if min_runtime is not None or max_runtime is not None
                else []
            ),
            *(
                [Movie.duration_seconds >= min_runtime * 60]
                if min_runtime is not None
                else []
            ),
            *(
                [Movie.duration_seconds <= max_runtime * 60]
                if max_runtime is not None
                else []
            ),
        )
    )
    conditions = [Series.enabled.is_(True), playable_episode]
    if term:
        conditions.extend(_term_conditions(term, dialect, series=True))
    if genre:
        conditions.append(
            exists(
                select(SeriesGenre.series_id)
                .join(Genre, Genre.key == SeriesGenre.genre_key)
                .where(
                    SeriesGenre.series_id == Series.id,
                    Genre.key == genre.strip().casefold(),
                )
            )
        )
    if language_code:
        conditions.append(Series.language_code == language_code)
    if year_from is not None:
        conditions.append(Series.release_year >= year_from)
    if year_to is not None:
        conditions.append(Series.release_year <= year_to)
    return tuple(conditions)


def _sql_order(column, term: str, sort: str):
    title = func.lower(column)
    if sort == "year_desc":
        return (column.table.c.release_year.desc().nullslast(), title.asc())
    if sort == "year_asc":
        return (column.table.c.release_year.asc().nullslast(), title.asc())
    if sort == "duration_asc":
        return (Movie.duration_seconds.asc().nullslast(), title.asc())
    if sort == "duration_desc":
        return (Movie.duration_seconds.desc().nullslast(), title.asc())
    if sort == "relevance" and term:
        exact = term.casefold()
        pattern = f"{_escaped(term)}%"
        contains = _pattern(term)
        rank = case(
            (title == exact, 0),
            (title.like(pattern, escape="\\"), 1),
            (title.like(contains, escape="\\"), 2),
            else_=3,
        )
        return (rank.asc(), title.asc())
    return (title.asc(),)


def _series_order(term: str, sort: str):
    if sort in {"year_desc", "year_asc"}:
        direction = Series.release_year.desc().nullslast() if sort == "year_desc" else Series.release_year.asc().nullslast()
        return (direction, func.lower(Series.title).asc())
    if sort == "relevance" and term:
        exact = term.casefold()
        pattern = f"{_escaped(term)}%"
        contains = _pattern(term)
        return (
            case(
                (func.lower(Series.title) == exact, 0),
                (func.lower(Series.title).like(pattern, escape="\\"), 1),
                (func.lower(Series.title).like(contains, escape="\\"), 2),
                else_=3,
            ).asc(),
            func.lower(Series.title).asc(),
        )
    return (func.lower(Series.title).asc(),)


def _film_item(movie: Movie) -> SearchItem:
    genres = [genre.name for genre in movie.normalized_genres]
    if not genres:
        genres = [genre.strip() for genre in movie.genres.split(",") if genre.strip()]
    return SearchItem(
        id=movie.id,
        kind="film",
        title=movie.title,
        description=movie.description,
        release_year=movie.release_year,
        genres=genres,
        language_code=movie.language_code,
        duration_seconds=movie.duration_seconds,
        content_rating=movie.content_rating,
        poster_url=movie.poster_url,
        license_type=movie.license_type,
        license_url=movie.license_url,
        rights_holder=movie.rights_holder,
        attribution=movie.attribution,
        cast=[link.person.name for link in movie.credit_links if link.role == "actor"],
        directors=[link.person.name for link in movie.credit_links if link.role == "director"],
    )


def _series_item(series: Series) -> SearchItem:
    return SearchItem(
        id=series.id,
        kind="series",
        title=series.title,
        description=series.description,
        release_year=series.release_year,
        genres=[genre.name for genre in series.normalized_genres],
        language_code=series.language_code,
    )


def _python_key(item: SearchItem, term: str, sort: str):
    title = item.title.casefold()
    if sort == "year_desc":
        return (item.release_year is None, -(item.release_year or 0), title, item.kind)
    if sort == "year_asc":
        return (item.release_year is None, item.release_year or 0, title, item.kind)
    if sort == "duration_asc":
        return (item.duration_seconds is None, item.duration_seconds or 0, title, item.kind)
    if sort == "duration_desc":
        return (item.duration_seconds is None, -(item.duration_seconds or 0), title, item.kind)
    if sort == "relevance" and term:
        if title == term.casefold():
            rank = 0
        elif title.startswith(term.casefold()):
            rank = 1
        elif term.casefold() in title:
            rank = 2
        else:
            rank = 3
        return (rank, title, item.kind)
    return (title, item.kind)


def search_catalog(
    session: Session,
    *,
    term: str = "",
    content_type: str = "all",
    genre: str | None = None,
    language_code: str | None = None,
    year_from: int | None = None,
    year_to: int | None = None,
    min_runtime: float | None = None,
    max_runtime: float | None = None,
    age_limit: str | None = None,
    sort: str = "relevance",
    offset: int = 0,
    limit: int = 24,
) -> tuple[list[SearchItem], int]:
    dialect = session.get_bind().dialect.name
    films: list[Movie] = []
    series_rows: list[Series] = []
    total_films = 0
    total_series = 0
    fetch_count = offset + limit
    if content_type in {"all", "film"}:
        conditions = _film_conditions(
            term=term,
            genre=genre,
            language_code=language_code,
            year_from=year_from,
            year_to=year_to,
            min_runtime=min_runtime,
            max_runtime=max_runtime,
            age_limit=age_limit,
            dialect=dialect,
        )
        total_films = session.scalar(select(func.count(Movie.id)).where(*conditions)) or 0
        films = list(
            session.scalars(
                select(Movie)
                .where(*conditions)
                .order_by(*_sql_order(Movie.title, term, sort))
                .limit(fetch_count)
            )
        )
    if content_type in {"all", "series"}:
        conditions = _series_conditions(
            term=term,
            genre=genre,
            language_code=language_code,
            year_from=year_from,
            year_to=year_to,
            min_runtime=min_runtime,
            max_runtime=max_runtime,
            age_limit=age_limit,
            dialect=dialect,
        )
        total_series = session.scalar(select(func.count(Series.id)).where(*conditions)) or 0
        series_rows = list(
            session.scalars(
                select(Series)
                .where(*conditions)
                .order_by(*_series_order(term, sort))
                .limit(fetch_count)
            )
        )
    items = [_film_item(movie) for movie in films] + [_series_item(series) for series in series_rows]
    items.sort(key=lambda item: _python_key(item, term, sort))
    return items[offset : offset + limit], total_films + total_series


def search_options(session: Session, *, age_limit: str | None = None) -> dict:
    visible_films = select(Movie.id).where(
        Movie.kind == "film",
        Movie.verification_status == VerificationStatus.VERIFIED,
        Movie.verified_at.is_not(None),
        *repository._rating_conditions(age_limit),
        *repository._publication_evidence_complete(),
    )
    playable_series = _series_conditions(
        term="",
        genre=None,
        language_code=None,
        year_from=None,
        year_to=None,
        min_runtime=None,
        max_runtime=None,
        age_limit=age_limit,
        dialect=session.get_bind().dialect.name,
    )
    visible_series = select(Series.id).where(*playable_series)
    genre_names = set(
        session.scalars(
            select(Genre.name)
            .join(MovieGenre, MovieGenre.genre_key == Genre.key)
            .where(MovieGenre.movie_id.in_(visible_films))
        ).all()
    )
    genre_names.update(
        session.scalars(
            select(Genre.name)
            .join(SeriesGenre, SeriesGenre.genre_key == Genre.key)
            .where(SeriesGenre.series_id.in_(visible_series))
        ).all()
    )
    language_codes = set(
        session.scalars(select(Movie.language_code).where(Movie.id.in_(visible_films))).all()
    )
    language_codes.update(
        session.scalars(select(Series.language_code).where(Series.id.in_(visible_series))).all()
    )
    language_codes.discard(None)
    languages = list(
        session.scalars(
            select(Language)
            .where(Language.code.in_(language_codes))
            .order_by(Language.name)
        ).all()
    )
    years = list(
        session.execute(
            select(Movie.release_year).where(Movie.id.in_(visible_films), Movie.release_year.is_not(None))
        ).scalars().all()
    ) + list(
        session.execute(
            select(Series.release_year).where(Series.id.in_(visible_series), Series.release_year.is_not(None))
        ).scalars().all()
    )
    runtime_max = session.scalar(
        select(func.max(Movie.duration_seconds)).where(Movie.id.in_(visible_films))
    )
    return {
        "genres": sorted(genre_names, key=str.casefold),
        "languages": [{"code": language.code, "name": language.name} for language in languages],
        "year_min": min(years) if years else None,
        "year_max": max(years) if years else None,
        "runtime_max_minutes": round(runtime_max / 60) if runtime_max else None,
    }
