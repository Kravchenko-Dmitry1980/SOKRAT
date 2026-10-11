"""Run a bounded 30-session synthetic API concurrency smoke against an isolated schema."""

from __future__ import annotations

import asyncio
import json
import statistics
import sys
import time
from datetime import UTC, datetime
from pathlib import Path
from uuid import uuid4

import httpx
from alembic import command
from alembic.config import Config
from argon2 import PasswordHasher, Type
from pydantic import SecretStr
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session
from sqlalchemy.schema import CreateSchema

PROJECT_ROOT = Path(__file__).resolve().parents[1]
API_ROOT = PROJECT_ROOT / "services" / "api"
TEST_ROOT = API_ROOT / "tests"
sys.path.insert(0, str(API_ROOT))
sys.path.insert(0, str(TEST_ROOT))

from private_paths import ensure_private_reports_root
from sokrat.config import PROJECT_ROOT as API_PROJECT_ROOT
from sokrat.config import Settings
from sokrat.db import create_database_engine
from sokrat.main import create_app
from sokrat.modules.access.models import Entitlement
from sokrat.modules.content.models import Book, Course, SourceFragment
from sokrat.modules.identity.models import (
    Membership,
    RoleAssignment,
    Subject,
)
from test_retrieval import ORIGIN, SYNTHETIC_PASSWORD, _seed_corpus

SESSION_COUNT = 30
EXPECTED_PER_SESSION = 6
SYNTHETIC_SESSION_SECRET = "synthetic-only-t14-session-secret-32-bytes"
SYNTHETIC_TOKEN_PEPPER = "synthetic-only-t14-token-pepper-32-bytes"


def _require_loopback(settings: Settings) -> str:
    if settings.database_url is None:
        raise RuntimeError(
            "Project-local PostgreSQL is not configured; load check not run."
        )
    from sqlalchemy.engine.url import make_url

    raw_url = settings.database_url.get_secret_value()
    url = make_url(raw_url)
    if url.host not in {"localhost", "127.0.0.1", "::1"}:
        raise RuntimeError("T14 synthetic load is limited to loopback PostgreSQL.")
    return raw_url


