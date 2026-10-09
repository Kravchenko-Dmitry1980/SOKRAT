import pytest
from sqlalchemy import Engine

from sokrat.config import Settings
from sokrat.db import DatabaseNotConfigured, check_database, create_database_engine


def test_engine_requires_an_explicit_database_url_without_echoing_password() -> None:
    sentinel = "never-show-this-db-password-1234567890"
    settings = Settings(_env_file=None, db_password=sentinel)

    with pytest.raises(DatabaseNotConfigured) as error:
        create_database_engine(settings)

    assert sentinel not in str(error.value)


def test_engine_uses_postgres_and_keeps_password_redacted() -> None:
    sentinel = "db-password-redacted-1234567890"
    settings = Settings(
        _env_file=None,
        database_url=f"postgresql+psycopg://sokrat:{sentinel}@127.0.0.1:55432/sokrat",
    )

    engine = create_database_engine(settings)
    try:
        assert isinstance(engine, Engine)
        assert engine.dialect.name == "postgresql"
        assert sentinel not in repr(engine.url)
    finally:
        engine.dispose()


@pytest.mark.integration
def test_project_postgres_accepts_a_smoke_query() -> None:
    settings = Settings()
    if settings.database_url is None:
        pytest.skip("Run scripts/Bootstrap.ps1 -Mode Synthetic to configure local PostgreSQL")

    engine = create_database_engine(settings)
    try:
        assert check_database(engine) == 1
    finally:
        engine.dispose()
