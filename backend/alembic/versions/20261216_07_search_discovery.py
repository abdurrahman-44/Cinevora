"""Add searchable catalog indexes and aggregate popular search terms.

Revision ID: 20261216_07
Revises: 20261216_06
"""

import sqlalchemy as sa

from alembic import op

revision = "20261216_07"
down_revision = "20261216_06"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_index("ix_movies_release_year", "movies", ["release_year"])
    op.create_index("ix_movies_language_kind", "movies", ["language_code", "kind"])
    op.create_index("ix_movie_genres_genre_key", "movie_genres", ["genre_key"])
    op.create_index(
        "ix_movie_credits_person_role", "movie_credits", ["person_id", "role", "movie_id"]
    )
    op.create_index("ix_series_release_year", "series", ["release_year"])
    op.create_index("ix_series_language", "series", ["language_code"])
    op.create_index("ix_series_genres_genre_key", "series_genres", ["genre_key"])
    op.create_table(
        "search_popularity",
        sa.Column("term", sa.String(80), primary_key=True),
        sa.Column("search_count", sa.Integer(), nullable=False),
        sa.Column("last_searched_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("search_count >= 1", name="ck_search_popularity_positive_count"),
    )
    op.create_index(
        "ix_search_popularity_rank", "search_popularity", ["search_count", "last_searched_at"]
    )

    if op.get_bind().dialect.name == "postgresql":
        op.execute(
            "CREATE INDEX ix_movies_search_fts ON movies USING GIN "
            "(to_tsvector('simple', coalesce(title, '') || ' ' || coalesce(description, '')))"
        )
        op.execute(
            "CREATE INDEX ix_series_search_fts ON series USING GIN "
            "(to_tsvector('simple', coalesce(title, '') || ' ' || coalesce(description, '')))"
        )


def downgrade() -> None:
    if op.get_bind().dialect.name == "postgresql":
        op.execute("DROP INDEX ix_series_search_fts")
        op.execute("DROP INDEX ix_movies_search_fts")
    op.drop_index("ix_search_popularity_rank", table_name="search_popularity")
    op.drop_table("search_popularity")
    op.drop_index("ix_series_genres_genre_key", table_name="series_genres")
    op.drop_index("ix_series_language", table_name="series")
    op.drop_index("ix_series_release_year", table_name="series")
    op.drop_index("ix_movie_credits_person_role", table_name="movie_credits")
    op.drop_index("ix_movie_genres_genre_key", table_name="movie_genres")
    op.drop_index("ix_movies_language_kind", table_name="movies")
    op.drop_index("ix_movies_release_year", table_name="movies")
