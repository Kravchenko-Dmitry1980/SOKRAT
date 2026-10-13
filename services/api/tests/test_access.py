"""PostgreSQL tests for SOKRAT access and protected content behavior."""

from __future__ import annotations

import asyncio
import hashlib
import hmac
import secrets
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import NamedTuple
from uuid import UUID, uuid4

import httpx
import pytest
from alembic import command
from alembic.config import Config
from argon2 import PasswordHasher, Type
from fastapi import FastAPI
from pydantic import SecretStr
from sqlalchemy import Engine, create_engine, inspect, select
from sqlalchemy.orm import Session
from sqlalchemy.schema import CreateSchema

from sokrat.config import PROJECT_ROOT, Settings
from sokrat.db import create_database_engine
from sokrat.main import create_app
from sokrat.modules.access.models import (
    AccessOffer,
    AccessRedemption,
    ActivationCode,
    AuditEvent,
    Entitlement,
)
from sokrat.modules.access.service import code_digest, issue_activation_code, revoke_entitlement
from sokrat.modules.content.integrity import fragment_content_hash
from sokrat.modules.content.models import (
    Book,
    BookEdition,
    Chapter,
    Course,
    Publication,
    SourceFragment,
)
from sokrat.modules.identity.models import Membership, Organization, RoleAssignment, Subject

ORIGIN = "http://sokrat.test"
TEST_PASSWORD = "synthetic-access-password-42"
TEST_PEPPER = "synthetic-only-access-test-pepper-32-bytes"
SYNTHETIC_PDF = b"%PDF-1.4\n% synthetic SOKRAT fixture\n1 0 obj<<>>endobj\n%%EOF\n"


class AccessTestEnv(NamedTuple):
    schema: str
    engine: Engine
    app: FastAPI
    settings: Settings
    storage_root: Path


class SeededContent(NamedTuple):
    reader_a: Subject
    reader_b: Subject
    org: Organization
    book: Book
    edition: BookEdition
    chapter: Chapter
    course: Course
    fragment: SourceFragment
    book_code: str
    course_code: str
    foreign_edition_id: UUID


