from pathlib import Path

from alembic.config import Config
from sqlalchemy import create_engine, inspect

from alembic import command


def test_initial_migration_creates_catalog_schema(tmp_path: Path) -> None:
    database_path = tmp_path / "migration.db"
    config = Config(str(Path(__file__).parents[1] / "alembic.ini"))
    config.set_main_option("sqlalchemy.url", f"sqlite:///{database_path.as_posix()}")

    command.upgrade(config, "head")

    inspector = inspect(create_engine(f"sqlite:///{database_path.as_posix()}"))
    assert "movies" in inspector.get_table_names()
    assert {"source_url", "license_url", "rights_holder", "attribution", "verification_status"}.issubset(
        {column["name"] for column in inspector.get_columns("movies")}
    )
    assert "ix_movies_title" in {index["name"] for index in inspector.get_indexes("movies")}
