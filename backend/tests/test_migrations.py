from pathlib import Path

from alembic.config import Config
from sqlalchemy import create_engine, inspect, text

from alembic import command


def migration_config(database_path: Path) -> Config:
    config = Config(str(Path(__file__).parents[1] / "alembic.ini"))
    config.set_main_option("sqlalchemy.url", f"sqlite:///{database_path.as_posix()}")
    return config


def test_migrations_create_catalog_and_evidence_schema(tmp_path: Path) -> None:
    database_path = tmp_path / "migration.db"
    config = migration_config(database_path)
    command.upgrade(config, "head")
    command.check(config)

    engine = create_engine(f"sqlite:///{database_path.as_posix()}")
    inspector = inspect(engine)
    assert "movies" in inspector.get_table_names()
    assert {"watchlist_entries", "series_watchlist_entries", "playback_progress"}.issubset(inspector.get_table_names())
    assert {"rights_reviews", "source_verifications", "playback_verifications"}.issubset(
        inspector.get_table_names()
    )
    assert {"source_kind", "manifest_verified", "manifest_count", "segment_count"}.issubset(
        {column["name"] for column in inspector.get_columns("source_verifications")}
    )
    assert {"source_url", "license_url", "rights_holder", "attribution", "verification_status"}.issubset(
        {column["name"] for column in inspector.get_columns("movies")}
    )
    assert {
        "rights_review_id",
        "source_verification_id",
        "playback_verification_id",
        "rights_approved_at",
        "technical_verified_at",
        "browser_playback_verified_at",
    }.issubset({column["name"] for column in inspector.get_columns("movies")})
    assert "ck_movies_verified_has_complete_evidence" in {
        constraint["name"] for constraint in inspector.get_check_constraints("movies")
    }
    assert "ix_movies_title" in {index["name"] for index in inspector.get_indexes("movies")}


def test_migration_demotes_legacy_verified_rows_without_evidence(tmp_path: Path) -> None:
    database_path = tmp_path / "legacy.db"
    config = migration_config(database_path)
    command.upgrade(config, "20261214_01")
    engine = create_engine(f"sqlite:///{database_path.as_posix()}")
    with engine.begin() as connection:
        connection.execute(
            text(
                "INSERT INTO movies (id, title, description, release_year, genres, poster_url, playback_url, "
                "source_provider, source_url, license_type, license_url, rights_holder, attribution, "
                "verification_status, verified_at) VALUES (:id, :title, '', NULL, '', NULL, :url, :provider, "
                ":url, :license_type, :license_url, :holder, :attribution, 'VERIFIED', :verified_at)"
            ),
            {
                "id": "legacy-movie",
                "title": "Legacy verified title",
                "url": "https://media.example.invalid/movie.mp4",
                "provider": "legacy",
                "license_type": "Unknown",
                "license_url": "https://example.invalid/license",
                "holder": "Unknown",
                "attribution": "Unknown",
                "verified_at": "2026-12-14 00:00:00",
            },
        )

    command.upgrade(config, "head")
    with engine.connect() as connection:
        status, verified_at = connection.execute(
            text("SELECT verification_status, verified_at FROM movies WHERE id = 'legacy-movie'")
        ).one()
    assert status == "PENDING_REVIEW"
    assert verified_at is None