@pytest.fixture(scope="module")
def access_schema(tmp_path_factory: pytest.TempPathFactory) -> Iterator[AccessTestEnv]:
    """Apply the real Alembic chain in an isolated PostgreSQL schema."""
    initial_settings = Settings()
    if initial_settings.database_url is None:
        pytest.skip("Project-local PostgreSQL is not configured")

    schema = f"test_access_{uuid4().hex}"
    root_engine = create_database_engine(initial_settings)
    test_engine: Engine | None = None
    storage_root = tmp_path_factory.mktemp("sokrat-access-storage")
    settings = initial_settings.model_copy(
        update={
            "local_origin": ORIGIN,
            "storage_root": storage_root,
            "token_pepper": SecretStr(TEST_PEPPER),
            "session_secret": SecretStr("synthetic-only-session-test-secret-32-bytes"),
        }
    )
    try:
        with root_engine.begin() as connection:
            connection.execute(CreateSchema(schema))

        test_engine = create_engine(
            initial_settings.database_url.get_secret_value(),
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

        app = create_app(settings=settings, database_engine=test_engine)
        yield AccessTestEnv(schema, test_engine, app, settings, storage_root)
    finally:
        if test_engine is not None:
            test_engine.dispose()
        with root_engine.begin() as connection:
            connection.exec_driver_sql(f'DROP SCHEMA IF EXISTS "{schema}" CASCADE')
        root_engine.dispose()


def test_access_and_content_migration_creates_permission_and_manifest_tables(
    access_schema: AccessTestEnv,
) -> None:
    tables = set(inspect(access_schema.engine).get_table_names(schema=access_schema.schema))

    assert {
        "identity_organizations",
        "identity_memberships",
        "access_offers",
        "access_activation_codes",
        "access_entitlements",
        "access_redemptions",
        "audit_events",
        "content_books",
        "content_editions",
        "content_chapters",
        "content_courses",
        "content_fragments",
    } <= tables


def _new_subject(login: str) -> Subject:
    subject = Subject(
        login=login,
        display_name=login,
        password_hash=PasswordHasher(type=Type.ID).hash(TEST_PASSWORD),
        is_active=True,
    )
    subject.assignments.append(RoleAssignment(role="reader"))
    subject.id = uuid4()
    return subject


def _make_code(
    settings: Settings,
    session: Session,
    offer: AccessOffer,
    *,
    created_by: UUID,
) -> str:
    code = f"SKR-{secrets.token_urlsafe(24)}"
    pepper = settings.token_pepper.get_secret_value()
    digest = hmac.new(pepper.encode(), code.encode(), hashlib.sha256).hexdigest()
    snapshot = {
        "offer_id": str(offer.id),
        "offer_version": offer.version,
        "title": offer.title,
        "resource_type": offer.resource_type,
        "resource_id": str(offer.resource_id),
        "edition_id": str(offer.edition_id) if offer.edition_id else None,
        "capabilities": sorted(offer.capabilities),
        "access_duration_days": offer.access_duration_days,
        "terms_text": offer.terms_text,
        "version_policy": "exact_edition" if offer.edition_id else "current",
    }
    session.add(
        ActivationCode(
            id=uuid4(),
            org_id=offer.org_id,
            offer_id=offer.id,
            code_hmac=digest,
            offer_snapshot=snapshot,
            expires_at=datetime.now(UTC) + timedelta(days=7),
            created_by=created_by,
        )
    )
    return code


def seed_content(
    access: AccessTestEnv, *, book_capabilities: list[str] | None = None
) -> SeededContent:
    """Seed explicit synthetic content and return one-time code values to the test only."""
    org = Organization(id=uuid4(), slug=f"synthetic-{uuid4().hex[:12]}", name="Synthetic Org")
    foreign_org = Organization(
        id=uuid4(), slug=f"foreign-{uuid4().hex[:12]}", name="Synthetic Foreign Org"
    )
    reader_a = _new_subject(f"reader-a-{uuid4().hex[:8]}@example.test")
    reader_b = _new_subject(f"reader-b-{uuid4().hex[:8]}@example.test")
    foreign_reader = _new_subject(f"foreign-{uuid4().hex[:8]}@example.test")
    book = Book(
        id=uuid4(),
        org_id=org.id,
        slug=f"synthetic-{uuid4().hex[:10]}",
        title="Synthetic SOKRAT book",
        description="A clearly synthetic reader fixture.",
        author_display_name="Synthetic author",
        is_published=True,
    )
    edition = BookEdition(
        id=uuid4(),
        org_id=org.id,
        book_id=book.id,
        version=1,
        title="Synthetic edition",
        storage_key=uuid4(),
        content_hash=hashlib.sha256(SYNTHETIC_PDF).hexdigest(),
        page_count=2,
        is_published=True,
    )
    chapter = Chapter(
        id=uuid4(),
        edition_id=edition.id,
        title="Synthetic opening chapter",
        first_page_index=0,
    )
    foreign_book = Book(
        id=uuid4(),
        org_id=foreign_org.id,
        slug=f"foreign-{uuid4().hex[:10]}",
        title="Foreign synthetic book",
        description="A separate synthetic organization fixture.",
        author_display_name="Synthetic author",
        is_published=True,
    )
    foreign_edition = BookEdition(
        id=uuid4(),
        org_id=foreign_org.id,
        book_id=foreign_book.id,
        version=1,
        title="Foreign synthetic edition",
        storage_key=uuid4(),
        content_hash=hashlib.sha256(SYNTHETIC_PDF).hexdigest(),
        page_count=1,
        is_published=True,
    )
    course = Course(
        id=uuid4(),
        org_id=org.id,
        title="Synthetic allowed course",
        edition_id=edition.id,
        is_published=True,
    )
    fragment_id = uuid4()
    fragment_locator = {
        "kind": "pdf",
        "pdf_page_index": 0,
        "printed_page_label": "1",
        "fragment_id": str(fragment_id),
    }
    fragment_text = "This is synthetic course text, not a real book excerpt."
    fragment = SourceFragment(
        id=fragment_id,
        org_id=org.id,
        course_id=course.id,
        edition_id=edition.id,
        title="Synthetic allowed excerpt",
        locator=fragment_locator,
        text=fragment_text,
        content_hash=fragment_content_hash(fragment_locator, fragment_text),
        publication_revision=1,
        quality_state="published",
        is_published=True,
    )
    offer_book = AccessOffer(
        id=uuid4(),
        org_id=org.id,
        title="Synthetic ebook offer",
        version=1,
        resource_type="book",
        resource_id=book.id,
        edition_id=edition.id,
        capabilities=book_capabilities or ["book.read", "book.download"],
        access_duration_days=30,
        terms_text="Synthetic test terms.",
        is_active=True,
    )
    offer_course = AccessOffer(
        id=uuid4(),
        org_id=org.id,
        title="Synthetic video bundle",
        version=1,
        resource_type="course",
        resource_id=course.id,
        edition_id=None,
        capabilities=["corpus.read"],
        access_duration_days=30,
        terms_text="Synthetic test terms.",
        is_active=True,
    )
    with Session(access.engine, expire_on_commit=False) as session:
        session.add_all([org, foreign_org, reader_a, reader_b, foreign_reader])
        session.flush()
        session.add_all(
            [
                Membership(org_id=foreign_org.id, subject_id=foreign_reader.id, role="reader"),
            ]
        )
        session.add_all([book, foreign_book])
        session.flush()
        session.add_all(
            [edition, foreign_edition, course, fragment, chapter, offer_book, offer_course]
        )
        session.flush()
        session.add(
            Publication(
                org_id=org.id,
                resource_type="course",
                resource_id=course.id,
                revision=1,
                state="published",
                created_by=reader_a.id,
            )
        )
        book_code = _make_code(access.settings, session, offer_book, created_by=reader_a.id)
        course_code = _make_code(access.settings, session, offer_course, created_by=reader_a.id)
        session.commit()

    access.storage_root.mkdir(parents=True, exist_ok=True)
    (access.storage_root / f"{edition.storage_key.hex}.pdf").write_bytes(SYNTHETIC_PDF)
    (access.storage_root / f"{foreign_edition.storage_key.hex}.pdf").write_bytes(SYNTHETIC_PDF)
    return SeededContent(
        reader_a,
        reader_b,
        org,
        book,
        edition,
        chapter,
        course,
        fragment,
        book_code,
        course_code,
        foreign_edition.id,
    )


def new_client(app: FastAPI) -> httpx.AsyncClient:
    return httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app),
        base_url=ORIGIN,
    )


