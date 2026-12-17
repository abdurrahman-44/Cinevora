from logging.config import fileConfig

import sqlalchemy as sa
from sqlalchemy import engine_from_config, pool

from alembic import context
from app.accounts import models as account_models  # noqa: F401
from app.administration import models as administration_models  # noqa: F401
from app.catalog.models import Movie, PlaybackVerification, RightsReview, SourceVerification  # noqa: F401
from app.core.config import get_settings
from app.creators import models as creator_models  # noqa: F401
from app.db import Base
from app.media import jobs as media_jobs  # noqa: F401
from app.parties import models as party_models  # noqa: F401
from app.subtitles import models as subtitle_models  # noqa: F401

config = context.config
if config.config_file_name is not None:
    fileConfig(config.config_file_name)

target_metadata = Base.metadata
POSTGRES_SEARCH_INDEXES = {"ix_movies_search_fts", "ix_series_search_fts"}
if not config.get_main_option("sqlalchemy.url"):
    database_url = get_settings().database_url
    config.set_main_option("sqlalchemy.url", database_url.replace("%", "%%"))


def compare_type(_context, _inspected_column, _metadata_column, inspected_type, metadata_type):
    # SQLite reflects non-native SQLAlchemy enums as VARCHAR; their emitted DDL is equivalent.
    if (
        isinstance(metadata_type, sa.Enum)
        and not metadata_type.native_enum
        and isinstance(inspected_type, sa.String)
    ):
        return False
    return None


def include_object(_object, name, object_type, reflected, _compare_to):
    # These expression indexes are created conditionally by the migration on PostgreSQL.
    return not (reflected and object_type == "index" and name in POSTGRES_SEARCH_INDEXES)


def run_migrations_offline() -> None:
    context.configure(
        url=config.get_main_option("sqlalchemy.url"),
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
        compare_type=compare_type,
    )
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    connectable = engine_from_config(
        config.get_section(config.config_ini_section, {}),
        prefix="sqlalchemy.",
        poolclass=pool.NullPool,
    )
    with connectable.connect() as connection:
        context.configure(
            connection=connection,
            target_metadata=target_metadata,
            compare_type=compare_type,
            include_object=include_object,
        )
        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
