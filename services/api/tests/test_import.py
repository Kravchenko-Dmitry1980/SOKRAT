"""PostgreSQL and HTTP tests for private, bounded content import."""

from __future__ import annotations

import asyncio
import hashlib
import json
import zipfile
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import NamedTuple
from uuid import uuid4

import httpx
import pytest
from alembic import command
from alembic.config import Config
from argon2 import PasswordHasher, Type
from fastapi import FastAPI
from pydantic import SecretStr
from sqlalchemy import Engine, create_engine, func, select
from sqlalchemy.orm import Session
from sqlalchemy.schema import CreateSchema

from sokrat.config import PROJECT_ROOT, Settings
from sokrat.db import create_database_engine
from sokrat.main import create_app
from sokrat.modules.content.importer import (
    ImportFileError,
    parse_docx,
    parse_pdf,
    parse_text,
    validate_text_bytes,
)
from sokrat.modules.content.models import (
    Book,
    BookEdition,
    ContentAsset,
    ImportSource,
    Publication,
    SourceFragment,
)
from sokrat.modules.content.uploads import PrivateMultiPartParser, parse_private_upload_form
from sokrat.modules.identity.models import Membership, Organization, RoleAssignment, Subject
from sokrat.modules.operations.models import OperationJob

ORIGIN = "http://sokrat.test"
AUTHOR_PASSWORD = "synthetic-import-password-42"


class ImportTestEnv(NamedTuple):
    schema: str
    engine: Engine
    app: FastAPI
    settings: Settings
    storage_root: Path


@pytest.fixture
def import_schema(tmp_path_factory: pytest.TempPathFactory) -> Iterator[ImportTestEnv]:
    """Apply the real Alembic chain in a unique PostgreSQL schema."""
    initial_settings = Settings()
    if initial_settings.database_url is None:
        pytest.skip("Project-local PostgreSQL is not configured")

    schema = f"test_import_{uuid4().hex}"
    root_engine = create_database_engine(initial_settings)
    test_engine: Engine | None = None
    storage_root = tmp_path_factory.mktemp("sokrat-import-storage")
    settings = initial_settings.model_copy(
        update={
            "local_origin": ORIGIN,
            "storage_root": storage_root,
            "token_pepper": SecretStr("synthetic-only-import-test-pepper-32-bytes"),
            "session_secret": SecretStr("synthetic-only-import-test-session-32-bytes"),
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
        yield ImportTestEnv(schema, test_engine, app, settings, storage_root)
    finally:
        if test_engine is not None:
            test_engine.dispose()
        with root_engine.begin() as connection:
            connection.exec_driver_sql(f'DROP SCHEMA IF EXISTS "{schema}" CASCADE')
        root_engine.dispose()


def seed_author(env: ImportTestEnv) -> tuple[Subject, Organization]:
    org = Organization(slug=f"synthetic-{uuid4().hex[:12]}", name="Synthetic Import Org")
    author = Subject(
        login=f"import-{uuid4().hex[:12]}@example.test",
        display_name="Synthetic Import Author",
        password_hash=PasswordHasher(type=Type.ID).hash(AUTHOR_PASSWORD),
        is_active=True,
    )
    author.assignments.append(RoleAssignment(role="author"))
    with Session(env.engine) as db:
        db.add_all([org, author])
        db.flush()
        db.add(Membership(org_id=org.id, subject_id=author.id, role="author"))
        db.commit()
        db.refresh(author)
        db.refresh(org)
    return author, org


def new_client(app: FastAPI) -> httpx.AsyncClient:
    return httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app, client=("198.51.100.24", 12345)),
        base_url=ORIGIN,
    )


async def login_as_author(client: httpx.AsyncClient, login: str) -> None:
    csrf = await client.get("/api/v1/auth/csrf")
    assert csrf.status_code == 200
    response = await client.post(
        "/api/v1/auth/login",
        headers={"Origin": ORIGIN, "X-CSRF-Token": csrf.json()["token"]},
        json={"login": login, "password": AUTHOR_PASSWORD},
    )
    assert response.status_code == 200


def seed_book_edition(
    env: ImportTestEnv, org: Organization, content_hash: str, *, page_count: int = 1
) -> BookEdition:
    book = Book(
        org_id=org.id,
        slug=f"synthetic-{uuid4().hex[:12]}",
        title="Synthetic import book",
        description="Synthetic fixture only.",
        author_display_name="Synthetic author",
        is_published=False,
    )
    with Session(env.engine) as db:
        db.add(book)
        db.flush()
        edition = BookEdition(
            org_id=org.id,
            book_id=book.id,
            version=1,
            title=book.title,
            storage_key=uuid4(),
            content_hash=content_hash,
            page_count=page_count,
            is_published=False,
        )
        db.add(edition)
        db.commit()
        db.refresh(edition)
        return edition


