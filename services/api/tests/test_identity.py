"""Synthetic contract tests for the server-owned identity boundary."""

import secrets
import sys
import threading
from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from concurrent.futures import TimeoutError as FutureTimeoutError
from datetime import UTC, datetime, timedelta
from itertools import count
from uuid import UUID, uuid4

import httpx
import pytest
from alembic import command
from alembic.config import Config
from argon2 import PasswordHasher, Type
from fastapi import FastAPI
from sqlalchemy import Engine, create_engine, delete, event, inspect, select
from sqlalchemy.orm import Session
from sqlalchemy.schema import CreateSchema

from sokrat.config import PROJECT_ROOT, Settings
from sokrat.db import create_database_engine
from sokrat.main import create_app
from sokrat.modules.identity.models import (
    Invitation,
    LoginSession,
    LoginThrottle,
    Membership,
    Organization,
    ResetToken,
    RoleAssignment,
    Subject,
)

ORIGIN = "http://sokrat.test"
TEST_PASSWORD = "synthetic-password-42"
_TEST_CLIENT_IPS = count(1)


def next_test_client_ip() -> str:
    octet = next(_TEST_CLIENT_IPS)
    if octet > 254:
        raise RuntimeError("Identity tests exhausted the reserved IPv4 fixture range.")
    return f"198.51.100.{octet}"


@pytest.fixture(scope="module")
def identity_schema() -> Iterator[tuple[str, Engine, FastAPI]]:
    """Run migrations in a unique PostgreSQL schema and drop only that schema."""
    settings = Settings()
    if settings.database_url is None:
        pytest.skip("Project-local PostgreSQL is not configured")

    schema = f"test_identity_{uuid4().hex}"
    root_engine = create_database_engine(settings)
    test_engine: Engine | None = None
    try:
        with root_engine.begin() as connection:
            connection.execute(CreateSchema(schema))

        test_engine = create_engine(
            settings.database_url.get_secret_value(),
            pool_pre_ping=True,
            connect_args={"connect_timeout": 5, "options": f"-c search_path={schema}"},
        )
        alembic = Config(str(PROJECT_ROOT / "services" / "api" / "alembic.ini"))
        alembic.set_main_option(
            "script_location", str(PROJECT_ROOT / "services" / "api" / "migrations")
        )
        with test_engine.connect() as migration_connection:
            alembic.attributes["connection"] = migration_connection
            command.upgrade(alembic, "head")
        test_app = create_app(
            settings=settings.model_copy(update={"local_origin": ORIGIN}),
            database_engine=test_engine,
        )
        yield schema, test_engine, test_app
    finally:
        if test_engine is not None:
            test_engine.dispose()
        with root_engine.begin() as connection:
            connection.exec_driver_sql(f'DROP SCHEMA IF EXISTS "{schema}" CASCADE')
        root_engine.dispose()


@pytest.fixture
def fresh_identity_schema() -> Iterator[tuple[str, Engine, FastAPI]]:
    """Give stateful identity issuance tests a schema isolated from this module."""
    settings = Settings()
    if settings.database_url is None:
        pytest.skip("Project-local PostgreSQL is not configured")

    schema = f"test_identity_{uuid4().hex}"
    root_engine = create_database_engine(settings)
    test_engine: Engine | None = None
    try:
        with root_engine.begin() as connection:
            connection.execute(CreateSchema(schema))

        test_engine = create_engine(
            settings.database_url.get_secret_value(),
            pool_pre_ping=True,
            connect_args={"connect_timeout": 5, "options": f"-c search_path={schema}"},
        )
        alembic = Config(str(PROJECT_ROOT / "services" / "api" / "alembic.ini"))
        alembic.set_main_option(
            "script_location", str(PROJECT_ROOT / "services" / "api" / "migrations")
        )
        with test_engine.connect() as migration_connection:
            alembic.attributes["connection"] = migration_connection
            command.upgrade(alembic, "head")
        test_app = create_app(
            settings=settings.model_copy(update={"local_origin": ORIGIN}),
            database_engine=test_engine,
        )
        yield schema, test_engine, test_app
    finally:
        if test_engine is not None:
            test_engine.dispose()
        with root_engine.begin() as connection:
            connection.exec_driver_sql(f'DROP SCHEMA IF EXISTS "{schema}" CASCADE')
        root_engine.dispose()


def seed_subject(engine: Engine, login: str, *, role: str = "reader") -> Subject:
    password_hash = PasswordHasher(type=Type.ID).hash(TEST_PASSWORD)
    subject = Subject(login=login, display_name=login, password_hash=password_hash, is_active=True)
    subject.assignments.append(RoleAssignment(role=role))
    with Session(engine) as session:
        session.add(subject)
        session.commit()
        session.refresh(subject)
    return subject


def seed_admin_org(engine: Engine, login: str) -> tuple[Subject, Organization]:
    subject = seed_subject(engine, login, role="admin")
    organization = Organization(slug=f"org-{uuid4().hex}", name="Synthetic organization")
    with Session(engine) as session:
        session.add(organization)
        session.flush()
        session.add(Membership(org_id=organization.id, subject_id=subject.id, role="admin"))
        session.commit()
        session.refresh(organization)
    return subject, organization


def add_org_member(engine: Engine, org_id: UUID, subject_id: UUID, role: str = "reader") -> None:
    with Session(engine) as session:
        session.add(Membership(org_id=org_id, subject_id=subject_id, role=role))
        session.commit()


def client_for_test_app(test_app: FastAPI) -> httpx.AsyncClient:
    return httpx.AsyncClient(
        transport=httpx.ASGITransport(
            app=test_app,
            client=(next_test_client_ip(), 12345),
        ),
        base_url=ORIGIN,
    )


async def issue_csrf(client: httpx.AsyncClient) -> str:
    response = await client.get("/api/v1/auth/csrf")
    assert response.status_code == 200
    return response.json()["token"]


async def post_with_csrf(
    client: httpx.AsyncClient, path: str, payload: dict[str, object] | None = None
) -> httpx.Response:
    token = await issue_csrf(client)
    return await client.post(
        path,
        headers={"Origin": ORIGIN, "X-CSRF-Token": token},
        json=payload,
    )


def test_identity_migration_creates_persistent_session_and_rate_limit_tables(
    identity_schema: tuple[str, Engine, FastAPI],
) -> None:
    schema, engine, _ = identity_schema
    tables = set(inspect(engine).get_table_names(schema=schema))

    assert {
        "identity_subjects",
        "identity_roles",
        "identity_sessions",
        "identity_invitations",
        "identity_reset_tokens",
        "identity_login_throttles",
        "alembic_version",
    } <= tables


