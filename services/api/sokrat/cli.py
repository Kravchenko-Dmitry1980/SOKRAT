"""Local operational commands for the SOKRAT API."""

from __future__ import annotations

import argparse
import getpass
import sys

from sqlalchemy.engine import Engine
from sqlalchemy.engine.url import make_url
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session as DatabaseSession

from .config import PROJECT_ROOT, Settings
from .db import DatabaseNotConfigured, create_database_engine
from .modules.content.synthetic_demo import (
    SyntheticDemoConflict,
)
from .modules.content.synthetic_demo import (
    seed_synthetic_demo as seed_local_synthetic_demo,
)
from .modules.dialogue.seed import SyntheticSeedConflict, seed_synthetic_corpus
from .modules.identity.service import (
    AdministratorAlreadyExists,
    IdentityConflict,
    bootstrap_admin_organization,
    create_first_admin,
    has_administrator,
    reset_admin_password,
)

_DATABASE_DESTINATION_QUERY_KEYS = frozenset({"host", "hostaddr", "service", "servicefile"})


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="python -m sokrat.cli")
    commands = parser.add_subparsers(dest="command", required=True)
    create_admin = commands.add_parser(
        "create-admin",
        help="Create the first local administrator",
        description=(
            "Create the first administrator and a separate empty local organization. "
            "The password and confirmation are requested interactively; no default password exists."
        ),
    )
    create_admin.add_argument("--login", help="Account login; prompted when omitted")
    create_admin.add_argument("--display-name", help="Display name; prompted when omitted")
    create_admin.add_argument(
        "--if-missing",
        action="store_true",
        help="Reuse existing local admin setup without prompting or changing credentials",
    )
    bootstrap_admin = commands.add_parser(
        "bootstrap-admin-organization",
        help="Create a separate empty organization for the sole unscoped local administrator",
    )
    bootstrap_admin.add_argument(
        "--login", help="Existing administrator login; prompted when omitted"
    )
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
    seed_demo = commands.add_parser(
        "seed-synthetic-demo",
        help="Seed a private, draft-only reader demo for one local administrator",
        description=(
            "Create only explicitly synthetic local book/course fixtures in the selected "
            "administrator organization. The PDF stays under .private; no role, invitation, "
            "offer, activation code, or entitlement is created."
        ),
    )
    seed_demo.add_argument(
        "--login",
        required=True,
        help="Existing active local administrator login; no password is requested",
    )
    return parser


def _local_database_error(settings: Settings, operation: str) -> str | None:
    if settings.app_env not in {"development", "test"} or settings.database_url is None:
        return f"{operation} разрешено только для локальной development/test базы."
    try:
        database_url = make_url(settings.database_url.get_secret_value())
    except (TypeError, ValueError):
        return "Адрес локальной базы данных некорректен."
    if database_url.drivername not in {
        "postgresql",
        "postgresql+psycopg",
    } or database_url.host not in {
        "localhost",
        "127.0.0.1",
        "::1",
    }:
        return f"{operation} разрешено только для PostgreSQL на loopback."
    if any(key.casefold() in _DATABASE_DESTINATION_QUERY_KEYS for key in database_url.query):
        return (
            f"{operation}: параметры маршрутизации базы данных не разрешены; "
            "укажите loopback-хост непосредственно в адресе базы."
        )
    return None


def _create_admin(login: str | None, display_name: str | None, *, if_missing: bool = False) -> int:
    settings = Settings()
    configuration_error = _local_database_error(settings, "Создание администратора")
    if configuration_error is not None:
        print(configuration_error, file=sys.stderr)
        return 2

    engine = None
    try:
        if if_missing:
            engine = create_database_engine(settings)
            with DatabaseSession(engine) as db:
                if has_administrator(db):
                    print("Локальный администратор уже существует. Войдите с прежними данными.")
                    return 0
            if not sys.stdin.isatty():
                print("Введите пароль в интерактивном терминале PowerShell.", file=sys.stderr)
                return 2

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

        if engine is None:
            engine = create_database_engine(settings)
        try:
            create_first_admin(engine, login, display_name, password)
        except AdministratorAlreadyExists:
            if not if_missing:
                raise
            print("Локальный администратор уже существует. Войдите с прежними данными.")
            return 0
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

    print("Первый администратор и его локальная организация созданы.")
    return 0


def _bootstrap_admin_organization(login: str | None) -> int:
    settings = Settings()
    configuration_error = _local_database_error(settings, "Bootstrap организации")
    if configuration_error is not None:
        print(configuration_error, file=sys.stderr)
        return 2

    login = (login if login is not None else input("Логин первого администратора: ")).strip()
    engine = None
    try:
        engine = create_database_engine(settings)
        bootstrap_admin_organization(engine, login)
    except (DatabaseNotConfigured, IdentityConflict, SQLAlchemyError):
        print(
            "Не удалось создать организацию. Команда применима только к единственному активному "
            "администратору без членства в организации.",
            file=sys.stderr,
        )
        return 1
    finally:
        if engine is not None:
            engine.dispose()

    print("Отдельная локальная организация создана для администратора.")
    return 0


def _reset_admin_password() -> int:
    if not sys.stdin.isatty():
        print("Сброс пароля доступен только в интерактивном терминале.", file=sys.stderr)
        return 2

    settings = Settings()
    configuration_error = _local_database_error(settings, "Сброс пароля")
    if configuration_error is not None:
        print(configuration_error, file=sys.stderr)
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
    configuration_error = _local_database_error(settings, "Создание синтетического корпуса")
    if configuration_error is not None:
        print(configuration_error, file=sys.stderr)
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


def _seed_synthetic_demo(login: str) -> int:
    settings = Settings()
    configuration_error = _local_database_error(settings, "Создание локальной synthetic demo")
    if configuration_error is not None:
        print(configuration_error, file=sys.stderr)
        return 2

    configured_root = settings.storage_root
    storage_root = (
        configured_root if configured_root.is_absolute() else PROJECT_ROOT / configured_root
    )
    private_root = (PROJECT_ROOT / ".private").resolve()
    storage_root = storage_root.resolve()
    try:
        storage_root.relative_to(private_root)
    except ValueError:
        print("Synthetic demo PDF разрешён только внутри .private storage.", file=sys.stderr)
        return 2

    engine = None
    try:
        engine = create_database_engine(settings)
        result = seed_local_synthetic_demo(engine, storage_root, login)
    except (DatabaseNotConfigured, SyntheticDemoConflict, SQLAlchemyError, OSError):
        print(
            "Synthetic demo не создан. Проверьте локальную БД, администратора и private storage.",
            file=sys.stderr,
        )
        return 1
    finally:
        if engine is not None:
            engine.dispose()

    if result.created:
        print(
            "Synthetic demo подготовлен: "
            f"книга {result.slug}; курс, урок и задание оставлены в черновиках автора. "
            "PDF сохранён в .private; код доступа и право не создавались."
        )
    else:
        print(f"Synthetic demo {result.slug} уже подготовлен; существующие данные не менялись.")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.command == "create-admin":
        return _create_admin(args.login, args.display_name, if_missing=args.if_missing)
    if args.command == "bootstrap-admin-organization":
        return _bootstrap_admin_organization(args.login)
    if args.command == "reset-admin-password":
        return _reset_admin_password()
    if args.command == "seed-synthetic":
        return _seed_synthetic()
    if args.command == "seed-synthetic-demo":
        return _seed_synthetic_demo(args.login)
    parser.error("Unknown command")
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