async def upload_asset(
    client: httpx.AsyncClient,
    *,
    name: str,
    data: bytes,
    media_type: str,
) -> httpx.Response:
    csrf = await client.get("/api/v1/auth/csrf")
    return await client.post(
        "/api/v1/author/assets",
        headers={"Origin": ORIGIN, "X-CSRF-Token": csrf.json()["token"]},
        data={"display_name": name, "media_type": media_type},
        files={"file": (name, data, media_type)},
    )


def synthetic_pdf(
    label: str | None = "IV",
    *,
    active_action: bool = False,
    text: str = (
        "Synthetic SOKRAT import fixture contains enough text for quality review "
        "and is used only by automated technical tests."
    ),
) -> bytes:
    body = b"BT /F1 12 Tf 72 720 Td (" + text.encode("ascii") + b") Tj ET"
    active_entry = b" /OpenAction << /S /JavaScript /JS (synthetic) >>" if active_action else b""
    page_labels = (
        b" /PageLabels << /Nums [0 << /P (" + label.encode() + b") >>] >>"
        if label is not None
        else b""
    )
    objects = [
        b"<< /Type /Catalog /Pages 2 0 R" + active_entry + page_labels + b" >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] "
        b"/Resources << /Font << /F1 4 0 R >> >> /Contents 5 0 R >>",
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
        b"<< /Length " + str(len(body)).encode() + b" >>\nstream\n" + body + b"\nendstream",
    ]
    output = bytearray(b"%PDF-1.4\n")
    offsets = [0]
    for index, item in enumerate(objects, start=1):
        offsets.append(len(output))
        output.extend(f"{index} 0 obj\n".encode())
        output.extend(item)
        output.extend(b"\nendobj\n")
    xref_offset = len(output)
    output.extend(f"xref\n0 {len(objects) + 1}\n".encode())
    output.extend(b"0000000000 65535 f \n")
    for offset in offsets[1:]:
        output.extend(f"{offset:010d} 00000 n \n".encode())
    output.extend(
        (
            f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\n"
            f"startxref\n{xref_offset}\n%%EOF\n"
        ).encode()
    )
    return bytes(output)


@pytest.mark.anyio
async def test_author_can_upload_a_synthetic_source_into_private_storage(
    import_schema: ImportTestEnv,
) -> None:
    author, _org = seed_author(import_schema)
    async with new_client(import_schema.app) as client:
        await login_as_author(client, author.login or "")
        csrf = await client.get("/api/v1/auth/csrf")
        response = await client.post(
            "/api/v1/author/assets",
            headers={"Origin": ORIGIN, "X-CSRF-Token": csrf.json()["token"]},
            data={"display_name": "synthetic-import.txt", "media_type": "text/plain"},
            files={
                "file": (
                    "synthetic-import.txt",
                    b"Synthetic SOKRAT import fixture. Not a real book.",
                    "text/plain",
                )
            },
        )

    assert response.status_code == 201
    assert response.json()["display_name"] == "synthetic-import.txt"
    assert response.json()["media_type"] == "text/plain"
    assert response.json()["state"] == "ready"
    asset_id = response.json()["id"]
    with Session(import_schema.engine) as db:
        asset = db.get(ContentAsset, asset_id)
        assert asset is not None
        assert asset.storage_key.hex + ".txt" in {
            path.name for path in import_schema.storage_root.iterdir()
        }
        assert (
            asset.sha256
            == hashlib.sha256(b"Synthetic SOKRAT import fixture. Not a real book.").hexdigest()
        )
        assert "storage" not in response.text
        assert "sha256" not in response.text