@pytest.mark.asyncio
async def test_csrf_endpoint_issues_a_pre_session_token(
    identity_schema: tuple[str, Engine, FastAPI],
) -> None:
    async with client_for_test_app(identity_schema[2]) as client:
        response = await client.get("/api/v1/auth/csrf")

    assert response.status_code == 200
    assert isinstance(response.json().get("token"), str)
    assert len(response.json()["token"]) >= 16
    assert "set-cookie" in response.headers


@pytest.mark.asyncio
async def test_csrf_and_session_responses_are_private_and_not_cached(
    identity_schema: tuple[str, Engine, FastAPI],
) -> None:
    _, engine, test_app = identity_schema
    seed_subject(engine, "no-store-reader@example.test")

    async with client_for_test_app(test_app) as client:
        csrf = await client.get("/api/v1/auth/csrf")
        login = await client.post(
            "/api/v1/auth/login",
            headers={"Origin": ORIGIN, "X-CSRF-Token": csrf.json()["token"]},
            json={"login": "no-store-reader@example.test", "password": TEST_PASSWORD},
        )
        current_user = await client.get("/api/v1/me")

    assert [response.status_code for response in (csrf, login, current_user)] == [200, 200, 200]
    for response in (csrf, login, current_user):
        assert response.headers.get("cache-control") == "private, no-store"


@pytest.mark.asyncio
async def test_identity_mutations_reject_cross_origin_and_missing_csrf(
    identity_schema: tuple[str, Engine, FastAPI],
) -> None:
    async with client_for_test_app(identity_schema[2]) as client:
        cross_origin = await client.post(
            "/api/v1/auth/login",
            headers={"Origin": "https://attacker.example"},
            json={"login": "reader@example.test", "password": "synthetic-password"},
        )
        missing_csrf = await client.post(
            "/api/v1/auth/login",
            headers={"Origin": ORIGIN},
            json={"login": "reader@example.test", "password": "synthetic-password"},
        )

    assert cross_origin.status_code == 403
    assert missing_csrf.status_code == 403
    assert cross_origin.headers.get("cache-control") == "private, no-store"
    assert missing_csrf.headers.get("cache-control") == "private, no-store"


@pytest.mark.asyncio
async def test_issued_invitation_and_reset_tokens_are_not_cached(
    fresh_identity_schema: tuple[str, Engine, FastAPI],
) -> None:
    _, engine, test_app = fresh_identity_schema
    _admin, organization = seed_admin_org(engine, "no-store-admin@example.test")
    target = seed_subject(engine, "no-store-target@example.test")
    invitation_subject_id = uuid4()
    add_org_member(engine, organization.id, target.id)
    invitation_expiry = (datetime.now(UTC) + timedelta(days=1)).isoformat()
    reset_expiry = (datetime.now(UTC) + timedelta(minutes=10)).isoformat()

    async with client_for_test_app(test_app) as client:
        login = await post_with_csrf(
            client,
            "/api/v1/auth/login",
            {"login": "no-store-admin@example.test", "password": TEST_PASSWORD},
        )
        invitation = await post_with_csrf(
            client,
            "/api/v1/admin/invitations",
            {
                "subject_id": str(invitation_subject_id),
                "role": "reader",
                "expires_at": invitation_expiry,
            },
        )
        reset_token = await post_with_csrf(
            client,
            "/api/v1/admin/reset-tokens",
            {"subject_id": str(target.id), "expires_at": reset_expiry},
        )

    assert login.status_code == 200
    assert [invitation.status_code, reset_token.status_code] == [201, 201]
    for response in (invitation, reset_token):
        assert response.headers.get("cache-control") == "private, no-store"


@pytest.mark.asyncio
async def test_me_requires_a_persistent_authenticated_session(
    identity_schema: tuple[str, Engine, FastAPI],
) -> None:
    async with client_for_test_app(identity_schema[2]) as client:
        response = await client.get("/api/v1/me")

    assert response.status_code == 401


@pytest.mark.asyncio
async def test_wrong_password_uses_the_same_public_error_for_unknown_and_known_login(
    identity_schema: tuple[str, Engine, FastAPI],
) -> None:
    _, engine, _ = identity_schema
    seed_subject(engine, "known-reader@example.test")
    responses: list[httpx.Response] = []
    for login in ("known-reader@example.test", "unknown-reader@example.test"):
        async with client_for_test_app(identity_schema[2]) as client:
            responses.append(
                await post_with_csrf(
                    client,
                    "/api/v1/auth/login",
                    {"login": login, "password": "incorrect-password-1"},
                )
            )

    assert [response.status_code for response in responses] == [401, 401]
    assert responses[0].json()["error"]["code"] == responses[1].json()["error"]["code"]
    assert responses[0].json()["error"]["message"] == responses[1].json()["error"]["message"]


@pytest.mark.asyncio
async def test_login_rotates_session_and_logout_invalidates_it(
    identity_schema: tuple[str, Engine, FastAPI],
) -> None:
    _, engine, _ = identity_schema
    seed_subject(engine, "session-reader@example.test")
    async with client_for_test_app(identity_schema[2]) as client:
        first_login = await post_with_csrf(
            client,
            "/api/v1/auth/login",
            {"login": "session-reader@example.test", "password": TEST_PASSWORD},
        )
        assert first_login.status_code == 200
        first_cookie = client.cookies.get("sokrat_session")
        assert first_cookie
        assert "httponly" in first_login.headers["set-cookie"].lower()
        assert first_login.headers["set-cookie"].lower().find("samesite=lax") >= 0
        assert "domain=" not in first_login.headers["set-cookie"].lower()
        assert (await client.get("/api/v1/me")).status_code == 200

        second_login = await post_with_csrf(
            client,
            "/api/v1/auth/login",
            {"login": "session-reader@example.test", "password": TEST_PASSWORD},
        )
        assert second_login.status_code == 200
        second_cookie = client.cookies.get("sokrat_session")
        assert second_cookie and second_cookie != first_cookie

        logout = await post_with_csrf(client, "/api/v1/auth/logout")
        assert logout.status_code == 204
        assert (await client.get("/api/v1/me")).status_code == 401


