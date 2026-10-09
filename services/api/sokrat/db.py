"""PostgreSQL-only database engine and minimal connection checks."""

from sqlalchemy import Engine, create_engine, text

from .config import Settings


class DatabaseNotConfigured(RuntimeError):
    """Raised when a database call has no explicit project-local URL."""


def create_database_engine(settings: Settings) -> Engine:
    if settings.database_url is None:
        raise DatabaseNotConfigured("SOKRAT_DATABASE_URL is required for database access")

    url = settings.database_url.get_secret_value().strip()
    if not url.startswith(("postgresql+psycopg://", "postgresql://")):
        raise DatabaseNotConfigured("SOKRAT_DATABASE_URL must target PostgreSQL")

    return create_engine(
        url,
        pool_pre_ping=True,
        pool_size=5,
        max_overflow=2,
        connect_args={"connect_timeout": 5},
    )


def check_database(engine: Engine) -> int:
    with engine.connect() as connection:
        return connection.execute(text("SELECT 1")).scalar_one()