async def _exercise_sessions(
    app,
    readers: list[Subject],
    book_slug: str,
    edition_id: str,
    fragment_id: str,
) -> dict[str, object]:
    clients: list[httpx.AsyncClient] = []
    login_started = time.perf_counter()
    try:
        for index, reader in enumerate(readers):
            client = httpx.AsyncClient(
                transport=httpx.ASGITransport(
                    app=app,
                    client=(f"198.51.100.{index + 1}", 12345),
                ),
                base_url=ORIGIN,
                timeout=10.0,
                trust_env=False,
            )
            csrf_response = await client.get("/api/v1/auth/csrf")
            if csrf_response.status_code != 200:
                raise RuntimeError("Synthetic session CSRF setup failed.")
            login = await client.post(
                "/api/v1/auth/login",
                headers={
                    "Origin": ORIGIN,
                    "X-CSRF-Token": csrf_response.json()["token"],
                },
                json={"login": reader.login, "password": SYNTHETIC_PASSWORD},
            )
            if login.status_code != 200:
                raise RuntimeError("Synthetic session login failed.")
            clients.append(client)
        login_setup_seconds = time.perf_counter() - login_started

        endpoints = [
            ("health", "/api/v1/health"),
            ("book_landing", f"/api/v1/books/{book_slug}"),
            ("edition_manifest", f"/api/v1/editions/{edition_id}/manifest"),
            ("source_fragment", f"/api/v1/fragments/{fragment_id}"),
            ("learning_dashboard", "/api/v1/me/learning"),
            ("conversation_list", "/api/v1/conversations"),
        ]
        samples: list[dict[str, object]] = []
        active = 0
        max_active = 0
        lock = asyncio.Lock()
        run_started = time.perf_counter()

        async def run_session(client: httpx.AsyncClient) -> None:
            nonlocal active, max_active
            for name, path in endpoints:
                async with lock:
                    active += 1
                    max_active = max(max_active, active)
                request_started = time.perf_counter()
                try:
                    response = await client.get(path)
                    samples.append(
                        {
                            "endpoint": name,
                            "status": response.status_code,
                            "latency_ms": (time.perf_counter() - request_started)
                            * 1000,
                        }
                    )
                finally:
                    async with lock:
                        active -= 1

        await asyncio.gather(*(run_session(client) for client in clients))
        request_duration_seconds = time.perf_counter() - run_started
    finally:
        await asyncio.gather(*(client.aclose() for client in clients))

    status_counts: dict[str, int] = {}
    endpoint_counts: dict[str, dict[str, int]] = {}
    for sample in samples:
        status = str(sample["status"])
        status_counts[status] = status_counts.get(status, 0) + 1
        endpoint = str(sample["endpoint"])
        endpoint_counts.setdefault(endpoint, {}).setdefault(status, 0)
        endpoint_counts[endpoint][status] += 1
    latencies = sorted(float(sample["latency_ms"]) for sample in samples)
    request_count = SESSION_COUNT * EXPECTED_PER_SESSION
    passed = len(samples) == request_count and status_counts == {"200": request_count}
    percentile_index = max(0, int(len(latencies) * 0.95) - 1)
    return {
        "status": "PASS" if passed else "FAIL",
        "mode": "synthetic_in_process_asgi_smoke",
        "sessions": SESSION_COUNT,
        "active_session_concurrency": SESSION_COUNT,
        "max_observed_concurrent_requests": max_active,
        "login_setup_seconds_sequential": round(login_setup_seconds, 3),
        "endpoint_mix_per_session": [name for name, _ in endpoints],
        "request_count": len(samples),
        "status_counts": status_counts,
        "endpoint_status_counts": endpoint_counts,
        "request_duration_seconds": round(request_duration_seconds, 3),
        "latency_ms_observed": {
            "min": round(latencies[0], 2),
            "median": round(statistics.median(latencies), 2),
            "p95": round(latencies[percentile_index], 2),
            "max": round(latencies[-1], 2),
        },
        "latency_slo": None,
    }