async def login(client: httpx.AsyncClient, login_value: str) -> None:
    csrf_response = await client.get("/api/v1/auth/csrf")
    assert csrf_response.status_code == 200
    response = await client.post(
        "/api/v1/auth/login",
        headers={"Origin": ORIGIN, "X-CSRF-Token": csrf_response.json()["token"]},
        json={"login": login_value, "password": TEST_PASSWORD},
    )
    assert response.status_code == 200


async def redeem(
    client: httpx.AsyncClient, raw_code: str, key: UUID | None = None
) -> httpx.Response:
    csrf_response = await client.get("/api/v1/auth/csrf")
    return await client.post(
        "/api/v1/access/redeem",
        headers={
            "Origin": ORIGIN,
            "X-CSRF-Token": csrf_response.json()["token"],
            "Idempotency-Key": str(key or uuid4()),
        },
        json={"code": raw_code},
    )


@pytest.mark.anyio
async def test_guest_cannot_read_edition_file_or_receive_pdf_bytes(
    access_schema: AccessTestEnv,
) -> None:
    content = seed_content(access_schema)
    async with new_client(access_schema.app) as client:
        response = await client.get(f"/api/v1/editions/{content.edition.id}/file")

    assert response.status_code == 401
    assert b"%PDF-" not in response.content


@pytest.mark.anyio
async def test_admin_audit_uses_bounded_stable_cursor_pages(
    access_schema: AccessTestEnv,
) -> None:
    content = seed_content(access_schema)
    admin = _new_subject(f"admin-{uuid4().hex[:8]}@example.test")
    admin.assignments.append(RoleAssignment(role="admin"))
    foreign_org = Organization(
        id=uuid4(), slug=f"audit-foreign-{uuid4().hex[:8]}", name="Synthetic Foreign Audit Org"
    )
    occurred_at = datetime(2026, 10, 12, tzinfo=UTC)
    event_ids = [UUID(int=value) for value in range(100, 105)]
    foreign_event_id = UUID(int=105)

    with Session(access_schema.engine, expire_on_commit=False) as session:
        session.add_all([admin, foreign_org])
        session.flush()
        session.add(Membership(org_id=content.org.id, subject_id=admin.id, role="admin"))
        session.add_all(
            [
                AuditEvent(
                    id=event_id,
                    org_id=content.org.id,
                    actor_id=admin.id,
                    event_type=f"SyntheticAudit{index}",
                    resource_type="book",
                    resource_id=content.book.id,
                    aggregate_version=1,
                    result="success",
                    metadata_json={},
                    occurred_at=occurred_at,
                )
                for index, event_id in enumerate(event_ids)
            ]
            + [
                AuditEvent(
                    id=foreign_event_id,
                    org_id=foreign_org.id,
                    actor_id=admin.id,
                    event_type="SyntheticForeignAudit",
                    resource_type="book",
                    resource_id=content.book.id,
                    aggregate_version=1,
                    result="success",
                    metadata_json={},
                    occurred_at=occurred_at,
                )
            ]
        )
        session.commit()

    async with new_client(access_schema.app) as client:
        await login(client, admin.login or "")
        first = await client.get("/api/v1/admin/audit?limit=2")
        assert first.status_code == 200
        first_page = first.json()
        assert first_page["next_cursor"]
        second = await client.get(
            "/api/v1/admin/audit", params={"limit": 2, "cursor": first_page["next_cursor"]}
        )
        assert second.status_code == 200
        second_page = second.json()
        assert second_page["next_cursor"]
        third = await client.get(
            "/api/v1/admin/audit", params={"limit": 2, "cursor": second_page["next_cursor"]}
        )
        assert third.status_code == 200
        third_page = third.json()
        malformed_cursor = await client.get("/api/v1/admin/audit?cursor=not-a-cursor")
        oversized_page = await client.get("/api/v1/admin/audit?limit=101")

    returned_ids = [
        UUID(row["id"]) for page in (first_page, second_page, third_page) for row in page["items"]
    ]
    assert returned_ids == list(reversed(event_ids))
    assert len(returned_ids) == len(set(returned_ids))
    assert third_page["next_cursor"] is None
    assert malformed_cursor.status_code == 422
    assert oversized_page.status_code == 422