@pytest.mark.anyio
async def test_upload_rejects_path_fake_mime_and_oversized_source(
    import_schema: ImportTestEnv, monkeypatch: pytest.MonkeyPatch
) -> None:
    author, _org = seed_author(import_schema)
    with Session(import_schema.engine) as db:
        initial_asset_count = db.scalar(select(func.count()).select_from(ContentAsset))
    async with new_client(import_schema.app) as client:
        await login_as_author(client, author.login or "")
        csrf = await client.get("/api/v1/auth/csrf")
        unsupported_form_response = await client.post(
            "/api/v1/author/assets",
            headers={"Origin": ORIGIN, "X-CSRF-Token": csrf.json()["token"]},
            json={"display_name": "synthetic.txt", "media_type": "text/plain"},
        )
        path_response = await upload_asset(
            client,
            name="../synthetic.txt",
            data=b"Synthetic text fixture.",
            media_type="text/plain",
        )
        fake_mime_response = await upload_asset(
            client,
            name="synthetic.txt",
            data=b"Synthetic text fixture.",
            media_type="text/html",
        )
        from sokrat.modules.content import importer

        monkeypatch.setitem(importer.MEDIA_TYPES, ".txt", ("text/plain", 8))
        oversized_response = await upload_asset(
            client,
            name="synthetic.txt",
            data=b"Synthetic fixture is over the temporary test limit.",
            media_type="text/plain",
        )

    assert unsupported_form_response.status_code == 415
    assert path_response.status_code == 422
    assert fake_mime_response.status_code == 415
    assert oversized_response.status_code == 413
    with Session(import_schema.engine) as db:
        assert db.scalar(select(func.count()).select_from(ContentAsset)) == initial_asset_count


@pytest.mark.anyio
async def test_import_idempotency_returns_one_job_and_conflicts_on_changed_target(
    import_schema: ImportTestEnv,
) -> None:
    author, org = seed_author(import_schema)
    first_edition = seed_book_edition(import_schema, org, hashlib.sha256(b"pdf-one").hexdigest())
    second_edition = seed_book_edition(import_schema, org, hashlib.sha256(b"pdf-two").hexdigest())
    key = str(uuid4())
    async with new_client(import_schema.app) as client:
        await login_as_author(client, author.login or "")
        uploaded = await upload_asset(
            client,
            name="synthetic-source.txt",
            data=b"Synthetic import text fixture for the author pipeline.",
            media_type="text/plain",
        )
        assert uploaded.status_code == 201
        payload = {
            "asset_id": uploaded.json()["id"],
            "resource_kind": "book",
            "resource_id": str(first_edition.id),
        }

        async def submit(resource_id: str) -> httpx.Response:
            csrf = await client.get("/api/v1/auth/csrf")
            return await client.post(
                "/api/v1/author/imports",
                headers={
                    "Origin": ORIGIN,
                    "X-CSRF-Token": csrf.json()["token"],
                    "Idempotency-Key": key,
                },
                json={**payload, "resource_id": resource_id},
            )

        first, repeated = await asyncio.gather(
            submit(str(first_edition.id)), submit(str(first_edition.id))
        )
        changed = await submit(str(second_edition.id))

    assert first.status_code == 202
    assert repeated.status_code == 202
    assert first.json()["id"] == repeated.json()["id"]
    assert changed.status_code == 409
    with Session(import_schema.engine) as db:
        jobs = db.scalars(select(OperationJob)).all()
        assert len(jobs) == 1


@pytest.mark.anyio
async def test_job_status_is_redacted_and_foreign_author_gets_not_found(
    import_schema: ImportTestEnv,
) -> None:
    author, org = seed_author(import_schema)
    foreign_author, _foreign_org = seed_author(import_schema)
    edition = seed_book_edition(import_schema, org, hashlib.sha256(b"synthetic-pdf").hexdigest())
    async with new_client(import_schema.app) as owner_client:
        await login_as_author(owner_client, author.login or "")
        uploaded = await upload_asset(
            owner_client,
            name="synthetic-source.txt",
            data=b"Synthetic private text source.",
            media_type="text/plain",
        )
        assert uploaded.status_code == 201
        csrf = await owner_client.get("/api/v1/auth/csrf")
        queued = await owner_client.post(
            "/api/v1/author/imports",
            headers={
                "Origin": ORIGIN,
                "X-CSRF-Token": csrf.json()["token"],
                "Idempotency-Key": str(uuid4()),
            },
            json={
                "asset_id": uploaded.json()["id"],
                "resource_kind": "book",
                "resource_id": str(edition.id),
            },
        )
        assert queued.status_code == 202
        owner_status = await owner_client.get(f"/api/v1/jobs/{queued.json()['id']}")

    async with new_client(import_schema.app) as foreign_client:
        await login_as_author(foreign_client, foreign_author.login or "")
        foreign_status = await foreign_client.get(f"/api/v1/jobs/{queued.json()['id']}")

    assert owner_status.status_code == 200
    assert owner_status.json()["state"] == "queued"
    assert "asset_id" not in owner_status.json()
    assert "request_hash" not in owner_status.json()
    assert foreign_status.status_code == 404