def main() -> int:
    report_root = ensure_private_reports_root(PROJECT_ROOT)
    settings = Settings()
    database_url = _require_loopback(settings)
    schema = f"sokrat_t14_{uuid4().hex}"
    root_engine = create_database_engine(settings)
    test_engine = None
    schema_created = False
    started_at = datetime.now(UTC)
    report_path = report_root / f"t14-load-{uuid4().hex}.json"

    try:
        with root_engine.begin() as connection:
            connection.execute(CreateSchema(schema))
        schema_created = True
        test_engine = create_engine(
            database_url,
            pool_pre_ping=True,
            connect_args={"connect_timeout": 5, "options": f"-c search_path={schema}"},
        )
        alembic = Config(str(API_PROJECT_ROOT / "services" / "api" / "alembic.ini"))
        alembic.set_main_option(
            "script_location", str(API_PROJECT_ROOT / "services" / "api" / "migrations")
        )
        with test_engine.connect() as migration_connection:
            alembic.attributes["connection"] = migration_connection
            command.upgrade(alembic, "head")

        fixture_path = PROJECT_ROOT / "contracts" / "fixtures" / "synthetic_corpus.json"
        corpus = json.loads(fixture_path.read_text(encoding="utf-8"))
        if (
            corpus.get("synthetic") is not True
            or corpus.get("medical_content") is not False
        ):
            raise RuntimeError(
                "Synthetic load fixture markers are missing; load check stopped."
            )
        course_ids, edition_ids, _fixture_readers = _seed_corpus(test_engine, corpus)
        course_id = course_ids["00000000-0000-4000-8000-000000000101"]
        edition_id = edition_ids[str(course_id)]
        password_hash = PasswordHasher(type=Type.ID).hash(SYNTHETIC_PASSWORD)

        with Session(test_engine, expire_on_commit=False) as db:
            course = db.get(Course, course_id)
            assert course is not None
            book = db.scalar(select(Book).where(Book.org_id == course.org_id))
            fragment = db.scalar(
                select(SourceFragment)
                .where(SourceFragment.course_id == course_id)
                .order_by(SourceFragment.id)
            )
            assert book is not None and fragment is not None
            readers = [
                Subject(
                    login=f"t14-load-{uuid4().hex[:16]}@example.test",
                    display_name=f"Synthetic load session {index + 1}",
                    password_hash=password_hash,
                    is_active=True,
                    assignments=[RoleAssignment(role="reader")],
                )
                for index in range(SESSION_COUNT)
            ]
            db.add_all(readers)
            db.flush()
            for reader in readers:
                db.add(
                    Membership(
                        org_id=course.org_id, subject_id=reader.id, role="reader"
                    )
                )
                db.add(
                    Entitlement(
                        org_id=course.org_id,
                        subject_id=reader.id,
                        resource_type="book",
                        resource_id=book.id,
                        edition_id=edition_id,
                        capabilities=["book.read"],
                        offer_snapshot={"synthetic": True, "fixture_id": "t14-load"},
                        version_policy="exact_edition",
                        version=1,
                    )
                )
                db.add(
                    Entitlement(
                        org_id=course.org_id,
                        subject_id=reader.id,
                        resource_type="course",
                        resource_id=course.id,
                        edition_id=None,
                        capabilities=["corpus.read", "assistant.use"],
                        offer_snapshot={"synthetic": True, "fixture_id": "t14-load"},
                        version_policy="current",
                        version=1,
                    )
                )
            db.commit()
            book_slug = book.slug
            fragment_id = fragment.id

        app_settings = settings.model_copy(
            update={
                "local_origin": ORIGIN,
                "storage_root": PROJECT_ROOT / ".private" / "t14-load-storage",
                "session_secret": SecretStr(SYNTHETIC_SESSION_SECRET),
                "token_pepper": SecretStr(SYNTHETIC_TOKEN_PEPPER),
            }
        )
        app = create_app(settings=app_settings, database_engine=test_engine)
        measured = asyncio.run(
            _exercise_sessions(
                app,
                readers,
                book_slug,
                str(edition_id),
                str(fragment_id),
            )
        )
        report = {
            "schema_version": "1.0",
            "started_at_utc": started_at.isoformat(),
            "finished_at_utc": datetime.now(UTC).isoformat(),
            "environment": "FastAPI ASGITransport + project-local PostgreSQL temporary schema + synthetic fixtures",
            "limitations": [
                "In-process API concurrency smoke only; it does not qualify browser/network ingress, workers, production capacity, or external load.",
                "Only explicitly synthetic data was inserted, and this run's temporary PostgreSQL schema is dropped after completion.",
                "No provider, payment, real content, or external transfer was used.",
            ],
            **measured,
        }
        report_path.write_text(
            json.dumps(report, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )
        print(f"T14_LOAD_REPORT={report_path}")
        print(
            "T14_LOAD_SUMMARY="
            + json.dumps(
                {
                    key: report[key]
                    for key in (
                        "status",
                        "sessions",
                        "request_count",
                        "status_counts",
                        "request_duration_seconds",
                        "latency_ms_observed",
                        "max_observed_concurrent_requests",
                    )
                },
                ensure_ascii=False,
            )
        )
        return 0 if report["status"] == "PASS" else 1
    finally:
        if test_engine is not None:
            test_engine.dispose()
        if schema_created:
            with root_engine.begin() as connection:
                connection.exec_driver_sql(f'DROP SCHEMA IF EXISTS "{schema}" CASCADE')
        root_engine.dispose()


if __name__ == "__main__":
    raise SystemExit(main())