@pytest.mark.asyncio
async def test_session_and_pre_session_cookies_are_secure_in_staging(
    identity_schema: tuple[str, Engine, FastAPI],
) -> None:
    _, engine, test_app = identity_schema
    seed_subject(engine, "staging-cookie@example.test")
    staging_origin = "https://sokrat.test"
    staging_app = create_app(
        settings=test_app.state.settings.model_copy(
            update={"app_env": "staging", "local_origin": staging_origin}
        ),
        database_engine=engine,
    )
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(
            app=staging_app,
            client=(next_test_client_ip(), 12345),
        ),
        base_url=staging_origin,
    ) as client:
        csrf = await client.get("/api/v1/auth/csrf")
        assert csrf.status_code == 200
        pre_session_cookie = csrf.headers["set-cookie"].lower()
        login = await client.post(
            "/api/v1/auth/login",
            headers={"Origin": staging_origin, "X-CSRF-Token": csrf.json()["token"]},
            json={"login": "staging-cookie@example.test", "password": TEST_PASSWORD},
        )

    assert login.status_code == 200
    assert "sokrat_pre_session=" in pre_session_cookie
    assert "; secure" in pre_session_cookie
    assert "; secure" in login.headers["set-cookie"].lower()


@pytest.mark.asyncio
async def test_five_failed_logins_activate_a_shared_database_rate_limit(
    identity_schema: tuple[str, Engine, FastAPI],
) -> None:
    login = f"rate-{uuid4().hex[:12]}@example.test"
    statuses: list[int] = []
    async with client_for_test_app(identity_schema[2]) as client:
        for _ in range(6):
            response = await post_with_csrf(
                client,
                "/api/v1/auth/login",
                {"login": login, "password": "incorrect-password-1"},
            )
            statuses.append(response.status_code)

    assert statuses == [401, 401, 401, 401, 401, 429]


@pytest.mark.asyncio
async def test_unique_login_values_from_one_address_hit_a_coarse_limit(
    identity_schema: tuple[str, Engine, FastAPI],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from sokrat.modules.identity import service

    monkeypatch.setattr(service, "verify_password", lambda *_args: False)
    statuses: list[int] = []
    async with client_for_test_app(identity_schema[2]) as client:
        for index in range(101):
            response = await post_with_csrf(
                client,
                "/api/v1/auth/login",
                {
                    "login": f"unknown-{index}@example.test",
                    "password": "incorrect-password-1",
                },
            )
            statuses.append(response.status_code)

    assert statuses[:-1] == [401] * 100
    assert statuses[-1] == 429


@pytest.mark.asyncio
async def test_expired_login_throttle_rows_are_removed(
    identity_schema: tuple[str, Engine, FastAPI],
) -> None:
    _, engine, test_app = identity_schema
    stale_hash = "a" * 64
    with Session(engine) as db:
        db.add(
            LoginThrottle(
                key_hash=stale_hash,
                window_started_at=datetime.now(UTC) - timedelta(hours=1),
                failed_count=1,
            )
        )
        db.commit()

    async with client_for_test_app(test_app) as client:
        response = await post_with_csrf(
            client,
            "/api/v1/auth/login",
            {"login": "cleanup@example.test", "password": "incorrect-password-1"},
        )

    assert response.status_code == 401
    with Session(engine) as db:
        assert db.get(LoginThrottle, stale_hash) is None


@pytest.mark.asyncio
async def test_session_remains_valid_after_a_fresh_application_instance(
    identity_schema: tuple[str, Engine, FastAPI],
) -> None:
    _, engine, running_app = identity_schema
    seed_subject(engine, "restart-reader@example.test")
    async with client_for_test_app(running_app) as client:
        login = await post_with_csrf(
            client,
            "/api/v1/auth/login",
            {"login": "restart-reader@example.test", "password": TEST_PASSWORD},
        )
        assert login.status_code == 200
        raw_cookie = client.cookies.get("sokrat_session")
        assert raw_cookie

    restarted_app = create_app(settings=running_app.state.settings, database_engine=engine)
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=restarted_app),
        base_url=ORIGIN,
        cookies={"sokrat_session": raw_cookie},
    ) as restarted_client:
        response = await restarted_client.get("/api/v1/me")

    assert response.status_code == 200
    assert response.json()["display_name"] == "restart-reader@example.test"