@pytest.mark.anyio
async def test_worker_keeps_fragments_draft_and_separates_pdf_index_from_printed_label(
    import_schema: ImportTestEnv,
) -> None:
    from sokrat.modules.operations.jobs import claim_next_job, retry_or_fail
    from sokrat.worker import run_once

    author, org = seed_author(import_schema)
    pdf = synthetic_pdf()
    edition = seed_book_edition(import_schema, org, hashlib.sha256(pdf).hexdigest())
    async with new_client(import_schema.app) as client:
        await login_as_author(client, author.login or "")
        uploaded = await upload_asset(
            client,
            name="synthetic-book.pdf",
            data=pdf,
            media_type="application/pdf",
        )
        assert uploaded.status_code == 201
        csrf = await client.get("/api/v1/auth/csrf")
        queued = await client.post(
            "/api/v1/author/imports",
            headers={
                "Origin": ORIGIN,
                "X-CSRF-Token": csrf.json()["token"],
                "Idempotency-Key": str(uuid4()),
            },
            json={
                "asset_id": uploaded.json()["id"],
                "resource_kind": "book",
                "resource_id": str(edition.id),
            },
        )
        assert queued.status_code == 202

    with Session(import_schema.engine) as db:
        abandoned_lease = claim_next_job(db, "synthetic-crashed-worker")
        assert abandoned_lease is not None
        abandoned_job = db.get(OperationJob, abandoned_lease.job_id)
        assert abandoned_job is not None
        abandoned_job.lease_expires_at = datetime.now(UTC) - timedelta(seconds=1)
        db.commit()

    assert run_once(import_schema.engine, import_schema.settings, worker_id="synthetic-worker")
    retry_or_fail(import_schema.engine, abandoned_lease, "stale_worker", retryable=True)
    with Session(import_schema.engine) as db:
        job = db.get(OperationJob, queued.json()["id"])
        assert job is not None
        assert job.state == "succeeded", (job.state, job.error_code, job.attempt_count)
        source = db.get(ImportSource, job.result_id)
        assert source is not None
        fragments = db.scalars(
            select(SourceFragment).where(SourceFragment.source_id == source.id)
        ).all()
        publication = db.scalar(
            select(Publication).where(
                Publication.resource_type == "import_source",
                Publication.resource_id == source.id,
            )
        )
        assert job.state == "succeeded"
        assert job.attempt_count == 2
        assert job.fencing_token == 2
        assert source.quality_state == "ready_for_review"
        assert fragments and fragments[0].quality_state == "draft"
        assert fragments[0].is_published is False
        assert fragments[0].locator["pdf_page_index"] == 0
        assert fragments[0].locator["printed_page_label"] == "IV"
        assert publication is not None and publication.state == "draft"
        assert "Synthetic SOKRAT" not in str(source.quality_report)
    assert (import_schema.storage_root / f"{edition.storage_key.hex}.pdf").exists()


def test_text_parser_marks_empty_or_weak_extraction_for_review() -> None:
    weak = parse_text("tiny")
    empty = parse_text(" \n \n")

    assert weak.quality_state == "needs_review"
    assert weak.page_count is None
    assert empty.quality_state == "ocr_required"
    assert "ocr_not_performed" in empty.quality_report["warnings"]


