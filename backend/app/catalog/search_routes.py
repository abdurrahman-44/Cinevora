from datetime import UTC, datetime
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.accounts.profiles import selected_profile_age
from app.catalog.models import SearchPopularity
from app.catalog.schemas import (
    PopularSearch,
    SearchOptions,
    SearchResponse,
    SearchSuggestion,
)
from app.catalog.search_repository import search_catalog, search_options
from app.db import get_db

router = APIRouter(prefix="/search", tags=["search and discovery"])


def _normalized(term: str) -> str:
    return " ".join(term.split()).casefold()


def _record_popular_term(session: Session, term: str, items: list) -> None:
    key = _normalized(term)
    if not 2 <= len(key) <= 80:
        return
    public_match = any(
        key == item.title.casefold()
        or any(key == genre.casefold() for genre in item.genres)
        for item in items
    )
    if not public_match:
        return
    record = session.get(SearchPopularity, key)
    if record:
        record.search_count += 1
        record.last_searched_at = datetime.now(UTC)
    else:
        session.add(SearchPopularity(term=key, search_count=1, last_searched_at=datetime.now(UTC)))
    try:
        session.commit()
    except IntegrityError:
        # A simultaneous first search must not turn a successful search into a failure.
        session.rollback()


@router.get("", response_model=SearchResponse)
def search(
    request: Request,
    response: Response,
    q: str | None = Query(None, max_length=120),
    content_type: Literal["all", "film", "series"] = "all",
    genre: str | None = Query(None, min_length=1, max_length=60),
    language_code: str | None = Query(None, min_length=2, max_length=12),
    year_from: int | None = Query(None, ge=1880, le=2200),
    year_to: int | None = Query(None, ge=1880, le=2200),
    min_runtime: float | None = Query(None, ge=0, le=1000),
    max_runtime: float | None = Query(None, ge=0, le=1000),
    sort: Literal[
        "relevance", "title", "year_desc", "year_asc", "duration_asc", "duration_desc"
    ] = "relevance",
    offset: int = Query(0, ge=0, le=5000),
    limit: int = Query(24, ge=1, le=50),
    profile_id: str | None = Query(None),
    session: Session = Depends(get_db),
) -> SearchResponse:
    if year_from is not None and year_to is not None and year_from > year_to:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "year_from must not exceed year_to")
    if min_runtime is not None and max_runtime is not None and min_runtime > max_runtime:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "min_runtime must not exceed max_runtime")
    term = " ".join((q or "").split())
    age_limit = selected_profile_age(profile_id, request, session)
    response.headers["Cache-Control"] = (
        "private, no-store" if profile_id else "public, max-age=30, stale-while-revalidate=60"
    )
    items, total = search_catalog(
        session,
        term=term,
        content_type=content_type,
        genre=genre,
        language_code=language_code,
        year_from=year_from,
        year_to=year_to,
        min_runtime=min_runtime,
        max_runtime=max_runtime,
        age_limit=age_limit,
        sort=sort,
        offset=offset,
        limit=limit,
    )
    if term and offset == 0 and total:
        _record_popular_term(session, term, items)
    return SearchResponse(items=items, total=total, offset=offset, limit=limit)


@router.get("/suggestions", response_model=list[SearchSuggestion])
def suggestions(
    request: Request,
    response: Response,
    q: str = Query(min_length=2, max_length=80),
    profile_id: str | None = Query(None),
    session: Session = Depends(get_db),
) -> list[SearchSuggestion]:
    age_limit = selected_profile_age(profile_id, request, session)
    response.headers["Cache-Control"] = "private, no-store" if profile_id else "public, max-age=15"
    items, _ = search_catalog(
        session,
        term=" ".join(q.split()),
        age_limit=age_limit,
        sort="relevance",
        offset=0,
        limit=8,
    )
    return [SearchSuggestion(id=item.id, kind=item.kind, title=item.title) for item in items]


@router.get("/options", response_model=SearchOptions)
def options(
    request: Request,
    response: Response,
    profile_id: str | None = Query(None),
    session: Session = Depends(get_db),
) -> SearchOptions:
    age_limit = selected_profile_age(profile_id, request, session)
    response.headers["Cache-Control"] = "private, no-store" if profile_id else "public, max-age=300"
    return SearchOptions(**search_options(session, age_limit=age_limit))


@router.get("/popular", response_model=list[PopularSearch])
def popular_searches(
    response: Response,
    limit: int = Query(8, ge=1, le=20),
    session: Session = Depends(get_db),
) -> list[PopularSearch]:
    response.headers["Cache-Control"] = "public, max-age=60"
    records = session.scalars(
        select(SearchPopularity)
        .where(SearchPopularity.search_count >= 2)
        .order_by(SearchPopularity.search_count.desc(), SearchPopularity.last_searched_at.desc())
        .limit(limit)
    ).all()
    return [PopularSearch(term=record.term, search_count=record.search_count) for record in records]
