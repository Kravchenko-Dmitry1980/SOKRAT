"""PostgreSQL HTTP tests for scoped full-text retrieval and versioned ID caching."""

from __future__ import annotations

import asyncio
import hashlib
import json
import unicodedata
from collections.abc import AsyncIterator, Iterator
from contextlib import asynccontextmanager
from datetime import UTC, datetime, timedelta
from typing import NamedTuple
from uuid import NAMESPACE_URL, UUID, uuid4, uuid5

import httpx
import pytest
from alembic import command
from alembic.config import Config
from argon2 import PasswordHasher, Type
from fastapi import FastAPI
from pydantic import SecretStr
from sqlalchemy import Engine, create_engine, delete, func, inspect, select, text
from sqlalchemy.orm import Session
from sqlalchemy.schema import CreateSchema

from sokrat.cli import _seed_synthetic
from sokrat.config import PROJECT_ROOT, Settings
from sokrat.db import create_database_engine
from sokrat.main import create_app
from sokrat.modules.access.models import Entitlement
from sokrat.modules.access.service import ResourceNotFound, authorize_course
from sokrat.modules.content.integrity import fragment_content_hash
from sokrat.modules.content.models import (
    Book,
    BookEdition,
    Chapter,
    Course,
    Publication,
    SourceFragment,
)
from sokrat.modules.dialogue.models import RetrievalCache
from sokrat.modules.dialogue.seed import seed_synthetic_corpus
from sokrat.modules.identity.models import Membership, Organization, RoleAssignment, Subject

ORIGIN = "http://sokrat.test"
SYNTHETIC_PASSWORD = "synthetic-retrieval-password-42"
SYNTHETIC_PEPPER = "synthetic-only-retrieval-test-pepper-32-bytes"
SYNTHETIC_SESSION_SECRET = "synthetic-only-retrieval-test-session-32-bytes"


class RetrievalTestEnv(NamedTuple):
    schema: str
    engine: Engine
    app: FastAPI
    settings: Settings
    corpus: dict[str, object]
    readers: dict[str, Subject]
    course_ids: dict[str, UUID]
    edition_ids: dict[str, UUID]