def test_parser_timeout_is_bounded_and_reported_without_retrying_content(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    import subprocess

    from sokrat import worker

    def timeout_run(*args, **kwargs):
        raise subprocess.TimeoutExpired(args[0], kwargs["timeout"])

    monkeypatch.setattr(worker.subprocess, "run", timeout_run)
    with pytest.raises(ImportFileError) as error:
        worker._parse_source_bounded(Path("synthetic-private-source.pdf"), ".pdf")

    assert error.value.code == "import_timeout"
    assert worker.PROCESS_TIMEOUT_SECONDS == 300


def test_parser_child_enforces_a_hard_memory_limit_before_large_allocation() -> None:
    import subprocess
    import sys

    script = "\n".join(
        (
            "from sokrat.worker import _apply_parser_memory_limit",
            "_apply_parser_memory_limit(128 * 1024 * 1024)",
            "try:",
            "    bytearray(256 * 1024 * 1024)",
            "except MemoryError:",
            "    raise SystemExit(0)",
            "raise SystemExit(9)",
        )
    )
    result = subprocess.run(
        [sys.executable, "-c", script],
        cwd=PROJECT_ROOT / "services" / "api",
        capture_output=True,
        check=False,
        timeout=30,
        text=True,
    )

    assert result.returncode == 0, (
        f"parser memory cap was not enforced (exit {result.returncode}): {result.stderr}"
    )


def test_parser_cli_applies_memory_limit_before_reading_the_source(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from types import SimpleNamespace

    from sokrat import worker

    calls: list[str] = []

    def apply_limit() -> None:
        calls.append("limit")

    def parse_source(path: str, extension: str) -> SimpleNamespace:
        assert calls == ["limit"]
        calls.append("parse")
        return SimpleNamespace(
            page_count=1,
            segments=(),
            quality_state="ready_for_review",
            quality_report={},
            text_based=True,
        )

    monkeypatch.setattr(worker, "_apply_parser_memory_limit", apply_limit)
    monkeypatch.setattr(worker, "parse_source", parse_source)

    assert worker._parse_source_cli("synthetic-private-source.pdf", ".pdf") == 0
    assert calls == ["limit", "parse"]


def test_parser_cli_fails_closed_if_memory_limit_cannot_be_applied(
    monkeypatch: pytest.MonkeyPatch, capsysbinary: pytest.CaptureFixture[bytes]
) -> None:
    from sokrat import worker

    def fail_limit() -> None:
        raise ImportFileError(
            "parser_memory_limit_unavailable", "Не удалось установить лимит памяти парсера."
        )

    def parser_must_not_run(_path: str, _extension: str) -> None:
        pytest.fail("The parser must not read a source without a resource limit.")

    monkeypatch.setattr(worker, "_apply_parser_memory_limit", fail_limit)
    monkeypatch.setattr(worker, "parse_source", parser_must_not_run)

    assert worker._parse_source_cli("synthetic-private-source.pdf", ".pdf") == 2
    response = json.loads(capsysbinary.readouterr().out)
    assert response["error_code"] == "parser_memory_limit_unavailable"


def test_docx_parser_rejects_traversal_and_bounded_archive_expansion(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from sokrat.modules.content import importer

    unsafe_path = tmp_path / "unsafe.docx"
    with zipfile.ZipFile(unsafe_path, "w") as archive:
        archive.writestr("[Content_Types].xml", "<Types/>")
        archive.writestr("word/document.xml", "<document/>")
        archive.writestr("../outside.txt", "synthetic")
    with pytest.raises(ImportFileError, match="небезопасный путь"):
        parse_docx(str(unsafe_path))

    bounded_path = tmp_path / "bounded.docx"
    with zipfile.ZipFile(bounded_path, "w") as archive:
        archive.writestr("[Content_Types].xml", "<Types/>")
        archive.writestr(
            "word/document.xml",
            '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
            "<w:body><w:p><w:r><w:t>Synthetic paragraph text.</w:t></w:r></w:p></w:body>"
            "</w:document>",
        )
    parsed = parse_docx(str(bounded_path))
    assert parsed.text_based is True
    assert parsed.segments[0].locator["kind"] == "text"
    assert "Synthetic paragraph text." in parsed.segments[0].text
    monkeypatch.setattr(importer, "MAX_DOCX_UNCOMPRESSED", 32)
    with pytest.raises(ImportFileError, match="лимит распаковки"):
        parse_docx(str(bounded_path))


def test_pdf_parser_rejects_active_actions(tmp_path: Path) -> None:
    active_pdf = tmp_path / "synthetic-active.pdf"
    active_pdf.write_bytes(synthetic_pdf(active_action=True))
    with pytest.raises(ImportFileError, match="активное или внешнее"):
        parse_pdf(str(active_pdf))


def test_pdf_without_page_labels_does_not_invent_printed_page_numbers(tmp_path: Path) -> None:
    unlabelled_pdf = tmp_path / "synthetic-unlabelled.pdf"
    unlabelled_pdf.write_bytes(synthetic_pdf(label=None))

    parsed = parse_pdf(str(unlabelled_pdf))

    assert parsed.segments[0].locator["pdf_page_index"] == 0
    assert parsed.segments[0].locator["printed_page_label"] is None


def test_pdf_text_extraction_stops_before_processing_text_past_page_limit(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from pypdf._page import PageObject

    from sokrat.modules.content import importer

    pdf_path = tmp_path / "synthetic-long-text.pdf"
    pdf_path.write_bytes(synthetic_pdf(text="x" * (importer.MAX_FRAGMENT_CHARS + 1)))
    original_extract_text = PageObject.extract_text
    visitor_installed = False
    oversized_operand_truncated = False

    def observe_extract_text(self: PageObject, *args: object, **kwargs: object) -> str:
        nonlocal visitor_installed, oversized_operand_truncated
        visitor = kwargs.get("visitor_operand_before")
        visitor_installed = callable(visitor)
        if callable(visitor):

            def observe_operand(operator: bytes, operands: object, cm: object, tm: object) -> None:
                nonlocal oversized_operand_truncated
                original_length = (
                    len(operands[0])
                    if operator == b"Tj"
                    and isinstance(operands, list)
                    and isinstance(operands[0], (str, bytes))
                    else None
                )
                visitor(operator, operands, cm, tm)
                if original_length is not None and len(operands[0]) < original_length:
                    oversized_operand_truncated = True

            kwargs["visitor_operand_before"] = observe_operand
        return original_extract_text(self, *args, **kwargs)

    monkeypatch.setattr(PageObject, "extract_text", observe_extract_text)

    parsed = parse_pdf(str(pdf_path))

    assert visitor_installed is True
    assert oversized_operand_truncated is True
    assert parsed.segments[0].text == "x" * importer.MAX_FRAGMENT_CHARS
    assert parsed.quality_state == "needs_review"
    assert "page_text_truncated" in parsed.quality_report["warnings"]
    assert parsed.quality_report["parser_version"] == "sokrat-import-2"


def test_text_upload_rejects_non_utf8_and_html_payload() -> None:
    with pytest.raises(ImportFileError, match="UTF-8"):
        validate_text_bytes(b"\xff\xfe")
    with pytest.raises(ImportFileError, match="HTML"):
        validate_text_bytes(b"<!doctype html><html>synthetic</html>")


@pytest.mark.anyio
async def test_multipart_spool_rollover_uses_private_storage(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from starlette.requests import Request

    from sokrat.modules.content import uploads

    body_request = httpx.Request(
        "POST",
        ORIGIN,
        data={"display_name": "synthetic.txt", "media_type": "text/plain"},
        files={"file": ("synthetic.txt", b"Synthetic private spool fixture.", "text/plain")},
    )
    body = body_request.read()
    headers = [
        (name.lower().encode(), value.encode()) for name, value in body_request.headers.items()
    ]
    scope = {
        "type": "http",
        "asgi": {"version": "3.0"},
        "http_version": "1.1",
        "method": "POST",
        "scheme": "http",
        "path": "/api/v1/author/assets",
        "raw_path": b"/api/v1/author/assets",
        "query_string": b"",
        "root_path": "",
        "headers": headers,
        "client": ("198.51.100.24", 12345),
        "server": ("sokrat.test", 80),
    }
    received = False

    async def receive() -> dict[str, object]:
        nonlocal received
        if received:
            return {"type": "http.disconnect"}
        received = True
        return {"type": "http.request", "body": body, "more_body": False}

    private_roots: list[Path | None] = []
    original_spooled_file = uploads.tempfile.SpooledTemporaryFile

    def capture_spool_directory(*args, **kwargs):
        private_roots.append(Path(kwargs["dir"]) if kwargs.get("dir") else None)
        return original_spooled_file(*args, **kwargs)

    monkeypatch.setattr(PrivateMultiPartParser, "spool_max_size", 1)
    monkeypatch.setattr(uploads.tempfile, "SpooledTemporaryFile", capture_spool_directory)
    form = await parse_private_upload_form(Request(scope, receive), tmp_path)
    try:
        uploaded = form.get("file")
        assert uploaded is not None
        assert uploaded.file._rolled is True
        assert private_roots == [tmp_path.resolve()]
    finally:
        await form.close()


@pytest.mark.anyio
async def test_multipart_parser_rejects_non_multipart_content_type(tmp_path: Path) -> None:
    from starlette.requests import Request

    async def receive() -> dict[str, object]:
        return {"type": "http.request", "body": b"", "more_body": False}

    request = Request(
        {
            "type": "http",
            "asgi": {"version": "3.0"},
            "http_version": "1.1",
            "method": "POST",
            "scheme": "http",
            "path": "/api/v1/author/assets",
            "raw_path": b"/api/v1/author/assets",
            "query_string": b"",
            "root_path": "",
            "headers": [],
            "client": ("198.51.100.24", 12345),
            "server": ("sokrat.test", 80),
        },
        receive,
    )
    with pytest.raises(ImportFileError) as error:
        await parse_private_upload_form(request, tmp_path)

    assert error.value.code == "unsupported_upload_media_type"


@pytest.mark.anyio
async def test_upload_body_limit_rejects_known_and_streamed_oversize() -> None:
    from sokrat.modules.content.upload_limits import UploadBodyLimitMiddleware

    called = False

    async def downstream(scope, receive, send) -> None:
        nonlocal called
        called = True
        await receive()

    async def receive():
        return {
            "type": "http.request",
            "body": b"1" * (256 * 1024 + 1),
            "more_body": False,
        }

    messages = []

    async def send(message) -> None:
        messages.append(message)

    scope = {
        "type": "http",
        "path": "/api/v1/author/assets",
        "method": "POST",
        "headers": [
            (b"content-type", b"multipart/form-data; boundary=test"),
            (b"content-length", b"4"),
        ],
    }
    await UploadBodyLimitMiddleware(downstream, max_bytes=4)(scope, receive, send)
    assert called
    assert messages[0]["status"] == 413

    called = False
    messages.clear()
    scope["headers"] = [
        (b"content-type", b"multipart/form-data; boundary=test"),
        (b"content-length", b"5"),
    ]
    await UploadBodyLimitMiddleware(downstream, max_bytes=4)(scope, receive, send)
    assert not called
    assert messages[0]["status"] == 413


@pytest.mark.anyio
async def test_json_body_limit_rejects_oversize_author_body_before_dispatch() -> None:
    from sokrat.modules.content.upload_limits import UploadBodyLimitMiddleware

    called = False

    async def downstream(scope, receive, send) -> None:
        nonlocal called
        called = True
        await receive()

    async def receive():
        return {
            "type": "http.request",
            "body": b"1" * (256 * 1024 + 1),
            "more_body": False,
        }

    messages = []

    async def send(message) -> None:
        messages.append(message)

    scope = {
        "type": "http",
        "path": "/api/v1/author/courses",
        "method": "POST",
        "headers": [(b"content-type", b"application/json")],
    }
    await UploadBodyLimitMiddleware(downstream)(scope, receive, send)
    assert not called
    assert messages[0]["status"] == 413


@pytest.mark.parametrize("with_content_length", [False, True])
@pytest.mark.anyio
async def test_json_body_limit_covers_vendor_json_media_types_before_dispatch(
    with_content_length: bool,
) -> None:
    from sokrat.modules.content.upload_limits import UploadBodyLimitMiddleware

    called = False

    async def downstream(scope, receive, send) -> None:
        nonlocal called
        called = True
        await receive()

    async def receive():
        return {"type": "http.request", "body": b"12345", "more_body": False}

    messages = []

    async def send(message) -> None:
        messages.append(message)

    headers = [(b"content-type", b"application/vnd.sokrat+json; charset=utf-8")]
    if with_content_length:
        headers.append((b"content-length", b"5"))
    scope = {
        "type": "http",
        "path": "/api/v1/auth/login",
        "method": "POST",
        "headers": headers,
    }
    await UploadBodyLimitMiddleware(downstream, max_api_bytes=4)(scope, receive, send)

    assert messages[0]["status"] == 413
    assert not called


@pytest.mark.parametrize(
    ("path", "content_type"),
    [
        ("/api/v1/auth/login", "text/plain"),
        ("/api/v1/author/assets", "application/json"),
    ],
)
@pytest.mark.anyio
async def test_api_body_limit_rejects_non_upload_or_wrong_media_type(
    path: str,
    content_type: str,
) -> None:
    from sokrat.modules.content.upload_limits import UploadBodyLimitMiddleware

    downstream_called = False

    async def downstream(scope, receive, send) -> None:
        nonlocal downstream_called
        downstream_called = True
        await receive()
        await send({"type": "http.response.start", "status": 204, "headers": []})
        await send({"type": "http.response.body", "body": b""})

    async def receive():
        return {"type": "http.request", "body": b"12345", "more_body": False}

    messages = []

    async def send(message) -> None:
        messages.append(message)

    scope = {
        "type": "http",
        "path": path,
        "method": "POST",
        "headers": [(b"content-type", content_type.encode("ascii"))],
    }
    await UploadBodyLimitMiddleware(
        downstream,
        max_bytes=8,
        max_api_bytes=4,
    )(scope, receive, send)

    assert messages[0]["status"] == 413
    assert not any(message.get("status") == 204 for message in messages)


@pytest.mark.anyio
async def test_api_body_limit_rejects_oversize_before_unreading_downstream_response() -> None:
    from sokrat.modules.content.upload_limits import UploadBodyLimitMiddleware

    downstream_called = False
    chunks = [b"1234", b"5"]
    messages = []

    async def downstream(scope, receive, send) -> None:
        nonlocal downstream_called
        downstream_called = True
        await send({"type": "http.response.start", "status": 204, "headers": []})
        await send({"type": "http.response.body", "body": b""})

    async def receive():
        if chunks:
            return {
                "type": "http.request",
                "body": chunks.pop(0),
                "more_body": bool(chunks),
            }
        return {"type": "http.disconnect"}

    async def send(message) -> None:
        messages.append(message)

    scope = {
        "type": "http",
        "path": "/api/v1/example",
        "method": "POST",
        "headers": [(b"content-type", b"text/plain")],
    }
    await UploadBodyLimitMiddleware(downstream, max_api_bytes=4)(scope, receive, send)

    assert not downstream_called
    assert messages[0]["status"] == 413


@pytest.mark.parametrize(
    ("length_values", "expected_status", "expected_code"),
    [
        ([], 411, "CONTENT_LENGTH_REQUIRED"),
        ([b"not-a-number"], 400, "INVALID_CONTENT_LENGTH"),
        ([b"4", b"5"], 400, "INVALID_CONTENT_LENGTH"),
    ],
)
@pytest.mark.anyio
async def test_multipart_upload_requires_one_valid_length_before_dispatch(
    length_values: list[bytes],
    expected_status: int,
    expected_code: str,
) -> None:
    from sokrat.modules.content.upload_limits import UploadBodyLimitMiddleware

    downstream_called = False
    receive_called = False
    messages = []

    async def downstream(scope, receive, send) -> None:
        nonlocal downstream_called
        downstream_called = True

    async def receive():
        nonlocal receive_called
        receive_called = True
        return {"type": "http.request", "body": b"file", "more_body": False}

    async def send(message) -> None:
        messages.append(message)

    scope = {
        "type": "http",
        "path": "/api/v1/author/assets",
        "method": "POST",
        "headers": [
            (b"content-type", b"multipart/form-data; boundary=test"),
            *((b"content-length", value) for value in length_values),
        ],
    }
    await UploadBodyLimitMiddleware(downstream, max_bytes=8)(scope, receive, send)

    assert messages[0]["status"] == expected_status
    assert json.loads(messages[1]["body"])["error"]["code"] == expected_code
    assert not downstream_called
    assert not receive_called


@pytest.mark.anyio
async def test_api_body_limit_rejects_huge_content_length_without_integer_conversion() -> None:
    from sokrat.modules.content.upload_limits import UploadBodyLimitMiddleware

    downstream_called = False
    messages = []

    async def downstream(scope, receive, send) -> None:
        nonlocal downstream_called
        downstream_called = True

    async def receive():
        pytest.fail("An obviously oversized declared body must be rejected before reading.")

    async def send(message) -> None:
        messages.append(message)

    scope = {
        "type": "http",
        "path": "/api/v1/example",
        "method": "POST",
        "headers": [(b"content-length", b"9" * 5000)],
    }
    await UploadBodyLimitMiddleware(downstream, max_api_bytes=4)(scope, receive, send)

    assert messages[0]["status"] == 413
    assert not downstream_called


@pytest.mark.anyio
async def test_api_body_within_limit_is_replayed_to_downstream() -> None:
    from sokrat.modules.content.upload_limits import UploadBodyLimitMiddleware

    chunks = [b"ab", b"cd"]
    received = bytearray()
    messages = []

    async def downstream(scope, receive, send) -> None:
        while True:
            message = await receive()
            received.extend(message.get("body", b""))
            if message.get("type") != "http.request" or not message.get("more_body"):
                break
        await send({"type": "http.response.start", "status": 204, "headers": []})
        await send({"type": "http.response.body", "body": b""})

    async def receive():
        if chunks:
            return {
                "type": "http.request",
                "body": chunks.pop(0),
                "more_body": bool(chunks),
            }
        return {"type": "http.disconnect"}

    async def send(message) -> None:
        messages.append(message)

    scope = {
        "type": "http",
        "path": "/api/v1/example",
        "method": "POST",
        "headers": [(b"content-type", b"application/json")],
    }
    await UploadBodyLimitMiddleware(downstream, max_api_bytes=4)(scope, receive, send)

    assert bytes(received) == b"abcd"
    assert messages[0]["status"] == 204
