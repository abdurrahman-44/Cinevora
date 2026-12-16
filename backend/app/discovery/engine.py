"""Catalog grounded recommendations using profile activity and public metadata."""

import math
import re
from collections import Counter
from dataclasses import dataclass
from datetime import timedelta

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session, aliased

from app.accounts.models import MovieRating, PlaybackProgress, ViewerProfile, utcnow
from app.catalog import repository
from app.catalog.models import Language, Movie
from app.discovery.schemas import FinderIntent, RecommendationTitle

_STOP = {
    "a", "an", "the", "and", "or", "of", "to", "in", "for", "with", "on", "at", "is",
    "are", "me", "my", "movie", "movies", "film", "films", "find", "show", "recommend",
    "please", "something", "want", "like", "under", "less", "than", "minutes", "minute",
    "min", "shorter", "longer", "family", "friendly", "watch", "watched", "unwatched",
    "about", "from", "that", "this",
}


def tokens(text: str) -> set[str]:
    return {word for word in re.findall(r"[^\W_]+", text.casefold()) if len(word) > 2 and word not in _STOP}


def genres(movie: Movie) -> list[str]:
    return [item.name for item in movie.normalized_genres] or [
        item.strip() for item in movie.genres.split(",") if item.strip()
    ]


def credits(movie: Movie) -> set[str]:
    return {f"{link.role}:{link.person.name.casefold()}" for link in movie.credit_links}


@dataclass
class Snapshot:
    movies: list[Movie]
    profile: ViewerProfile | None
    watched: dict[str, PlaybackProgress]
    own_ratings: dict[str, int]
    ratings: dict[str, tuple[float, int]]
    popular: dict[str, int]
    trending: dict[str, int]
    anchors: list[tuple[Movie, float]]
    language_names: dict[str, str]
    collaborative: dict[str, tuple[int, str]]


def snapshot(db: Session, profile: ViewerProfile | None) -> Snapshot:
    age = profile.age_limit if profile else None
    movies = list(db.scalars(select(Movie).where(
        Movie.kind == "film", *repository.verified_movie_conditions(age)
    ).order_by(Movie.created_at.desc(), Movie.id)))
    ratings = {
        movie_id: (float(average), count)
        for movie_id, average, count in db.execute(
            select(MovieRating.movie_id, func.avg(MovieRating.rating), func.count())
            .group_by(MovieRating.movie_id)
        )
    }
    activity = or_(PlaybackProgress.current_time >= 2, PlaybackProgress.completed.is_(True))
    popular = dict(db.execute(select(PlaybackProgress.movie_id, func.count())
                              .where(activity).group_by(PlaybackProgress.movie_id)).all())
    trending = dict(db.execute(select(PlaybackProgress.movie_id, func.count())
                               .where(activity, PlaybackProgress.last_watched_at >= utcnow() - timedelta(days=7))
                               .group_by(PlaybackProgress.movie_id)).all())
    watched: dict[str, PlaybackProgress] = {}
    own_ratings: dict[str, int] = {}
    anchors: list[tuple[Movie, float]] = []
    if profile:
        watched = {row.movie_id: row for row in db.scalars(
            select(PlaybackProgress).where(PlaybackProgress.profile_id == profile.id)
            .order_by(PlaybackProgress.last_watched_at.desc())
        )}
        own_ratings = dict(db.execute(select(MovieRating.movie_id, MovieRating.rating)
                                      .where(MovieRating.profile_id == profile.id)).all())
        weights = {key: (1.0 if row.completed else 0.4) for key, row in watched.items()
                   if row.completed or row.current_time >= 2}
        for key, rating in own_ratings.items():
            weights[key] = (rating - 3) * 1.5
        if len(weights) > 100:
            weights = dict(list(weights.items())[:100])
        if weights:
            visible = db.scalars(select(Movie).where(
                Movie.id.in_(weights), *repository.verified_movie_conditions(age)
            ))
            anchors = [(movie, weights[movie.id]) for movie in visible if weights[movie.id]]
    collaborative: dict[str, tuple[int, str]] = {}
    if profile and watched:
        viewers = db.scalar(select(func.count(func.distinct(PlaybackProgress.profile_id))).where(activity)) or 0
        seeds = {movie.id: movie.title for movie, weight in anchors if weight > 0 and movie.id in watched}
        if viewers >= 5 and seeds:
            other = aliased(PlaybackProgress)
            pairs = db.execute(
                select(other.movie_id, PlaybackProgress.movie_id, func.count(func.distinct(other.profile_id)))
                .select_from(PlaybackProgress)
                .join(other, other.profile_id == PlaybackProgress.profile_id)
                .where(PlaybackProgress.movie_id.in_(seeds), other.movie_id != PlaybackProgress.movie_id,
                       activity, or_(other.current_time >= 2, other.completed.is_(True)))
                .group_by(other.movie_id, PlaybackProgress.movie_id)
            ).all()
            for movie_id, seed_id, count in pairs:
                if count >= 3 and count > collaborative.get(movie_id, (0, ""))[0]:
                    collaborative[movie_id] = (count, seeds[seed_id])
    language_names = dict(db.execute(select(Language.code, Language.name)).all())
    return Snapshot(movies, profile, watched, own_ratings, ratings, popular, trending, anchors,
                    language_names, collaborative)


