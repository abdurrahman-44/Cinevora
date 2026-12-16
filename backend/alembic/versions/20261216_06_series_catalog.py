"""Add structured catalog metadata and series with verified episode sources.

Revision ID: 20261216_06
Revises: 20261216_05
"""

import sqlalchemy as sa

from alembic import op

revision = "20261216_06"
down_revision = "20261216_05"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "languages",
        sa.Column("code", sa.String(12), primary_key=True),
        sa.Column("name", sa.String(80), nullable=False, unique=True),
    )
    languages = sa.table("languages", sa.column("code", sa.String), sa.column("name", sa.String))
    op.bulk_insert(
        languages,
        [
            {"code": code, "name": name}
            for code, name in (
                ("en", "English"),
                ("ta", "Tamil"),
                ("si", "Sinhala"),
                ("hi", "Hindi"),
                ("ml", "Malayalam"),
                ("te", "Telugu"),
                ("es", "Spanish"),
                ("fr", "French"),
                ("de", "German"),
                ("ja", "Japanese"),
                ("ko", "Korean"),
                ("zh", "Chinese"),
            )
        ],
    )
    with op.batch_alter_table("movies") as batch:
        batch.add_column(sa.Column("kind", sa.String(12), nullable=False, server_default="film"))
        batch.add_column(sa.Column("language_code", sa.String(12)))
        batch.add_column(sa.Column("content_rating", sa.String(12)))
        batch.add_column(sa.Column("duration_seconds", sa.Float()))
        batch.add_column(sa.Column("review_reference", sa.Text()))
        batch.create_foreign_key(
            "fk_movies_language_code", "languages", ["language_code"], ["code"]
        )
        batch.create_check_constraint("ck_movies_kind", "kind IN ('film', 'episode')")
        batch.create_check_constraint(
            "ck_movies_content_rating",
            "content_rating IS NULL OR content_rating IN ('all', 'teen', 'adult')",
        )
    op.execute(
        sa.text(
            "UPDATE movies SET duration_seconds = (SELECT duration_seconds FROM source_verifications WHERE source_verifications.id = movies.source_verification_id) WHERE source_verification_id IS NOT NULL"
        )
    )
    op.create_table(
        "genres",
        sa.Column("key", sa.String(60), primary_key=True),
        sa.Column("name", sa.String(60), nullable=False),
    )
    op.create_table(
        "movie_genres",
        sa.Column(
            "movie_id",
            sa.String(36),
            sa.ForeignKey("movies.id", ondelete="CASCADE"),
            primary_key=True,
        ),
        sa.Column(
            "genre_key",
            sa.String(60),
            sa.ForeignKey("genres.key", ondelete="CASCADE"),
            primary_key=True,
        ),
    )
    # Preserve existing free text genres while creating the normalized links.
    connection = op.get_bind()
    genre_table = sa.table("genres", sa.column("key", sa.String), sa.column("name", sa.String))
    links = sa.table(
        "movie_genres", sa.column("movie_id", sa.String), sa.column("genre_key", sa.String)
    )
    known = set()
    for movie_id, genres in connection.execute(sa.text("SELECT id, genres FROM movies")):
        linked = set()
        for name in dict.fromkeys(
            part.strip()[:60] for part in (genres or "").split(",") if part.strip()
        ):
            key = name.casefold()[:60]
            if key in linked:
                continue
            linked.add(key)
            if key not in known:
                connection.execute(genre_table.insert().values(key=key, name=name))
                known.add(key)
            connection.execute(links.insert().values(movie_id=movie_id, genre_key=key))
    op.create_table(
        "people",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("name", sa.String(160), nullable=False),
    )
    op.create_index("ix_people_name", "people", ["name"])
    op.create_table(
        "movie_credits",
        sa.Column(
            "movie_id",
            sa.String(36),
            sa.ForeignKey("movies.id", ondelete="CASCADE"),
            primary_key=True,
        ),
        sa.Column(
            "person_id",
            sa.String(36),
            sa.ForeignKey("people.id", ondelete="CASCADE"),
            primary_key=True,
        ),
        sa.Column("role", sa.String(12), primary_key=True),
        sa.CheckConstraint("role IN ('actor', 'director')", name="ck_movie_credits_role"),
    )
    op.create_table(
        "series",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("title", sa.String(240), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("release_year", sa.Integer()),
        sa.Column("language_code", sa.String(12), sa.ForeignKey("languages.code")),
        sa.Column("enabled", sa.Boolean(), nullable=False),
    )
    op.create_index("ix_series_title", "series", ["title"])
    op.create_table(
        "series_genres",
        sa.Column(
            "series_id",
            sa.String(36),
            sa.ForeignKey("series.id", ondelete="CASCADE"),
            primary_key=True,
        ),
        sa.Column(
            "genre_key",
            sa.String(60),
            sa.ForeignKey("genres.key", ondelete="CASCADE"),
            primary_key=True,
        ),
    )
    op.create_table(
        "seasons",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column(
            "series_id",
            sa.String(36),
            sa.ForeignKey("series.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("number", sa.Integer(), nullable=False),
        sa.Column("title", sa.String(240), nullable=False),
        sa.UniqueConstraint("series_id", "number", name="uq_seasons_series_number"),
        sa.CheckConstraint("number > 0", name="ck_seasons_number"),
    )
    op.create_index("ix_seasons_series_id", "seasons", ["series_id"])
    op.create_table(
        "episodes",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column(
            "season_id",
            sa.String(36),
            sa.ForeignKey("seasons.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "movie_id",
            sa.String(36),
            sa.ForeignKey("movies.id", ondelete="CASCADE"),
            nullable=False,
            unique=True,
        ),
        sa.Column("number", sa.Integer(), nullable=False),
        sa.Column("title", sa.String(240), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.UniqueConstraint("season_id", "number", name="uq_episodes_season_number"),
        sa.CheckConstraint("number > 0", name="ck_episodes_number"),
    )
    op.create_index("ix_episodes_season_id", "episodes", ["season_id"])
    op.create_table(
        "audit_events",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("actor_id", sa.String(36), sa.ForeignKey("users.id", ondelete="SET NULL")),
        sa.Column("action", sa.String(64), nullable=False),
        sa.Column("resource_type", sa.String(40), nullable=False),
        sa.Column("resource_id", sa.String(36), nullable=False),
        sa.Column("details", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_audit_events_created_at", "audit_events", ["created_at"])


def downgrade() -> None:
    for table in (
        "audit_events",
        "episodes",
        "seasons",
        "series_genres",
        "series",
        "movie_credits",
        "people",
        "movie_genres",
        "genres",
    ):
        op.drop_table(table)
    with op.batch_alter_table("movies") as batch:
        batch.drop_constraint("fk_movies_language_code", type_="foreignkey")
        batch.drop_constraint("ck_movies_kind", type_="check")
        batch.drop_constraint("ck_movies_content_rating", type_="check")
        batch.drop_column("content_rating")
        batch.drop_column("review_reference")
        batch.drop_column("duration_seconds")
        batch.drop_column("language_code")
        batch.drop_column("kind")
    op.drop_table("languages")