@pytest.mark.asyncio
async def test_create_admin_cli_prompts_for_password_and_never_prints_it(
    identity_schema: tuple[str, Engine, FastAPI],
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    _, engine, test_app = identity_schema
    from sokrat import cli

    password = "Sokrat8!"
    prompts = iter(["first-admin@example.test", "Первый администратор"])
    monkeypatch.setattr("builtins.input", lambda _prompt: next(prompts))
    monkeypatch.setattr(cli.getpass, "getpass", lambda _prompt: password)
    monkeypatch.setattr(cli, "Settings", lambda: test_app.state.settings)
    monkeypatch.setattr(cli, "create_database_engine", lambda _settings: engine)

    result = cli.main(["create-admin"])
    captured = capsys.readouterr()

    assert result == 0
    assert password not in captured.out
    assert password not in captured.err
    with Session(engine) as db:
        admin = db.scalar(select(Subject).where(Subject.login == "first-admin@example.test"))
        assert admin is not None
        assert "admin" in [assignment.role for assignment in admin.assignments]
        memberships = db.scalars(select(Membership).where(Membership.subject_id == admin.id)).all()
        assert len(memberships) == 1
        assert memberships[0].role == "admin"

    async with client_for_test_app(test_app) as client:
        login = await post_with_csrf(
            client,
            "/api/v1/auth/login",
            {"login": "first-admin@example.test", "password": password},
        )
    assert login.status_code == 200
    assert login.json()["roles"] == ["admin"]


@pytest.mark.asyncio
@pytest.mark.parametrize("existing_login", [None, "owner@example.test"])
async def test_create_admin_if_missing_keeps_local_credentials_on_repeat(
    fresh_identity_schema: tuple[str, Engine, FastAPI],
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    existing_login: str | None,
) -> None:
    from sokrat import cli
    from sokrat.modules.identity.service import create_first_admin

    _, engine, test_app = fresh_identity_schema
    monkeypatch.setattr(cli, "Settings", lambda: test_app.state.settings)
    monkeypatch.setattr(cli, "create_database_engine", lambda _settings: engine)
    monkeypatch.setattr(cli.sys.stdin, "isatty", lambda: True)
    command = ["create-admin", "--if-missing", "--login", "admin", "--display-name", "Dev Admin"]
    if existing_login is None:
        passwords = iter((TEST_PASSWORD, TEST_PASSWORD))
        monkeypatch.setattr(cli.getpass, "getpass", lambda _prompt: next(passwords))
        assert cli.main(command) == 0
    else:
        create_first_admin(engine, existing_login, "Existing Admin", TEST_PASSWORD)
    monkeypatch.setattr(cli.getpass, "getpass", lambda _prompt: pytest.fail("already configured"))

    assert cli.main(command) == 0
    captured = capsys.readouterr()
    assert TEST_PASSWORD not in captured.out + captured.err

    expected_login = existing_login or "admin"
    with Session(engine) as db:
        assert db.scalars(select(Subject.login)).all() == [expected_login]
        assert db.scalars(select(Membership.role)).all() == ["admin"]

    async with client_for_test_app(test_app) as client:
        login = await post_with_csrf(
            client, "/api/v1/auth/login", {"login": expected_login, "password": TEST_PASSWORD}
        )
    assert login.status_code == 200
    assert login.json()["roles"] == ["admin"]


def test_bootstrap_admin_organization_isolated_from_existing_organizations(
    identity_schema: tuple[str, Engine, FastAPI],
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    _, engine, test_app = identity_schema
    from sokrat import cli

    login = f"local-admin-{uuid4().hex[:8]}@example.test"
    with Session(engine) as db:
        db.execute(delete(RoleAssignment).where(RoleAssignment.role == "admin"))
        db.commit()
    admin = seed_subject(engine, login, role="admin")
    unrelated = Organization(slug=f"synthetic-{uuid4().hex}", name="Synthetic organization")
    with Session(engine) as db:
        db.add(unrelated)
        db.commit()
        unrelated_id = unrelated.id
        organization_count_before = len(db.scalars(select(Organization.id)).all())

    monkeypatch.setattr("builtins.input", lambda _prompt: pytest.fail("login was supplied"))
    monkeypatch.setattr(
        cli,
        "Settings",
        lambda: test_app.state.settings.model_copy(update={"app_env": "test"}),
    )
    monkeypatch.setattr(cli, "create_database_engine", lambda _settings: engine)

    try:
        result = cli.main(["bootstrap-admin-organization", "--login", login])
    except SystemExit as exc:
        result = exc.code
    captured = capsys.readouterr()

    assert result == 0
    assert "Synthetic organization" not in captured.out + captured.err
    with Session(engine) as db:
        memberships = db.scalars(select(Membership).where(Membership.subject_id == admin.id)).all()
        assert len(memberships) == 1
        assert memberships[0].role == "admin"
        assert memberships[0].org_id != unrelated_id
        assert db.get(Organization, unrelated_id) is not None
        assert len(db.scalars(select(Organization.id)).all()) == organization_count_before + 1


@pytest.mark.parametrize("existing_state", ["admin-membership", "second-admin"])
def test_bootstrap_admin_organization_refuses_ambiguous_admin_scope(
    identity_schema: tuple[str, Engine, FastAPI],
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    existing_state: str,
) -> None:
    _, engine, test_app = identity_schema
    from sokrat import cli

    login = f"local-admin-{uuid4().hex[:8]}@example.test"
    with Session(engine) as db:
        db.execute(delete(RoleAssignment).where(RoleAssignment.role == "admin"))
        db.commit()
    admin = seed_subject(engine, login, role="admin")
    existing = Organization(slug=f"synthetic-{uuid4().hex}", name="Synthetic organization")
    with Session(engine) as db:
        db.add(existing)
        db.flush()
        if existing_state == "admin-membership":
            db.add(Membership(org_id=existing.id, subject_id=admin.id, role="reader"))
        else:
            second_admin = Subject(
                login=f"other-admin-{uuid4().hex[:8]}@example.test",
                display_name="Synthetic second admin",
                password_hash="unused-test-hash",
                is_active=True,
                assignments=[RoleAssignment(role="admin")],
            )
            db.add(second_admin)
        db.commit()
        existing_id = existing.id
        organization_count_before = len(db.scalars(select(Organization.id)).all())

    monkeypatch.setattr(
        cli,
        "Settings",
        lambda: test_app.state.settings.model_copy(update={"app_env": "test"}),
    )
    monkeypatch.setattr(cli, "create_database_engine", lambda _settings: engine)

    try:
        result = cli.main(["bootstrap-admin-organization", "--login", login])
    except SystemExit as exc:
        result = exc.code
    captured = capsys.readouterr()

    assert result == 1
    assert "example.test" not in captured.out + captured.err
    with Session(engine) as db:
        assert db.get(Organization, existing_id) is not None
        assert len(db.scalars(select(Organization.id)).all()) == organization_count_before
        memberships = db.scalars(select(Membership).where(Membership.subject_id == admin.id)).all()
        if existing_state == "admin-membership":
            assert [(item.org_id, item.role) for item in memberships] == [(existing_id, "reader")]
        else:
            assert memberships == []


@pytest.mark.asyncio
async def test_reset_admin_password_cli_is_local_interactive_and_revokes_old_credentials(
    identity_schema: tuple[str, Engine, FastAPI],
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    _, engine, test_app = identity_schema
    from sokrat import cli

    login_value = f"first-admin-reset-{uuid4().hex[:8]}@example.test"
    admin = seed_subject(engine, login_value, role="admin")
    now = datetime.now(UTC)
    with Session(engine) as db:
        db.add(
            LoginSession(
                subject_id=admin.id,
                token_hash="a" * 64,
                created_at=now,
                last_seen_at=now,
                expires_at=now + timedelta(days=1),
            )
        )
        db.add(
            ResetToken(
                subject_id=admin.id,
                token_hash="b" * 64,
                created_at=now,
                expires_at=now + timedelta(minutes=30),
            )
        )
        db.commit()

    password = "Sokrat-new8!"
    prompts = iter([f"  {login_value}  "])
    password_prompts = iter([password, password])
    settings = test_app.state.settings.model_copy(update={"app_env": "development"})
    monkeypatch.setattr("builtins.input", lambda _prompt: next(prompts))
    monkeypatch.setattr(cli.getpass, "getpass", lambda _prompt: next(password_prompts))
    monkeypatch.setattr(cli, "Settings", lambda: settings)
    monkeypatch.setattr(cli, "create_database_engine", lambda _settings: engine)
    monkeypatch.setattr(cli.sys, "stdin", type("Terminal", (), {"isatty": lambda _self: True})())

    result = cli.main(["reset-admin-password"])
    captured = capsys.readouterr()

    assert result == 0
    assert password not in captured.out
    assert password not in captured.err
    with Session(engine) as db:
        subject = db.scalar(select(Subject).where(Subject.login == login_value))
        assert subject is not None
        assert subject.is_active
        assert "admin" in [assignment.role for assignment in subject.assignments]
        sessions = db.scalars(select(LoginSession).where(LoginSession.subject_id == admin.id)).all()
        reset_tokens = db.scalars(select(ResetToken).where(ResetToken.subject_id == admin.id)).all()
        assert sessions and all(session.revoked_at is not None for session in sessions)
        assert reset_tokens and all(token.revoked_at is not None for token in reset_tokens)

    async with client_for_test_app(test_app) as client:
        old_password = await post_with_csrf(
            client,
            "/api/v1/auth/login",
            {"login": login_value, "password": TEST_PASSWORD},
        )
        new_password = await post_with_csrf(
            client,
            "/api/v1/auth/login",
            {"login": login_value, "password": password},
        )

    assert old_password.status_code == 401
    assert new_password.status_code == 200
    assert new_password.json()["roles"] == ["admin"]


@pytest.mark.asyncio
async def test_invitation_is_single_use_and_creates_the_invited_role(
    identity_schema: tuple[str, Engine, FastAPI],
) -> None:
    _, engine, test_app = identity_schema
    admin, organization = seed_admin_org(engine, "invite-admin@example.test")
    target_id = uuid4()
    expires_at = (datetime.now(UTC) + timedelta(days=1)).isoformat()

    async with client_for_test_app(test_app) as admin_client:
        admin_login = await post_with_csrf(
            admin_client,
            "/api/v1/auth/login",
            {"login": "invite-admin@example.test", "password": TEST_PASSWORD},
        )
        assert admin_login.status_code == 200
        invitation = await post_with_csrf(
            admin_client,
            "/api/v1/admin/invitations",
            {"subject_id": str(target_id), "role": "reader", "expires_at": expires_at},
        )
        invalid_admin_role = await post_with_csrf(
            admin_client,
            "/api/v1/admin/invitations",
            {"subject_id": str(uuid4()), "role": "admin", "expires_at": expires_at},
        )
    assert invitation.status_code == 201
    assert invalid_admin_role.status_code == 422
    raw_invitation = invitation.json()["token"]

    async with client_for_test_app(test_app) as invitee:
        too_short = await post_with_csrf(
            invitee,
            "/api/v1/auth/accept-invite",
            {
                "token": raw_invitation,
                "login": "invited-reader@example.test",
                "password": "Sokrat7",
            },
        )
        accepted = await post_with_csrf(
            invitee,
            "/api/v1/auth/accept-invite",
            {
                "token": raw_invitation,
                "login": "invited-reader@example.test",
                "password": "Sokrat8!",
            },
        )
        replay = await post_with_csrf(
            invitee,
            "/api/v1/auth/accept-invite",
            {
                "token": raw_invitation,
                "login": "invited-reader@example.test",
                "password": "Sokrat8!",
            },
        )
        invitee_login = await post_with_csrf(
            invitee,
            "/api/v1/auth/login",
            {"login": "invited-reader@example.test", "password": "Sokrat8!"},
        )

    assert too_short.status_code == 422
    assert accepted.status_code == 201
    assert accepted.json()["id"] == str(target_id)
    assert accepted.json()["roles"] == ["reader"]
    assert replay.status_code == 400
    assert invitee_login.status_code == 200
    with Session(engine) as session:
        memberships = session.scalars(
            select(Membership).where(Membership.subject_id == UUID(accepted.json()["id"]))
        ).all()
    assert [(item.org_id, item.role) for item in memberships] == [(organization.id, "reader")]


@pytest.mark.asyncio
async def test_invitation_requires_an_organization_admin(
    identity_schema: tuple[str, Engine, FastAPI],
) -> None:
    _, engine, test_app = identity_schema
    seed_subject(engine, "global-only-admin@example.test", role="admin")
    expires_at = (datetime.now(UTC) + timedelta(days=1)).isoformat()
    async with client_for_test_app(test_app) as admin_client:
        login = await post_with_csrf(
            admin_client,
            "/api/v1/auth/login",
            {"login": "global-only-admin@example.test", "password": TEST_PASSWORD},
        )
        assert login.status_code == 200
        invitation = await post_with_csrf(
            admin_client,
            "/api/v1/admin/invitations",
            {"subject_id": str(uuid4()), "role": "reader", "expires_at": expires_at},
        )
    assert invitation.status_code == 403


@pytest.mark.asyncio
async def test_invitation_cannot_be_replaced_by_a_different_organization(
    identity_schema: tuple[str, Engine, FastAPI],
) -> None:
    _, engine, test_app = identity_schema
    _, first_org = seed_admin_org(engine, "invite-org-one@example.test")
    seed_admin_org(engine, "invite-org-two@example.test")
    target_id = uuid4()
    expires_at = (datetime.now(UTC) + timedelta(days=1)).isoformat()

    async with client_for_test_app(test_app) as first_admin:
        assert (
            await post_with_csrf(
                first_admin,
                "/api/v1/auth/login",
                {"login": "invite-org-one@example.test", "password": TEST_PASSWORD},
            )
        ).status_code == 200
        first_invitation = await post_with_csrf(
            first_admin,
            "/api/v1/admin/invitations",
            {"subject_id": str(target_id), "role": "author", "expires_at": expires_at},
        )

    async with client_for_test_app(test_app) as second_admin:
        assert (
            await post_with_csrf(
                second_admin,
                "/api/v1/auth/login",
                {"login": "invite-org-two@example.test", "password": TEST_PASSWORD},
            )
        ).status_code == 200
        second_invitation = await post_with_csrf(
            second_admin,
            "/api/v1/admin/invitations",
            {"subject_id": str(target_id), "role": "reader", "expires_at": expires_at},
        )

    assert first_invitation.status_code == 201
    assert second_invitation.status_code == 409
    with Session(engine) as session:
        active = session.scalars(
            select(Invitation).where(
                Invitation.subject_id == target_id,
                Invitation.used_at.is_(None),
                Invitation.revoked_at.is_(None),
            )
        ).all()
    assert len(active) == 1
    assert active[0].org_id == first_org.id


@pytest.mark.asyncio
async def test_reissuing_invitation_invalidates_the_previous_role_token(
    identity_schema: tuple[str, Engine, FastAPI],
) -> None:
    _, engine, test_app = identity_schema
    seed_admin_org(engine, "invite-reissue-admin@example.test")
    target_id = uuid4()
    expires_at = (datetime.now(UTC) + timedelta(days=1)).isoformat()

    async with client_for_test_app(test_app) as admin_client:
        login = await post_with_csrf(
            admin_client,
            "/api/v1/auth/login",
            {"login": "invite-reissue-admin@example.test", "password": TEST_PASSWORD},
        )
        assert login.status_code == 200
        old_invitation = await post_with_csrf(
            admin_client,
            "/api/v1/admin/invitations",
            {"subject_id": str(target_id), "role": "author", "expires_at": expires_at},
        )
        replacement = await post_with_csrf(
            admin_client,
            "/api/v1/admin/invitations",
            {"subject_id": str(target_id), "role": "reader", "expires_at": expires_at},
        )
    assert old_invitation.status_code == 201
    assert replacement.status_code == 201

    async with client_for_test_app(test_app) as invitee:
        stale = await post_with_csrf(
            invitee,
            "/api/v1/auth/accept-invite",
            {
                "token": old_invitation.json()["token"],
                "login": "stale-invite@example.test",
                "password": TEST_PASSWORD,
            },
        )
        accepted = await post_with_csrf(
            invitee,
            "/api/v1/auth/accept-invite",
            {
                "token": replacement.json()["token"],
                "login": "current-invite@example.test",
                "password": TEST_PASSWORD,
            },
        )

    assert stale.status_code == 400
    assert accepted.status_code == 201
    assert accepted.json()["roles"] == ["reader"]


@pytest.mark.asyncio
async def test_expired_password_reset_token_is_rejected(
    identity_schema: tuple[str, Engine, FastAPI],
) -> None:
    _, engine, test_app = identity_schema
    _admin, organization = seed_admin_org(engine, "reset-admin@example.test")
    target = seed_subject(engine, "reset-reader@example.test")
    add_org_member(engine, organization.id, target.id)
    expires_at = (datetime.now(UTC) + timedelta(minutes=10)).isoformat()

    async with client_for_test_app(test_app) as admin_client:
        admin_login = await post_with_csrf(
            admin_client,
            "/api/v1/auth/login",
            {"login": "reset-admin@example.test", "password": TEST_PASSWORD},
        )
        assert admin_login.status_code == 200
        issued = await post_with_csrf(
            admin_client,
            "/api/v1/admin/reset-tokens",
            {"subject_id": str(target.id), "expires_at": expires_at},
        )
    assert issued.status_code == 201

    with Session(engine) as db:
        reset_record = db.get(ResetToken, UUID(issued.json()["id"]))
        assert reset_record is not None
        reset_record.created_at = datetime.now(UTC) - timedelta(hours=2)
        reset_record.expires_at = datetime.now(UTC) - timedelta(hours=1)
        db.commit()

    async with client_for_test_app(test_app) as client:
        response = await post_with_csrf(
            client,
            "/api/v1/auth/reset-password",
            {"token": issued.json()["token"], "new_password": "updated-password-42"},
        )

    assert response.status_code == 400
    assert response.json()["error"]["code"] == "CODE_INVALID"


@pytest.mark.asyncio
async def test_password_reset_revokes_existing_session_and_token_replay_fails(
    identity_schema: tuple[str, Engine, FastAPI],
) -> None:
    _, engine, test_app = identity_schema
    target = seed_subject(engine, "reset-revoke-reader@example.test")
    _admin, organization = seed_admin_org(engine, "reset-revoke-admin@example.test")
    add_org_member(engine, organization.id, target.id)
    expires_at = (datetime.now(UTC) + timedelta(minutes=10)).isoformat()

    async with client_for_test_app(test_app) as target_client:
        login = await post_with_csrf(
            target_client,
            "/api/v1/auth/login",
            {"login": "reset-revoke-reader@example.test", "password": TEST_PASSWORD},
        )
        assert login.status_code == 200
        assert (await target_client.get("/api/v1/me")).status_code == 200

        async with client_for_test_app(test_app) as admin_client:
            admin_login = await post_with_csrf(
                admin_client,
                "/api/v1/auth/login",
                {"login": "reset-revoke-admin@example.test", "password": TEST_PASSWORD},
            )
            assert admin_login.status_code == 200
            issued = await post_with_csrf(
                admin_client,
                "/api/v1/admin/reset-tokens",
                {"subject_id": str(target.id), "expires_at": expires_at},
            )
        assert issued.status_code == 201

        reset_payload = {
            "token": issued.json()["token"],
            "new_password": "replacement-password-42",
        }
        reset = await post_with_csrf(target_client, "/api/v1/auth/reset-password", reset_payload)
        assert reset.status_code == 204
        assert (await target_client.get("/api/v1/me")).status_code == 401
        replay = await post_with_csrf(target_client, "/api/v1/auth/reset-password", reset_payload)

    assert replay.status_code == 400


@pytest.mark.asyncio
async def test_reissuing_reset_token_invalidates_the_previous_token(
    identity_schema: tuple[str, Engine, FastAPI],
) -> None:
    _, engine, test_app = identity_schema
    target = seed_subject(engine, "reset-reissue-reader@example.test")
    _admin, organization = seed_admin_org(engine, "reset-reissue-admin@example.test")
    add_org_member(engine, organization.id, target.id)
    expires_at = (datetime.now(UTC) + timedelta(minutes=10)).isoformat()

    async with client_for_test_app(test_app) as admin_client:
        login = await post_with_csrf(
            admin_client,
            "/api/v1/auth/login",
            {"login": "reset-reissue-admin@example.test", "password": TEST_PASSWORD},
        )
        assert login.status_code == 200
        first = await post_with_csrf(
            admin_client,
            "/api/v1/admin/reset-tokens",
            {"subject_id": str(target.id), "expires_at": expires_at},
        )
        second = await post_with_csrf(
            admin_client,
            "/api/v1/admin/reset-tokens",
            {"subject_id": str(target.id), "expires_at": expires_at},
        )
    assert first.status_code == 201
    assert second.status_code == 201

    async with client_for_test_app(test_app) as client:
        stale = await post_with_csrf(
            client,
            "/api/v1/auth/reset-password",
            {"token": first.json()["token"], "new_password": "new-reset-password-42"},
        )
        current = await post_with_csrf(
            client,
            "/api/v1/auth/reset-password",
            {"token": second.json()["token"], "new_password": "new-reset-password-43"},
        )

    assert stale.status_code == 400
    assert current.status_code == 204


@pytest.mark.asyncio
async def test_admin_cannot_issue_reset_token_for_another_organizations_member(
    identity_schema: tuple[str, Engine, FastAPI],
) -> None:
    _, engine, test_app = identity_schema
    _admin, admin_org = seed_admin_org(engine, "reset-scope-admin@example.test")
    admin_org_id = admin_org.id
    target = seed_subject(engine, "reset-scope-reader@example.test")
    other_org = Organization(slug=f"other-{uuid4().hex}", name="Other synthetic organization")
    with Session(engine) as db:
        db.add(other_org)
        db.flush()
        other_org_id = other_org.id
        db.add(Membership(org_id=other_org.id, subject_id=target.id, role="reader"))
        db.commit()

    expires_at = (datetime.now(UTC) + timedelta(minutes=10)).isoformat()
    async with client_for_test_app(test_app) as admin_client:
        login = await post_with_csrf(
            admin_client,
            "/api/v1/auth/login",
            {"login": "reset-scope-admin@example.test", "password": TEST_PASSWORD},
        )
        assert login.status_code == 200
        response = await post_with_csrf(
            admin_client,
            "/api/v1/admin/reset-tokens",
            {"subject_id": str(target.id), "expires_at": expires_at},
        )

    assert admin_org_id != other_org_id
    assert response.status_code == 404
    with Session(engine) as db:
        assert db.scalar(select(ResetToken).where(ResetToken.subject_id == target.id)) is None


@pytest.mark.asyncio
async def test_password_reset_revokes_every_outstanding_reset_token(
    identity_schema: tuple[str, Engine, FastAPI],
) -> None:
    _, engine, test_app = identity_schema
    target = seed_subject(engine, "reset-sibling-reader@example.test")
    from sokrat.modules.identity.service import _digest

    now = datetime.now(UTC)
    raw_tokens = [secrets.token_urlsafe(32), secrets.token_urlsafe(32)]
    with Session(engine) as db:
        for raw_token in raw_tokens:
            db.add(
                ResetToken(
                    subject_id=target.id,
                    token_hash=_digest(test_app.state.settings, "password-reset", raw_token),
                    created_at=now,
                    expires_at=now + timedelta(minutes=10),
                )
            )
        db.commit()

    async with client_for_test_app(test_app) as client:
        first = await post_with_csrf(
            client,
            "/api/v1/auth/reset-password",
            {"token": raw_tokens[0], "new_password": "first-reset-password-42"},
        )
        sibling = await post_with_csrf(
            client,
            "/api/v1/auth/reset-password",
            {"token": raw_tokens[1], "new_password": "second-reset-password-42"},
        )

    assert first.status_code == 204
    assert sibling.status_code == 400


def test_concurrent_login_and_password_reset_serialize_on_the_subject_row(
    identity_schema: tuple[str, Engine, FastAPI],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _, engine, test_app = identity_schema
    settings = test_app.state.settings
    subject = seed_subject(engine, "race-reader@example.test")
    from sokrat.modules.identity import service

    with Session(engine) as db:
        _reset_record, raw_reset_token = service.create_reset_token(
            db,
            settings,
            subject.id,
            datetime.now(UTC) + timedelta(minutes=10),
            subject.id,
        )

    verify_entered = threading.Event()
    allow_login = threading.Event()
    reset_lock_attempted = threading.Event()
    reset_thread_id: list[int] = []
    original_verify = service.verify_password

    def pause_after_password_verification(encoded: str, password: str) -> bool:
        verified = original_verify(encoded, password)
        verify_entered.set()
        if not allow_login.wait(timeout=10):
            raise TimeoutError("test did not release the login transaction")
        return verified

    def observe_reset_subject_lock(
        _connection, _cursor, statement: str, _parameters, _context, _executemany
    ) -> None:
        if (
            reset_thread_id
            and threading.get_ident() == reset_thread_id[0]
            and "identity_subjects" in statement
            and "FOR UPDATE" in statement.upper()
        ):
            reset_lock_attempted.set()

    monkeypatch.setattr(service, "verify_password", pause_after_password_verification)
    monkeypatch.setattr(service, "hash_password", lambda _password: "synthetic-updated-hash")
    event.listen(engine, "before_cursor_execute", observe_reset_subject_lock)

    def perform_login():
        with Session(engine) as db:
            return service.authenticate(
                db,
                settings,
                "race-reader@example.test",
                TEST_PASSWORD,
                "203.0.113.10",
                None,
            )

    def perform_reset() -> None:
        reset_thread_id.append(threading.get_ident())
        with Session(engine) as db:
            service.reset_password(
                db,
                settings,
                raw_reset_token,
                "race-updated-password-42",
            )

    try:
        with ThreadPoolExecutor(max_workers=2) as executor:
            login_future = executor.submit(perform_login)
            reset_was_waiting_for_login = False
            try:
                assert verify_entered.wait(timeout=5)
                reset_future = executor.submit(perform_reset)
                assert reset_lock_attempted.wait(timeout=5)
                try:
                    reset_future.result(timeout=1)
                except FutureTimeoutError:
                    reset_was_waiting_for_login = True
            finally:
                allow_login.set()
            login_result = login_future.result(timeout=10)
            reset_future.result(timeout=10)
    finally:
        event.remove(engine, "before_cursor_execute", observe_reset_subject_lock)

    assert reset_was_waiting_for_login
    assert login_result is not None
    raw_session_token = login_result[1]
    session_hash = service._digest(settings, "session", raw_session_token)
    with Session(engine) as db:
        stored_session = db.scalar(
            select(LoginSession).where(LoginSession.token_hash == session_hash)
        )
    assert stored_session is not None
    assert stored_session.revoked_at is not None


@pytest.mark.asyncio
async def test_idle_session_expiry_is_enforced(
    identity_schema: tuple[str, Engine, FastAPI],
) -> None:
    _, engine, test_app = identity_schema
    subject = seed_subject(engine, "idle-reader@example.test")
    async with client_for_test_app(test_app) as client:
        login = await post_with_csrf(
            client,
            "/api/v1/auth/login",
            {"login": "idle-reader@example.test", "password": TEST_PASSWORD},
        )
        assert login.status_code == 200
        assert client.cookies.get("sokrat_session")
        with Session(engine) as db:
            stored = db.scalar(
                select(LoginSession)
                .where(LoginSession.subject_id == subject.id)
                .order_by(LoginSession.created_at.desc())
            )
            assert stored is not None
            stored.last_seen_at = datetime.now(UTC) - timedelta(hours=13)
            db.commit()
        expired = await client.get("/api/v1/me")

    assert expired.status_code == 401


@pytest.mark.asyncio
async def test_separate_test_clients_do_not_share_login_throttle_by_accidental_ip(
    identity_schema: tuple[str, Engine, FastAPI], monkeypatch: pytest.MonkeyPatch
) -> None:
    _, engine, test_app = identity_schema
    seed_subject(engine, "isolated-reader@example.test")
    monkeypatch.setattr(sys.modules[__name__], "uuid4", lambda: UUID(int=1))
    failing_client = client_for_test_app(test_app)
    valid_client = client_for_test_app(test_app)

    for _ in range(5):
        failed = await post_with_csrf(
            failing_client,
            "/api/v1/auth/login",
            {"login": "isolated-reader@example.test", "password": "incorrect-password-1"},
        )
        assert failed.status_code == 401

    login = await post_with_csrf(
        valid_client,
        "/api/v1/auth/login",
        {"login": "isolated-reader@example.test", "password": TEST_PASSWORD},
    )

    assert login.status_code == 200


@pytest.mark.asyncio
async def test_author_cannot_issue_admin_invitation_or_admin_role(
    identity_schema: tuple[str, Engine, FastAPI],
) -> None:
    _, engine, test_app = identity_schema
    author = seed_subject(engine, "author@example.test", role="author")
    base = {
        "subject_id": str(author.id),
        "expires_at": (datetime.now(UTC) + timedelta(days=1)).isoformat(),
    }
    async with client_for_test_app(test_app) as client:
        author_login = await post_with_csrf(
            client,
            "/api/v1/auth/login",
            {"login": "author@example.test", "password": TEST_PASSWORD},
        )
        assert author_login.status_code == 200
        grant_admin = await post_with_csrf(
            client,
            "/api/v1/admin/invitations",
            {**base, "role": "admin"},
        )
        issue_reader = await post_with_csrf(
            client,
            "/api/v1/admin/invitations",
            {**base, "role": "reader"},
        )

    assert grant_admin.status_code == 403
    assert issue_reader.status_code == 403


@pytest.mark.asyncio
async def test_unknown_invitation_tokens_share_a_persistent_peer_attempt_limit(
    identity_schema: tuple[str, Engine, FastAPI],
) -> None:
    _, _, test_app = identity_schema

    async with client_for_test_app(test_app) as client:
        responses = [
            await post_with_csrf(
                client,
                "/api/v1/auth/accept-invite",
                {
                    "token": secrets.token_urlsafe(32),
                    "login": f"synthetic-invitee-{attempt}@example.test",
                    "password": "synthetic-password-42",
                },
            )
            for attempt in range(6)
        ]

    assert [response.status_code for response in responses] == [400] * 5 + [429]


@pytest.mark.asyncio
async def test_invitation_attempt_limit_is_shared_by_subject_across_rotated_tokens(
    identity_schema: tuple[str, Engine, FastAPI],
) -> None:
    _, _, test_app = identity_schema
    seed_admin_org(identity_schema[1], "invite-throttle-admin@example.test")
    target_id = uuid4()
    expires_at = (datetime.now(UTC) + timedelta(days=1)).isoformat()

    async with client_for_test_app(test_app) as admin_client:
        admin_login = await post_with_csrf(
            admin_client,
            "/api/v1/auth/login",
            {"login": "invite-throttle-admin@example.test", "password": TEST_PASSWORD},
        )
        assert admin_login.status_code == 200
        invitations = [
            await post_with_csrf(
                admin_client,
                "/api/v1/admin/invitations",
                {"subject_id": str(target_id), "role": "reader", "expires_at": expires_at},
            )
            for _ in range(3)
        ]
    assert [response.status_code for response in invitations] == [201, 201, 201]

    async with client_for_test_app(test_app) as invitee:
        stale_attempts = [
            await post_with_csrf(
                invitee,
                "/api/v1/auth/accept-invite",
                {
                    "token": invitations[0].json()["token"],
                    "login": f"synthetic-stale-invitee-{attempt}@example.test",
                    "password": "synthetic-password-42",
                },
            )
            for attempt in range(5)
        ]
        blocked_stale_token = await post_with_csrf(
            invitee,
            "/api/v1/auth/accept-invite",
            {
                "token": invitations[1].json()["token"],
                "login": "synthetic-stale-invitee-six@example.test",
                "password": "synthetic-password-42",
            },
        )
        current_token = await post_with_csrf(
            invitee,
            "/api/v1/auth/accept-invite",
            {
                "token": invitations[2].json()["token"],
                "login": "synthetic-active-invitee@example.test",
                "password": "synthetic-password-42",
            },
        )

    assert [response.status_code for response in stale_attempts] == [400] * 5
    assert blocked_stale_token.status_code == 429
    assert current_token.status_code == 201


@pytest.mark.asyncio
async def test_reset_attempt_limit_is_shared_by_subject_across_rotated_tokens(
    identity_schema: tuple[str, Engine, FastAPI],
) -> None:
    _, engine, test_app = identity_schema
    target = seed_subject(engine, "reset-throttle-reader@example.test")
    _admin, organization = seed_admin_org(engine, "reset-throttle-admin@example.test")
    add_org_member(engine, organization.id, target.id)
    expires_at = (datetime.now(UTC) + timedelta(minutes=10)).isoformat()

    async with client_for_test_app(test_app) as admin_client:
        admin_login = await post_with_csrf(
            admin_client,
            "/api/v1/auth/login",
            {"login": "reset-throttle-admin@example.test", "password": TEST_PASSWORD},
        )
        assert admin_login.status_code == 200
        first = await post_with_csrf(
            admin_client,
            "/api/v1/admin/reset-tokens",
            {"subject_id": str(target.id), "expires_at": expires_at},
        )
        second = await post_with_csrf(
            admin_client,
            "/api/v1/admin/reset-tokens",
            {"subject_id": str(target.id), "expires_at": expires_at},
        )
        third = await post_with_csrf(
            admin_client,
            "/api/v1/admin/reset-tokens",
            {"subject_id": str(target.id), "expires_at": expires_at},
        )
    assert first.status_code == second.status_code == third.status_code == 201

    async with client_for_test_app(test_app) as client:
        stale_attempts = [
            await post_with_csrf(
                client,
                "/api/v1/auth/reset-password",
                {
                    "token": first.json()["token"],
                    "new_password": "synthetic-new-password-42",
                },
            )
            for _ in range(5)
        ]
        blocked_stale_token = await post_with_csrf(
            client,
            "/api/v1/auth/reset-password",
            {
                "token": second.json()["token"],
                "new_password": "synthetic-new-password-43",
            },
        )
        current_token = await post_with_csrf(
            client,
            "/api/v1/auth/reset-password",
            {
                "token": third.json()["token"],
                "new_password": "synthetic-new-password-44",
            },
        )

    assert [response.status_code for response in stale_attempts] == [400] * 5
    assert blocked_stale_token.status_code == 429
    assert current_token.status_code == 204