def title(movie: Movie, reasons: list[str]) -> RecommendationTitle:
    return RecommendationTitle(
        id=movie.id, title=movie.title, description=movie.description,
        release_year=movie.release_year, genres=genres(movie), language_code=movie.language_code,
        duration_seconds=movie.duration_seconds, poster_url=movie.poster_url,
        license_type=movie.license_type, license_url=movie.license_url,
        attribution=movie.attribution, reasons=reasons[:3],
    )


def rank(
    data: Snapshot, *, intent: FinderIntent | None = None, limit: int = 12,
    similar: Movie | None = None, exclude_completed: bool = False,
) -> list[RecommendationTitle]:
    intent = intent or FinderIntent()
    wanted = {genre.casefold() for genre in intent.genres}
    keywords = set().union(*(tokens(word) for word in intent.keywords)) if intent.keywords else set()
    preferred_genres = {value.casefold() for value in data.profile.genres} if data.profile else set()
    preferred_languages = {value.casefold() for value in data.profile.languages} if data.profile else set()
    anchors = [(similar, 3.0)] if similar else data.anchors
    affinity: Counter[str] = Counter()
    anchor_features = []
    for anchor, weight in anchors:
        anchor_genres = {value.casefold() for value in genres(anchor)}
        for genre in anchor_genres:
            affinity[genre] += weight
        anchor_features.append((anchor, weight, anchor_genres, credits(anchor), tokens(anchor.description)))

    results = []
    for order, movie in enumerate(data.movies):
        if similar and movie.id == similar.id:
            continue
        progress = data.watched.get(movie.id)
        if progress and ((intent.exclude_watched and (progress.completed or progress.current_time >= 2))
                         or (exclude_completed and progress.completed)):
            continue
        movie_genres = {value.casefold() for value in genres(movie)}
        if wanted and not wanted.issubset(movie_genres):
            continue
        if intent.language_code and movie.language_code != intent.language_code:
            continue
        if intent.max_runtime_minutes and (not movie.duration_seconds or
                movie.duration_seconds > intent.max_runtime_minutes * 60):
            continue
        if intent.family_friendly and movie.content_rating != "all":
            continue
        words = tokens(f"{movie.title} {movie.description} {' '.join(genres(movie))}")
        matched_words = keywords & words
        if keywords and not matched_words and not (wanted or intent.language_code or intent.family_friendly
                                                  or intent.max_runtime_minutes):
            continue
        score = len(matched_words) * 1.5
        reasons = []
        preferred = sorted(movie_genres & preferred_genres)
        if preferred:
            score += 3 * len(preferred)
            reasons.append(f"Matches your {preferred[0]} preference")
        if movie.language_code and (movie.language_code.casefold() in preferred_languages or
                data.language_names.get(movie.language_code, "").casefold() in preferred_languages):
            score += 2
            reasons.append("Matches a preferred language")
        score += sum(0.6 * max(-4, min(4, affinity[genre])) for genre in movie_genres)
        movie_credits = credits(movie)
        best = None
        best_value = 0.0
        for anchor, weight, anchor_genres, anchor_credits, anchor_words in anchor_features:
            overlap = len(movie_genres & anchor_genres) * 1.0 + len(movie_credits & anchor_credits) * 1.5
            overlap += min(2, len(words & anchor_words) * 0.2)
            value = overlap * weight
            if value > best_value:
                best, best_value = anchor, value
        score += min(8, best_value)
        if best is not None:
            reasons.append(f"Similar metadata to {best.title}")
        popularity = data.popular.get(movie.id, 0)
        if popularity:
            score += min(3, math.log1p(popularity)) * 0.5
            reasons.append("Watched by viewers")
        average, count = data.ratings.get(movie.id, (0, 0))
        if count:
            score += (average - 3) * 0.7
            if average >= 4:
                reasons.append("Highly rated by viewers")
        if movie.id in data.own_ratings:
            score += (data.own_ratings[movie.id] - 3) * 2
        if not similar and movie.id in data.collaborative:
            count, seed = data.collaborative[movie.id]
            score += min(3, math.log1p(count))
            reasons.append(f"Often watched with {seed}")
        if matched_words:
            reasons.insert(0, f"Matches your search: {min(matched_words)}")
        if wanted:
            reasons.insert(0, "Matches requested genre")
        if intent.family_friendly:
            reasons.append("Rated for all ages")
        results.append((score, -order, title(movie, reasons or ["Verified catalog title"])))
    results.sort(key=lambda item: (item[0], item[1]), reverse=True)
    return [item for _, _, item in results[:limit]]