@pytest.mark.anyio
async def test_code_redemption_is_idempotent_for_the_same_owner(
    access_schema: AccessTestEnv,
) -> None:
    content = seed_content(access_schema)
    key = uuid4()
    async with new_client(access_schema.app) as client:
        await login(client, content.reader_a.login or "")
        first = await redeem(client, content.book_code, key)
        retry_same_key = await redeem(client, content.book_code, key)
        retry_new_key = await redeem(client, content.book_code)

    assert first.status_code == 200
    assert retry_same_key.status_code == 200
    assert retry_new_key.status_code == 200
    assert first.json()["id"] == retry_same_key.json()["id"] == retry_new_key.json()["id"]
    with Session(access_schema.engine) as session:
        records = session.scalars(
            select(AccessRedemption).where(
                AccessRedemption.subject_id == content.reader_a.id,
                AccessRedemption.entitlement_id == UUID(first.json()["id"]),
            )
        ).all()
        digest = code_digest(access_schema.settings, content.book_code)
        activation = session.scalar(
            select(ActivationCode).where(ActivationCode.code_hmac == digest)
        )
        assert activation is not None
        code_events = session.scalars(
            select(AuditEvent).where(
                AuditEvent.actor_id == content.reader_a.id,
                AuditEvent.resource_id == activation.id,
                AuditEvent.event_type == "CodeRedeemed",
            )
        ).all()
        grant_events = session.scalars(
            select(AuditEvent).where(
                AuditEvent.actor_id == content.reader_a.id,
                AuditEvent.resource_id == content.book.id,
                AuditEvent.event_type == "EntitlementGranted",
            )
        ).all()
    assert len(records) == 2
    assert len(code_events) == len(grant_events) == 1


def test_activation_code_stores_hmac_and_keeps_the_offer_snapshot_immutable(
    access_schema: AccessTestEnv,
) -> None:
    content = seed_content(access_schema)
    with Session(access_schema.engine, expire_on_commit=False) as session:
        offer = session.scalar(
            select(AccessOffer).where(
                AccessOffer.org_id == content.org.id,
                AccessOffer.resource_id == content.book.id,
            )
        )
        assert offer is not None
        original_title = offer.title
        raw_code = issue_activation_code(
            session,
            access_schema.settings,
            offer,
            created_by=content.reader_a.id,
            expires_at=datetime.now(UTC) + timedelta(days=7),
        )
        session.commit()
        stored = session.scalar(
            select(ActivationCode).where(
                ActivationCode.code_hmac == code_digest(access_schema.settings, raw_code)
            )
        )
        assert stored is not None
        events = session.scalars(
            select(AuditEvent).where(AuditEvent.resource_id == stored.id)
        ).all()
        snapshot = dict(stored.offer_snapshot)
        offer.title = "Changed after issue"
        offer.version += 1
        session.commit()

    assert raw_code not in stored.code_hmac
    assert len(events) == 1
    assert raw_code not in str(events[0].metadata_json)
    assert snapshot["title"] == original_title
    assert stored.offer_snapshot["title"] == original_title


