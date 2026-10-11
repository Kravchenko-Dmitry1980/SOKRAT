"""Local operational commands for the SOKRAT API."""

from __future__ import annotations

import argparse
import getpass
import sys

from sqlalchemy.engine import Engine
from sqlalchemy.engine.url import make_url
from sqlalchemy.exc import SQLAlchemyError

from .config import Settings
from .db import DatabaseNotConfigured, create_database_engine
from .modules.dialogue.seed import SyntheticSeedConflict, seed_synthetic_corpus
from .modules.identity.service import (
    IdentityConflict,
    create_first_admin,
    reset_admin_password,
)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="python -m sokrat.cli")
    commands = parser.add_subparsers(dest="command", required=True)
    create_admin = commands.add_parser(
        "create-admin",
        help="Create the first local administrator",
        description=(
            "Create the first administrator in the configured SOKRAT database. "
            "The password and confirmation are requested interactively; no default password exists."
        ),
    )
    create_admin.add_argument("--login", help="Account login; prompted when omitted")
    create_admin.add_argument("--display-name", help="Display name; prompted when omitted")
    commands.add_parser(
        "reset-admin-password",
        help="Reset a local administrator password",
        description=(
            "Reset the password for an existing active administrator in the local "
            "development database. The login and password are requested interactively."
        ),
    )
    commands.add_parser(
        "seed-synthetic",
        help="Seed the explicitly synthetic two-course retrieval fixture in local development",
    )
    return parser


def _create_admin(login: str | None, display_name: str | None) -> int:
    login = (login if login is not None else input("Логин администратора: ")).strip()
    display_name = (
        display_name if display_name is not None else input("Отображаемое имя: ")
    ).strip()
    password = getpass.getpass("Пароль (8–128 символов): ")
    confirmation = getpass.getpass("Повторите пароль: ")
    if password != confirmation:
        print("Пароли не совпадают.", file=sys.stderr)
        return 2
    if not 8 <= len(password) <= 128:
        print("Пароль должен содержать от 8 до 128 символов.", file=sys.stderr)
        return 2

    engine = None
    try:
        engine = create_database_engine(Settings())
        create_first_admin(engine, login, display_name, password)
    except (DatabaseNotConfigured, IdentityConflict, SQLAlchemyError):
        print(
            "Не удалось создать администратора. Проверьте локальную базу, миграции "
            "и уникальность первого администратора.",
            file=sys.stderr,
        )
        return 1
    finally:
        if engine is not None:
            engine.dispose()

    print("Первый администратор создан.")
    return 0


def _reset_admin_password() -> int:
    if not sys.stdin.isatty():
        print("Сброс пароля доступен только в интерактивном терминале.", file=sys.stderr)
        return 2

    login = input("Логин существующего администратора: ").strip()
    password = getpass.getpass("Новый пароль (8–128 символов): ")
    confirmation = getpass.getpass("Повторите новый пароль: ")
    if password != confirmation:
        print("Пароли не совпадают.", file=sys.stderr)
        return 2
    if not 8 <= len(password) <= 128:
        print("Пароль должен содержать от 8 до 128 символов.", file=sys.stderr)
        return 2

    settings = Settings()
    if settings.app_env not in {"development", "test"} or settings.database_url is None:
        print("Сброс разрешён только для локальной development/test базы.", file=sys.stderr)
        return 2
    try:
        database_url = make_url(settings.database_url.get_secret_value())
    except (TypeError, ValueError):
        print("Адрес локальной базы данных некорректен.", file=sys.stderr)
        return 2
    if database_url.drivername not in {
        "postgresql",
        "postgresql+psycopg",
    } or database_url.host not in {
        "localhost",
        "127.0.0.1",
        "::1",
    }:
        print("Сброс разрешён только для PostgreSQL на loopback.", file=sys.stderr)
        return 2

    engine = None
    try:
        engine = create_database_engine(settings)
        reset_admin_password(engine, login, password)
    except (DatabaseNotConfigured, IdentityConflict, SQLAlchemyError):
        print(
            "Не удалось сбросить пароль. Проверьте локальную базу, миграции "
            "и что логин принадлежит активному администратору.",
            file=sys.stderr,
        )
        return 1
    finally:
        if engine is not None:
            engine.dispose()

    print("Пароль локального администратора обновлён; прежние сессии отозваны.")
    return 0


def _seed_synthetic(settings: Settings | None = None, *, engine: Engine | None = None) -> int:
    settings = settings or Settings()
    if settings.app_env not in {"development", "test"}:
        print("Синтетические данные разрешены только в development/test.", file=sys.stderr)
        return 2
    if settings.database_url is None:
        print("Локальная база данных не настроена.", file=sys.stderr)
        return 2
    try:
        database_url = make_url(settings.database_url.get_secret_value())
    except (TypeError, ValueError):
        print("Адрес локальной базы данных некорректен.", file=sys.stderr)
        return 2
    if database_url.host not in {"localhost", "127.0.0.1", "::1"}:
        print("seed-synthetic разрешён только для loopback PostgreSQL.", file=sys.stderr)
        return 2

    owns_engine = engine is None
    try:
        if engine is None:
            engine = create_database_engine(settings)
        result = seed_synthetic_corpus(engine)
    except (DatabaseNotConfigured, SyntheticSeedConflict, SQLAlchemyError):
        print(
            "Синтетический корпус не создан. Проверьте локальную базу и её миграции.",
            file=sys.stderr,
        )
        return 1
    finally:
        if owns_engine and engine is not None:
            engine.dispose()

    if result.created_total:
        print(
            "Синтетический корпус готов: "
            f"{result.courses_created} курсов, {result.fragments_created} фрагментов. "
            "Файл книги и учётные данные не создавались."
        )
    else:
        print("Синтетический корпус уже присутствует; изменений не потребовалось.")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.command == "create-admin":
        return _create_admin(args.login, args.display_name)
    if args.command == "reset-admin-password":
        return _reset_admin_password()
    if args.command == "seed-synthetic":
        return _seed_synthetic()
    parser.error("Unknown command")
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