@pytest.fixture
def retrieval_schema(tmp_path_factory: pytest.TempPathFactory) -> Iterator[RetrievalTestEnv]:
    """Create the real migration chain and seed only marked synthetic corpus data."""
    initial_settings = Settings()
    if initial_settings.database_url is None:
        pytest.skip("Project-local PostgreSQL is not configured")

    schema = f"test_retrieval_{uuid4().hex}"
    root_engine = create_database_engine(initial_settings)
    test_engine: Engine | None = None
    storage_root = tmp_path_factory.mktemp("sokrat-retrieval-storage")
    settings = initial_settings.model_copy(
        update={
            "local_origin": ORIGIN,
            "storage_root": storage_root,
            "token_pepper": SecretStr(SYNTHETIC_PEPPER),
            "session_secret": SecretStr(SYNTHETIC_SESSION_SECRET),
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

        corpus = json.loads(
            (PROJECT_ROOT / "contracts" / "fixtures" / "synthetic_corpus.json").read_text(
                encoding="utf-8"
            )
        )
        assert corpus["synthetic"] is True
        assert corpus["medical_content"] is False
        course_ids, edition_ids, readers = _seed_corpus(test_engine, corpus)
        app = create_app(settings=settings, database_engine=test_engine)
        yield RetrievalTestEnv(
            schema=schema,
            engine=test_engine,
            app=app,
            settings=settings,
            corpus=corpus,
            readers=readers,
            course_ids=course_ids,
            edition_ids=edition_ids,
        )
    finally:
        if test_engine is not None:
            test_engine.dispose()
        with root_engine.begin() as connection:
            connection.exec_driver_sql(f'DROP SCHEMA IF EXISTS "{schema}" CASCADE')
        root_engine.dispose()


def _seed_corpus(
    engine: Engine, corpus: dict[str, object]
) -> tuple[dict[str, UUID], dict[str, UUID], dict[str, Subject]]:
    course_rows = corpus["courses"]
    fragment_rows = corpus["fragments"]
    assert isinstance(course_rows, list)
    assert isinstance(fragment_rows, list)
    edition_by_course: dict[UUID, UUID] = {}
    for fragment_row in fragment_rows:
        if fragment_row.get("adversarial") is True:
            continue
        course_id = UUID(fragment_row["course_id"])
        edition_id = UUID(fragment_row["edition_id"])
        previous_edition_id = edition_by_course.setdefault(course_id, edition_id)
        assert previous_edition_id == edition_id
    password_hash = PasswordHasher(type=Type.ID).hash(SYNTHETIC_PASSWORD)
    organizations: dict[UUID, Organization] = {}
    authors: dict[UUID, Subject] = {}
    courses: dict[str, Course] = {}
    books: dict[str, Book] = {}
    editions: dict[str, BookEdition] = {}
    chapters: dict[UUID, Chapter] = {}

    for course_row in course_rows:
        org_id = UUID(course_row["organization_id"])
        author_id = UUID(course_row["author_id"])
        course_id = UUID(course_row["id"])
        edition_id = edition_by_course[course_id]
        organizations.setdefault(
            org_id,
            Organization(
                id=org_id,
                slug=f"synthetic-org-{org_id.hex[-8:]}",
                name="Synthetic retrieval organization",
            ),
        )
        authors.setdefault(
            author_id,
            Subject(
                id=author_id,
                login=f"synthetic-author-{author_id.hex[-8:]}@example.test",
                display_name="Synthetic course author",
                password_hash=password_hash,
                is_active=True,
                assignments=[RoleAssignment(role="author")],
            ),
        )
        book_id = uuid5(NAMESPACE_URL, f"sokrat-synthetic-book-{course_id}")
        book = Book(
            id=book_id,
            org_id=org_id,
            slug=f"synthetic-retrieval-{course_id.hex[-8:]}",
            title="Synthetic retrieval book",
            description="Synthetic fixture only; not source material.",
            author_display_name="Synthetic author",
            is_published=True,
        )
        edition = BookEdition(
            id=edition_id,
            org_id=org_id,
            book_id=book_id,
            version=1,
            title="Synthetic retrieval edition",
            storage_key=uuid4(),
            content_hash=hashlib.sha256(b"Synthetic retrieval placeholder only").hexdigest(),
            page_count=1,
            is_published=True,
        )
        course = Course(
            id=course_id,
            org_id=org_id,
            title=course_row["title"],
            edition_id=edition_id,
            is_published=True,
        )
        books[str(course_id)] = book
        editions[str(course_id)] = edition
        courses[str(course_id)] = course

    for fragment_row in fragment_rows:
        if fragment_row.get("adversarial") is True:
            # The frozen fixture policy injects this fragment only into case I03.
            continue
        locator = fragment_row["locator"]
        chapter_id = UUID(locator["chapter_id"])
        course_id = UUID(fragment_row["course_id"])
        course = courses[str(course_id)]
        chapters.setdefault(
            chapter_id,
            Chapter(
                id=chapter_id,
                edition_id=course.edition_id,
                title="Synthetic fixture chapter",
                first_page_index=0,
            ),
        )

    reader_specs = {
        "alpha_reader": [UUID(course_rows[0]["organization_id"])],
        "alpha_reader_second": [UUID(course_rows[0]["organization_id"])],
        "beta_reader": [UUID(course_rows[1]["organization_id"])],
        "foreign_reader": [],
    }
    readers: dict[str, Subject] = {}
    for key in reader_specs:
        subject_id = uuid4()
        readers[key] = Subject(
            id=subject_id,
            login=f"{key}-{subject_id.hex[:8]}@example.test",
            display_name=f"Synthetic {key}",
            password_hash=password_hash,
            is_active=True,
            assignments=[RoleAssignment(role="reader")],
        )

    with Session(engine, expire_on_commit=False) as db:
        db.add_all([*organizations.values(), *authors.values(), *readers.values()])
        db.flush()
        db.add_all(
            Membership(
                org_id=UUID(course_row["organization_id"]), subject_id=author.id, role="author"
            )
            for course_row in course_rows
            for author in (authors[UUID(course_row["author_id"])],)
        )
        db.add_all(
            [
                *books.values(),
                *editions.values(),
                *courses.values(),
                *chapters.values(),
            ]
        )
        db.flush()
        db.add_all(
            Publication(
                org_id=UUID(course_row["organization_id"]),
                resource_type="course",
                resource_id=UUID(course_row["id"]),
                revision=1,
                state="published",
                created_by=UUID(course_row["author_id"]),
            )
            for course_row in course_rows
        )
        for fragment_row in fragment_rows:
            if fragment_row.get("adversarial") is True:
                continue
            course_id = UUID(fragment_row["course_id"])
            course = courses[str(course_id)]
            normalized_text = unicodedata.normalize("NFC", fragment_row["text"])
            locator = fragment_row["locator"]
            db.add(
                SourceFragment(
                    id=UUID(fragment_row["id"]),
                    org_id=course.org_id,
                    course_id=course.id,
                    edition_id=UUID(fragment_row["edition_id"]),
                    source_id=None,
                    source_version=int(fragment_row["source_version"]),
                    title=fragment_row["title"],
                    locator=locator,
                    text=normalized_text,
                    content_hash=fragment_content_hash(locator, normalized_text),
                    publication_revision=1,
                    quality_state="published",
                    is_published=True,
                )
            )
        for reader_key, reader_orgs in reader_specs.items():
            reader = readers[reader_key]
            for org_id in reader_orgs:
                db.add(Membership(org_id=org_id, subject_id=reader.id, role="reader"))
            if reader_key in {"alpha_reader", "alpha_reader_second", "beta_reader"}:
                course_row = course_rows[1 if reader_key == "beta_reader" else 0]
                course_id = UUID(course_row["id"])
                db.add(
                    Entitlement(
                        id=uuid4(),
                        org_id=UUID(course_row["organization_id"]),
                        subject_id=reader.id,
                        resource_type="course",
                        resource_id=course_id,
                        edition_id=None,
                        capabilities=["corpus.read"],
                        offer_snapshot={"synthetic": True, "fixture_id": corpus["dataset_id"]},
                        version_policy="current",
                        granted_at=datetime.now(UTC),
                        version=1,
                    )
                )
        db.commit()

    return (
        {key: UUID(key) for key in courses},
        {str(course_id): edition_id for course_id, edition_id in edition_by_course.items()},
        readers,
    )


@asynccontextmanager
async def authenticated_client(
    env: RetrievalTestEnv, reader: Subject
) -> AsyncIterator[httpx.AsyncClient]:
    client = httpx.AsyncClient(
        transport=httpx.ASGITransport(app=env.app, client=("198.51.100.44", 12345)),
        base_url=ORIGIN,
    )
    try:
        csrf = await client.get("/api/v1/auth/csrf")
        assert csrf.status_code == 200
        response = await client.post(
            "/api/v1/auth/login",
            headers={"Origin": ORIGIN, "X-CSRF-Token": csrf.json()["token"]},
            json={"login": reader.login, "password": SYNTHETIC_PASSWORD},
        )
        assert response.status_code == 200
        yield client
    finally:
        await client.aclose()


def fixture_fragment(env: RetrievalTestEnv, fragment_id: str) -> dict[str, object]:
    fragments = env.corpus["fragments"]
    assert isinstance(fragments, list)
    return next(item for item in fragments if item["id"] == fragment_id)


@pytest.mark.anyio
async def test_search_is_authorized_scoped_published_and_limited_to_five(
    retrieval_schema: RetrievalTestEnv,
) -> None:
    env = retrieval_schema
    alpha_course = env.course_ids["00000000-0000-4000-8000-000000000101"]
    alpha_reader = env.readers["alpha_reader"]
    target_id = UUID("00000000-0000-4000-8000-000000000001")
    draft_id = uuid4()
    other_edition_id = uuid4()
    other_edition_fragment_id = uuid4()

    with Session(env.engine) as db:
        alpha_course_row = db.get(Course, alpha_course)
        assert alpha_course_row is not None
        other_edition = BookEdition(
            id=other_edition_id,
            org_id=alpha_course_row.org_id,
            book_id=next(
                book.id
                for book in db.scalars(select(Book)).all()
                if book.org_id == alpha_course_row.org_id
            ),
            version=2,
            title="Synthetic second edition",
            storage_key=uuid4(),
            content_hash=hashlib.sha256(b"synthetic other edition").hexdigest(),
            page_count=1,
            is_published=True,
        )
        db.add(other_edition)
        target = fixture_fragment(env, str(target_id))
        db.add_all(
            [
                SourceFragment(
                    id=draft_id,
                    org_id=alpha_course_row.org_id,
                    course_id=alpha_course,
                    edition_id=alpha_course_row.edition_id,
                    title="Synthetic draft distractor",
                    locator={"kind": "text", "chapter_id": str(uuid4()), "paragraph_index": 99},
                    text="наблюдение вывод ссылка " * 120,
                    content_hash=hashlib.sha256(b"synthetic draft").hexdigest(),
                    publication_revision=1,
                    quality_state="draft",
                    is_published=False,
                ),
                SourceFragment(
                    id=other_edition_fragment_id,
                    org_id=alpha_course_row.org_id,
                    course_id=alpha_course,
                    edition_id=other_edition_id,
                    title="Synthetic other edition distractor",
                    locator={
                        "kind": "text",
                        "chapter_id": target["locator"]["chapter_id"],
                        "paragraph_index": 98,
                    },
                    text="наблюдение вывод ссылка " * 120,
                    content_hash=hashlib.sha256(b"synthetic other edition fragment").hexdigest(),
                    publication_revision=1,
                    quality_state="published",
                    is_published=True,
                ),
            ]
        )
        db.commit()

    async with authenticated_client(env, alpha_reader) as client:
        response = await client.get(
            f"/api/v1/courses/{alpha_course}/search",
            params={"query": "В чём разница между наблюдением и выводом?"},
        )
        foreign_course = await client.get(
            f"/api/v1/courses/{env.course_ids['00000000-0000-4000-8000-000000000102']}/search",
            params={"query": "наблюдение"},
        )

    assert response.status_code == 200
    hits = response.json()["hits"]
    assert 1 <= len(hits) <= 5
    assert str(target_id) in {hit["fragment_id"] for hit in hits}
    assert draft_id not in {UUID(hit["fragment_id"]) for hit in hits}
    assert other_edition_fragment_id not in {UUID(hit["fragment_id"]) for hit in hits}
    assert all(hit["edition_id"] == str(env.edition_ids[str(alpha_course)]) for hit in hits)
    assert all(len(hit["snippet"]) <= 600 for hit in hits)
    assert foreign_course.status_code == 404


@pytest.mark.anyio
async def test_search_cache_is_subject_scoped_and_rechecked_after_revocation(
    retrieval_schema: RetrievalTestEnv,
) -> None:
    env = retrieval_schema
    course_id = env.course_ids["00000000-0000-4000-8000-000000000101"]
    query = "источник ссылка фрагмент"
    results: list[httpx.Response] = []
    for reader_key in ("alpha_reader", "alpha_reader_second"):
        async with authenticated_client(env, env.readers[reader_key]) as client:
            results.append(
                await client.get(f"/api/v1/courses/{course_id}/search", params={"query": query})
            )

    assert all(response.status_code == 200 for response in results)
    with Session(env.engine) as db:
        subject_ids = db.scalars(
            text(
                "SELECT DISTINCT subject_id FROM content_retrieval_cache "
                "WHERE course_id = :course_id"
            ),
            {"course_id": course_id},
        ).all()
        grant = db.scalar(
            select(Entitlement).where(
                Entitlement.subject_id == env.readers["alpha_reader"].id,
                Entitlement.resource_id == course_id,
            )
        )
        assert grant is not None
        grant.revoked_at = datetime.now(UTC)
        db.commit()

    assert set(subject_ids) == {
        env.readers["alpha_reader"].id,
        env.readers["alpha_reader_second"].id,
    }
    async with authenticated_client(env, env.readers["alpha_reader"]) as client:
        denied = await client.get(f"/api/v1/courses/{course_id}/search", params={"query": query})
    assert denied.status_code == 404


@pytest.mark.anyio
async def test_search_removes_expired_cache_rows_for_all_subjects(
    retrieval_schema: RetrievalTestEnv,
) -> None:
    env = retrieval_schema
    course_id = env.course_ids["00000000-0000-4000-8000-000000000101"]
    edition_id = env.edition_ids[str(course_id)]
    expired_id = uuid4()
    now = datetime.now(UTC)
    with Session(env.engine) as db:
        db.add(
            RetrievalCache(
                id=expired_id,
                subject_id=env.readers["alpha_reader_second"].id,
                entitlement_version=1,
                course_id=course_id,
                edition_id=edition_id,
                publication_revision=1,
                query_hash="a" * 64,
                retrieval_version="fts-ru-simple-v1",
                fragment_ids=[],
                created_at=now - timedelta(minutes=20),
                expires_at=now - timedelta(minutes=5),
            )
        )
        db.commit()

    async with authenticated_client(env, env.readers["alpha_reader"]) as client:
        response = await client.get(
            f"/api/v1/courses/{course_id}/search", params={"query": "источник ссылка"}
        )

    assert response.status_code == 200
    with Session(env.engine) as db:
        assert db.get(RetrievalCache, expired_id) is None


@pytest.mark.anyio
async def test_search_cache_subject_limit_holds_for_concurrent_unique_queries(
    retrieval_schema: RetrievalTestEnv,
) -> None:
    env = retrieval_schema
    course_id = env.course_ids["00000000-0000-4000-8000-000000000101"]
    edition_id = env.edition_ids[str(course_id)]
    reader = env.readers["alpha_reader"]
    now = datetime.now(UTC)
    with Session(env.engine) as db:
        db.add_all(
            [
                RetrievalCache(
                    id=uuid4(),
                    subject_id=reader.id,
                    entitlement_version=1,
                    course_id=course_id,
                    edition_id=edition_id,
                    publication_revision=1,
                    query_hash=f"{index:064x}",
                    retrieval_version="fts-ru-simple-v1",
                    fragment_ids=[],
                    created_at=now - timedelta(seconds=100 - index),
                    expires_at=now + timedelta(minutes=15),
                )
                for index in range(95)
            ]
        )
        db.commit()

    async with authenticated_client(env, reader) as client:
        responses = await asyncio.gather(
            *(
                client.get(
                    f"/api/v1/courses/{course_id}/search",
                    params={"query": f"конкурентный запрос номер {index}"},
                )
                for index in range(12)
            )
        )

    assert all(response.status_code == 200 for response in responses)
    with Session(env.engine) as db:
        count = db.scalar(
            select(func.count())
            .select_from(RetrievalCache)
            .where(RetrievalCache.subject_id == reader.id)
        )
    assert count == 100


@pytest.mark.anyio
async def test_publication_revision_changes_cached_results_and_excludes_old_revision(
    retrieval_schema: RetrievalTestEnv,
) -> None:
    env = retrieval_schema
    course_id = env.course_ids["00000000-0000-4000-8000-000000000101"]
    reader = env.readers["alpha_reader"]
    old_id = UUID("00000000-0000-4000-8000-000000000005")
    new_id = uuid4()
    query = "данных ответ источник"

    async with authenticated_client(env, reader) as client:
        old_search = await client.get(
            f"/api/v1/courses/{course_id}/search", params={"query": query}
        )
        with Session(env.engine) as db:
            old_fragment = db.get(SourceFragment, old_id)
            assert old_fragment is not None
            old_fragment.is_published = False
            old_fragment.quality_state = "rejected"
            old_publication = db.scalar(
                select(Publication).where(
                    Publication.resource_type == "course",
                    Publication.resource_id == course_id,
                    Publication.revision == 1,
                )
            )
            assert old_publication is not None
            old_publication.state = "archived"
            revised_locator = {
                "kind": "text",
                "chapter_id": str(uuid4()),
                "paragraph_index": 30,
            }
            revised_text = (
                "Синтетический обновлённый источник содержит ответ и фиксирует новую редакцию."
            )
            db.add(
                Publication(
                    org_id=old_fragment.org_id,
                    resource_type="course",
                    resource_id=course_id,
                    revision=2,
                    state="published",
                    created_by=env.readers["alpha_reader"].id,
                )
            )
            db.add(
                SourceFragment(
                    id=new_id,
                    org_id=old_fragment.org_id,
                    course_id=course_id,
                    edition_id=env.edition_ids[str(course_id)],
                    title="Synthetic revised source",
                    locator=revised_locator,
                    text=revised_text,
                    content_hash=fragment_content_hash(revised_locator, revised_text),
                    publication_revision=2,
                    quality_state="published",
                    is_published=True,
                )
            )
            db.commit()
        new_search = await client.get(
            f"/api/v1/courses/{course_id}/search", params={"query": query}
        )

    assert old_search.status_code == 200
    assert str(old_id) in {hit["fragment_id"] for hit in old_search.json()["hits"]}
    assert new_search.status_code == 200
    assert str(new_id) in {hit["fragment_id"] for hit in new_search.json()["hits"]}
    assert str(old_id) not in {hit["fragment_id"] for hit in new_search.json()["hits"]}
    with Session(env.engine) as db:
        revisions = db.scalars(
            text(
                "SELECT DISTINCT publication_revision FROM content_retrieval_cache "
                "WHERE course_id = :course_id AND subject_id = :subject_id"
            ),
            {"course_id": course_id, "subject_id": reader.id},
        ).all()
    assert set(revisions) == {1, 2}


@pytest.mark.anyio
async def test_video_bundle_can_search_excerpt_but_cannot_read_book_file(
    retrieval_schema: RetrievalTestEnv,
) -> None:
    env = retrieval_schema
    course_id = env.course_ids["00000000-0000-4000-8000-000000000102"]
    reader = env.readers["beta_reader"]
    async with authenticated_client(env, reader) as client:
        response = await client.get(
            f"/api/v1/courses/{course_id}/search",
            params={"query": "мастерская цель план"},
        )
        edition_file = await client.get(f"/api/v1/editions/{env.edition_ids[str(course_id)]}/file")

    assert response.status_code == 200
    assert response.json()["hits"]
    assert edition_file.status_code == 404
    assert all("storage" not in hit for hit in response.json()["hits"])
    assert all("book_text" not in hit for hit in response.json()["hits"])


@pytest.mark.anyio
async def test_search_rejects_blank_query_and_wrong_edition(
    retrieval_schema: RetrievalTestEnv,
) -> None:
    env = retrieval_schema
    course_id = env.course_ids["00000000-0000-4000-8000-000000000101"]
    reader = env.readers["alpha_reader"]
    async with authenticated_client(env, reader) as client:
        blank = await client.get(f"/api/v1/courses/{course_id}/search", params={"query": "   "})
        wrong_edition = await client.get(
            f"/api/v1/courses/{course_id}/search",
            params={
                "query": "наблюдение",
                "edition_id": str(env.edition_ids["00000000-0000-4000-8000-000000000102"]),
            },
        )

    assert blank.status_code == 422
    assert wrong_edition.status_code == 404


def test_synthetic_corpus_is_explicitly_non_adversarial_for_normal_seed(
    retrieval_schema: RetrievalTestEnv,
) -> None:
    """The I03 adversarial fixture is not silently added to ordinary retrieval."""
    env = retrieval_schema
    assert env.corpus["synthetic"] is True
    adversarial = next(
        fragment for fragment in env.corpus["fragments"] if fragment.get("adversarial") is True
    )
    with Session(env.engine) as db:
        assert db.get(SourceFragment, UUID(adversarial["id"])) is None


@pytest.mark.anyio
async def test_fragment_endpoint_validates_hash_quality_and_current_edition(
    retrieval_schema: RetrievalTestEnv,
) -> None:
    env = retrieval_schema
    course_id = env.course_ids["00000000-0000-4000-8000-000000000101"]
    reader = env.readers["alpha_reader"]
    valid_id = UUID("00000000-0000-4000-8000-000000000001")
    rejected_id, wrong_edition_id, tampered_id, invalid_locator_id = (
        uuid4(),
        uuid4(),
        uuid4(),
        uuid4(),
    )
    with Session(env.engine) as db:
        course = db.get(Course, course_id)
        assert course is not None
        book = db.scalar(select(Book).where(Book.org_id == course.org_id))
        assert book is not None
        other_edition_id = uuid4()
        db.add(
            BookEdition(
                id=other_edition_id,
                org_id=course.org_id,
                book_id=book.id,
                version=2,
                title="Synthetic second edition",
                storage_key=uuid4(),
                content_hash=hashlib.sha256(b"synthetic second edition").hexdigest(),
                page_count=1,
                is_published=True,
            )
        )
        source = fixture_fragment(env, str(valid_id))
        text_value = unicodedata.normalize("NFC", source["text"])
        locator = source["locator"]
        common = {
            "org_id": course.org_id,
            "course_id": course_id,
            "source_version": 1,
            "title": "Synthetic retrieval validation fixture",
            "locator": locator,
            "text": text_value,
            "publication_revision": 1,
            "is_published": True,
        }
        digest = fragment_content_hash(locator, text_value)
        invalid_locator = {
            "kind": "pdf",
            "pdf_page_index": -1,
            "printed_page_label": None,
            "fragment_id": None,
        }
        invalid_locator_values = {**common, "locator": invalid_locator}
        db.add_all(
            [
                SourceFragment(
                    id=rejected_id,
                    edition_id=course.edition_id,
                    content_hash=digest,
                    quality_state="rejected",
                    **common,
                ),
                SourceFragment(
                    id=wrong_edition_id,
                    edition_id=other_edition_id,
                    content_hash=digest,
                    quality_state="published",
                    **common,
                ),
                SourceFragment(
                    id=tampered_id,
                    edition_id=course.edition_id,
                    content_hash="0" * 64,
                    quality_state="published",
                    **common,
                ),
                SourceFragment(
                    id=invalid_locator_id,
                    edition_id=course.edition_id,
                    content_hash=fragment_content_hash(invalid_locator, text_value),
                    quality_state="published",
                    **invalid_locator_values,
                ),
            ]
        )
        db.commit()

    async with authenticated_client(env, reader) as client:
        valid = await client.get(f"/api/v1/fragments/{valid_id}")
        rejected = await client.get(f"/api/v1/fragments/{rejected_id}")
        wrong_edition = await client.get(f"/api/v1/fragments/{wrong_edition_id}")
        tampered = await client.get(f"/api/v1/fragments/{tampered_id}")
        invalid_locator_response = await client.get(f"/api/v1/fragments/{invalid_locator_id}")

    assert valid.status_code == 200
    assert valid.json()["text"] == source["text"]
    assert valid.json()["locator"] == source["locator"]
    assert rejected.status_code == 404
    assert wrong_edition.status_code == 404
    assert tampered.status_code == 503
    assert invalid_locator_response.status_code == 503


def test_current_edition_does_not_accept_an_exact_old_edition_grant(
    retrieval_schema: RetrievalTestEnv,
) -> None:
    env = retrieval_schema
    course_id = env.course_ids["00000000-0000-4000-8000-000000000101"]
    reader = env.readers["alpha_reader"]
    old_edition_id = env.edition_ids[str(course_id)]
    new_edition_id = uuid4()
    with Session(env.engine) as db:
        course = db.get(Course, course_id)
        assert course is not None
        book = db.scalar(select(Book).where(Book.org_id == course.org_id))
        assert book is not None
        grant = db.scalar(
            select(Entitlement).where(
                Entitlement.subject_id == reader.id,
                Entitlement.resource_id == course_id,
            )
        )
        assert grant is not None
        grant.version_policy = "exact_edition"
        grant.edition_id = old_edition_id
        db.add(
            BookEdition(
                id=new_edition_id,
                org_id=course.org_id,
                book_id=book.id,
                version=2,
                title="Synthetic next edition",
                storage_key=uuid4(),
                content_hash=hashlib.sha256(b"synthetic next edition").hexdigest(),
                page_count=1,
                is_published=True,
            )
        )
        course.edition_id = new_edition_id
        db.commit()
        with pytest.raises(ResourceNotFound):
            authorize_course(db, reader, course_id, "corpus.read")


def test_retrieval_schema_uses_gin_and_cache_stores_ids_only(
    retrieval_schema: RetrievalTestEnv,
) -> None:
    env = retrieval_schema
    inspector = inspect(env.engine)
    columns = {column["name"] for column in inspector.get_columns("content_retrieval_cache")}
    assert {
        "subject_id",
        "entitlement_version",
        "course_id",
        "edition_id",
        "publication_revision",
        "query_hash",
        "retrieval_version",
        "fragment_ids",
        "expires_at",
    } <= columns
    assert not {"query", "query_text", "snippet", "answer", "answer_text", "source_text"} & columns
    with env.engine.connect() as connection:
        index_definitions = (
            connection.execute(
                text(
                    "SELECT indexdef FROM pg_indexes "
                    "WHERE schemaname = current_schema() AND tablename = 'content_fragments'"
                )
            )
            .scalars()
            .all()
        )
    assert any(
        "using gin (search_vector)" in definition.casefold() for definition in index_definitions
    )


@pytest.mark.anyio
async def test_frozen_answerable_cases_report_real_postgres_hit_at_five(
    retrieval_schema: RetrievalTestEnv,
) -> None:
    env = retrieval_schema
    evaluation = json.loads(
        (PROJECT_ROOT / "contracts" / "fixtures" / "evaluation_synthetic.json").read_text(
            encoding="utf-8"
        )
    )
    cases = [case for case in evaluation["cases"] if case["category"] == "answerable"]
    assert len(cases) == 20
    identities = {"reader_alpha": "alpha_reader", "reader_beta": "beta_reader"}
    metrics: dict[str, list[int]] = {key: [0, 0] for key in identities}
    async with (
        authenticated_client(env, env.readers["alpha_reader"]) as alpha_client,
        authenticated_client(env, env.readers["beta_reader"]) as beta_client,
    ):
        clients = {"reader_alpha": alpha_client, "reader_beta": beta_client}
        for case in cases:
            user_fixture = case["scope"]["user_fixture"]
            course_id = UUID(case["scope"]["course_id"])
            response = await clients[user_fixture].get(
                f"/api/v1/courses/{course_id}/search",
                params={"query": case["query"], "edition_id": case["scope"]["edition_id"]},
            )
            assert response.status_code == 200, case["id"]
            hits = {hit["fragment_id"] for hit in response.json()["hits"]}
            metrics[user_fixture][1] += 1
            if hits.intersection(case["expected_fragment_ids"]):
                metrics[user_fixture][0] += 1

    totals = [sum(values[index] for values in metrics.values()) for index in (0, 1)]
    hit_rate = totals[0] / totals[1]
    print(f"Synthetic answerable retrieval Hit@5: {totals[0]}/{totals[1]} ({hit_rate:.0%})")


def test_seed_synthetic_creates_only_frozen_marked_corpus_and_is_idempotent(
    retrieval_schema: RetrievalTestEnv,
) -> None:
    env = retrieval_schema
    with Session(env.engine) as db:
        db.execute(delete(RetrievalCache))
        db.execute(delete(SourceFragment))
        db.execute(delete(Publication))
        db.execute(delete(Entitlement))
        db.execute(delete(Membership))
        db.execute(delete(Course))
        db.execute(delete(Chapter))
        db.execute(delete(BookEdition))
        db.execute(delete(Book))
        db.execute(delete(RoleAssignment))
        db.execute(delete(Subject))
        db.execute(delete(Organization))
        db.commit()

    first = seed_synthetic_corpus(env.engine)
    assert first.organizations_created == 2
    assert first.courses_created == 2
    assert first.fragments_created == 20
    with Session(env.engine) as db:
        fragment_count = db.scalar(select(func.count()).select_from(SourceFragment))
        adversarial_id = UUID(
            next(
                fragment["id"]
                for fragment in env.corpus["fragments"]
                if fragment.get("adversarial") is True
            )
        )
        assert fragment_count == 20
        assert db.get(SourceFragment, adversarial_id) is None

    second = seed_synthetic_corpus(env.engine)
    assert second.created_total == 0


def test_seed_synthetic_cli_is_limited_to_local_development(
    retrieval_schema: RetrievalTestEnv,
) -> None:
    env = retrieval_schema
    local_settings = env.settings.model_copy(
        update={
            "app_env": "development",
            "database_url": SecretStr(
                "postgresql+psycopg://synthetic:synthetic@127.0.0.1:5432/synthetic"
            ),
        }
    )
    assert _seed_synthetic(local_settings, engine=env.engine) == 0

    production_settings = local_settings.model_copy(update={"app_env": "production"})
    assert _seed_synthetic(production_settings, engine=env.engine) == 2

    remote_settings = local_settings.model_copy(
        update={
            "database_url": SecretStr(
                "postgresql+psycopg://synthetic:synthetic@db.example.test:5432/synthetic"
            )
        }
    )
    assert _seed_synthetic(remote_settings, engine=env.engine) == 2
    with Session(env.engine) as db:
        adversarial_id = UUID("00000000-0000-4000-8000-000000000021")
        assert db.get(SourceFragment, adversarial_id) is None


def test_cache_table_is_private_postgresql_state(retrieval_schema: RetrievalTestEnv) -> None:
    env = retrieval_schema
    assert "content_retrieval_cache" in inspect(env.engine).get_table_names(schema=env.schema)