@pytest.mark.anyio
async def test_read_access_does_not_imply_download_capability(
    access_schema: AccessTestEnv,
) -> None:
    content = seed_content(access_schema, book_capabilities=["book.read"])
    async with new_client(access_schema.app) as client:
        await login(client, content.reader_a.login or "")
        activation = await redeem(client, content.book_code)
        manifest = await client.get(f"/api/v1/editions/{content.edition.id}/manifest")
        reader_file = await client.get(f"/api/v1/editions/{content.edition.id}/file")
        download = await client.get(f"/api/v1/editions/{content.edition.id}/download")

    assert activation.status_code == manifest.status_code == reader_file.status_code == 200
    assert manifest.json()["can_download"] is False
    assert manifest.json()["chapters"][0]["id"] == str(content.chapter.id)
    assert reader_file.content == SYNTHETIC_PDF
    assert download.status_code == 404


@pytest.mark.anyio
async def test_book_landing_hides_edition_until_subject_has_read_access(
    access_schema: AccessTestEnv,
) -> None:
    content = seed_content(access_schema)
    async with new_client(access_schema.app) as guest:
        guest_view = await guest.get(f"/api/v1/books/{content.book.slug}")
    async with new_client(access_schema.app) as reader:
        await login(reader, content.reader_a.login or "")
        before = await reader.get(f"/api/v1/books/{content.book.slug}")
        await redeem(reader, content.book_code)
        after = await reader.get(f"/api/v1/books/{content.book.slug}")
    with Session(access_schema.engine) as session:
        stored_book = session.get(Book, content.book.id)
        assert stored_book is not None
        session.add(
            BookEdition(
                org_id=stored_book.org_id,
                book_id=stored_book.id,
                version=content.edition.version + 1,
                title="Synthetic replacement edition",
                storage_key=uuid4(),
                content_hash=hashlib.sha256(b"synthetic replacement edition").hexdigest(),
                page_count=1,
                is_published=True,
            )
        )
        session.commit()
    async with new_client(access_schema.app) as guest:
        after_replacement = await guest.get(f"/api/v1/books/{content.book.slug}")

    assert guest_view.status_code == before.status_code == after.status_code == 200
    assert guest_view.json()["access_state"] == before.json()["access_state"] == "invite_required"
    assert guest_view.json()["edition_id"] is None
    assert before.json()["edition_id"] is None
    assert after.json()["access_state"] == "open"
    assert after.json()["edition_id"] == str(content.edition.id)
    assert after_replacement.status_code == 200
    assert after_replacement.json()["slug"] == guest_view.json()["slug"] == content.book.slug
    assert after_replacement.json()["title"] == guest_view.json()["title"]
    assert after_replacement.json()["access_state"] == "invite_required"
    assert after_replacement.json()["edition_id"] is None


@pytest.mark.anyio
async def test_session_dependent_book_metadata_is_private_and_varies_by_cookie(
    access_schema: AccessTestEnv,
) -> None:
    content = seed_content(access_schema)
    async with new_client(access_schema.app) as reader:
        await login(reader, content.reader_a.login or "")
        await redeem(reader, content.book_code)
        landing = await reader.get(f"/api/v1/books/{content.book.slug}")
        manifest = await reader.get(f"/api/v1/editions/{content.edition.id}/manifest")

    assert landing.status_code == manifest.status_code == 200
    for response in (landing, manifest):
        assert response.headers.get("cache-control") == "private, no-store"
        assert response.headers.get("vary") == "Cookie"


@pytest.mark.anyio
async def test_twenty_concurrent_attempts_assign_one_code_to_one_owner(
    access_schema: AccessTestEnv,
) -> None:
    content = seed_content(access_schema)
    async with new_client(access_schema.app) as client_a, new_client(access_schema.app) as client_b:
        await login(client_a, content.reader_a.login or "")
        await login(client_b, content.reader_b.login or "")
        tasks = [
            redeem(client_a if index % 2 == 0 else client_b, content.book_code)
            for index in range(20)
        ]
        responses = await asyncio.gather(*tasks)

    winners = [response for response in responses if response.status_code == 200]
    invalid_codes = [response for response in responses if response.status_code == 400]
    rate_limited = [response for response in responses if response.status_code == 429]
    assert len(winners) == 10
    assert len(invalid_codes) == 5
    assert len(rate_limited) == 5
    winning_ids = {response.json()["id"] for response in winners}
    assert len(winning_ids) == 1
    with Session(access_schema.engine) as session:
        digest = hmac.new(
            TEST_PEPPER.encode(), content.book_code.encode(), hashlib.sha256
        ).hexdigest()
        code = session.scalar(select(ActivationCode).where(ActivationCode.code_hmac == digest))
        assert code is not None
        grants = session.scalars(
            select(Entitlement).where(Entitlement.source_code_id == code.id)
        ).all()
    assert len(grants) == 1
    assert grants[0].subject_id in {content.reader_a.id, content.reader_b.id}


@pytest.mark.anyio
async def test_activation_code_attempts_are_limited_per_subject_and_peer(
    access_schema: AccessTestEnv,
) -> None:
    content = seed_content(access_schema)
    async with new_client(access_schema.app) as client:
        await login(client, content.reader_a.login or "")
        invalid_attempts = [
            await redeem(client, f"synthetic-invalid-code-{attempt}") for attempt in range(5)
        ]
        blocked_invalid_code = await redeem(client, "synthetic-invalid-code-six")
        valid_code_after_limit = await redeem(client, content.book_code)

    assert [response.status_code for response in invalid_attempts] == [400] * 5
    assert blocked_invalid_code.status_code == 429
    assert valid_code_after_limit.status_code == 200


@pytest.mark.anyio
async def test_video_bundle_allows_course_fragment_but_not_book_file_or_download(
    access_schema: AccessTestEnv,
) -> None:
    content = seed_content(access_schema)
    async with new_client(access_schema.app) as client:
        await login(client, content.reader_a.login or "")
        activation = await redeem(client, content.course_code)
        pdf = await client.get(f"/api/v1/editions/{content.edition.id}/file")
        download = await client.get(f"/api/v1/editions/{content.edition.id}/download")
        fragment = await client.get(f"/api/v1/fragments/{content.fragment.id}")

    assert activation.status_code == 200
    assert pdf.status_code == 404
    assert download.status_code == 404
    assert fragment.status_code == 200
    assert fragment.json()["text"] == content.fragment.text


@pytest.mark.anyio
async def test_revocation_denies_head_range_and_conditional_cached_requests(
    access_schema: AccessTestEnv,
) -> None:
    content = seed_content(access_schema)
    async with new_client(access_schema.app) as client:
        await login(client, content.reader_a.login or "")
        activation = await redeem(client, content.book_code)
        path = f"/api/v1/editions/{content.edition.id}/file"
        ranged = await client.get(path, headers={"Range": "bytes=0-9"})
        head = await client.head(path)
        download = await client.get(f"/api/v1/editions/{content.edition.id}/download")
        with Session(access_schema.engine) as session:
            revoke_entitlement(
                session,
                UUID(activation.json()["id"]),
                "synthetic test revocation",
                actor_id=content.reader_a.id,
            )
            session.commit()
        after_range = await client.get(
            path,
            headers={"Range": "bytes=0-9", "If-None-Match": ranged.headers.get("etag", "")},
        )
        after_head = await client.head(path)
        after_cached = await client.get(
            path, headers={"If-None-Match": ranged.headers.get("etag", "")}
        )

    assert ranged.status_code == 206
    assert ranged.content == SYNTHETIC_PDF[:10]
    assert head.status_code == 200
    assert download.status_code == 200
    assert download.headers["content-disposition"].startswith("attachment;")
    assert ranged.headers["cache-control"] == "private, no-store"
    assert after_range.status_code == after_head.status_code == after_cached.status_code == 404
    assert after_cached.status_code != 304
    assert b"%PDF-" not in after_range.content + after_cached.content
    with Session(access_schema.engine) as session:
        revocation = session.scalar(
            select(AuditEvent).where(
                AuditEvent.actor_id == content.reader_a.id,
                AuditEvent.resource_id == content.book.id,
                AuditEvent.event_type == "EntitlementRevoked",
            )
        )
    assert revocation is not None


@pytest.mark.anyio
async def test_unknown_and_foreign_edition_ids_have_the_same_not_found_response(
    access_schema: AccessTestEnv,
) -> None:
    content = seed_content(access_schema)
    async with new_client(access_schema.app) as client:
        await login(client, content.reader_a.login or "")
        await redeem(client, content.book_code)
        unknown = await client.get(f"/api/v1/editions/{uuid4()}/manifest")
        foreign = await client.get(f"/api/v1/editions/{content.foreign_edition_id}/manifest")

    assert unknown.status_code == foreign.status_code == 404
    assert unknown.json()["error"]["code"] == foreign.json()["error"]["code"] == "NOT_FOUND"
