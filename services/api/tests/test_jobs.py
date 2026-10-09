"""PostgreSQL tests for job leases, fencing, idempotency, and bounded retries."""

from __future__ import annotations

from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from typing import NamedTuple
from uuid import uuid4

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import Engine, create_engine
from sqlalchemy.orm import Session
from sqlalchemy.schema import CreateSchema

from sokrat.config import PROJECT_ROOT, Settings
from sokrat.db import create_database_engine
from sokrat.modules.content.models import ContentAsset
from sokrat.modules.identity.models import Organization, Subject
from sokrat.modules.operations.jobs import (
    MAX_ATTEMPTS,
    RETRY_DELAYS_SECONDS,
    claim_next_job,
    current_job_for_lease,
    retry_or_fail,
)
from sokrat.modules.operations.models import OperationJob


class JobTestEnv(NamedTuple):
    schema: str
    engine: Engine


@pytest.fixture(scope="module")
def job_schema() -> Iterator[JobTestEnv]:
    settings = Settings()
    if settings.database_url is None:
        pytest.skip("Project-local PostgreSQL is not configured")

    schema = f"test_jobs_{uuid4().hex}"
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
        with test_engine.connect() as connection:
            alembic.attributes["connection"] = connection
            command.upgrade(alembic, "head")
        yield JobTestEnv(schema, test_engine)
    finally:
        if test_engine is not None:
            test_engine.dispose()
        with root_engine.begin() as connection:
            connection.exec_driver_sql(f'DROP SCHEMA IF EXISTS "{schema}" CASCADE')
        root_engine.dispose()


def seed_job(env: JobTestEnv) -> OperationJob:
    org = Organization(slug=f"synthetic-{uuid4().hex[:12]}", name="Synthetic job org")
    owner = Subject(
        login=f"job-{uuid4().hex[:12]}@example.test", display_name="Synthetic job owner"
    )
    with Session(env.engine) as db:
        db.add_all([org, owner])
        db.flush()
        asset = ContentAsset(
            org_id=org.id,
            uploaded_by=owner.id,
            display_name="synthetic-job.txt",
            media_type="text/plain",
            size_bytes=1,
            sha256="a" * 64,
            storage_key=uuid4(),
            state="ready",
        )
        db.add(asset)
        db.flush()
        job = OperationJob(
            org_id=org.id,
            owner_id=owner.id,
            job_type="content_import",
            resource_kind="book",
            resource_id=uuid4(),
            asset_id=asset.id,
            idempotency_key=uuid4(),
            request_hash="b" * 64,
            parser_version="sokrat-import-1",
            state="queued",
            stage="queued",
            attempt_count=0,
            fencing_token=0,
            available_at=datetime.now(UTC) - timedelta(seconds=1),
        )
        db.add(job)
        db.commit()
        db.refresh(job)
        return job


def test_expired_lease_is_reclaimed_and_stale_fence_cannot_mutate_job(
    job_schema: JobTestEnv,
) -> None:
    original = seed_job(job_schema)
    with Session(job_schema.engine) as db:
        old_lease = claim_next_job(db, "synthetic-worker-old")
        assert old_lease is not None
        assert old_lease.attempt_count == 1
        job = db.get(OperationJob, original.id)
        assert job is not None
        job.lease_expires_at = datetime.now(UTC) - timedelta(seconds=1)
        db.commit()

    with Session(job_schema.engine) as db:
        new_lease = claim_next_job(db, "synthetic-worker-new")
        assert new_lease is not None
        assert new_lease.attempt_count == 2
        assert new_lease.fencing_token > old_lease.fencing_token
        assert current_job_for_lease(db, old_lease) is None
        assert current_job_for_lease(db, new_lease) is not None

    retry_or_fail(job_schema.engine, old_lease, "stale_worker", retryable=True)
    with Session(job_schema.engine) as db:
        job = db.get(OperationJob, original.id)
        assert job is not None
        assert job.state == "running"
        assert job.lease_owner == "synthetic-worker-new"
        assert job.fencing_token == new_lease.fencing_token


def test_retry_schedule_has_three_delays_and_stops_after_four_attempts(
    job_schema: JobTestEnv,
) -> None:
    job = seed_job(job_schema)
    observed_attempts: list[int] = []
    observed_delays: list[float] = []
    for expected_attempt in range(1, MAX_ATTEMPTS + 1):
        with Session(job_schema.engine) as db:
            lease = claim_next_job(db, f"synthetic-worker-{expected_attempt}")
            assert lease is not None
            observed_attempts.append(lease.attempt_count)
        before = datetime.now(UTC)
        retry_or_fail(job_schema.engine, lease, "synthetic_transient_error", retryable=True)
        with Session(job_schema.engine) as db:
            current = db.get(OperationJob, job.id)
            assert current is not None
            assert current.attempt_count == expected_attempt
            if expected_attempt < MAX_ATTEMPTS:
                assert current.state == "queued"
                observed_delays.append((current.available_at - before).total_seconds())
                current.available_at = datetime.now(UTC) - timedelta(seconds=1)
                db.commit()
            else:
                assert current.state == "failed"
                assert current.error_code == "synthetic_transient_error"
                db.commit()

    assert observed_attempts == [1, 2, 3, 4]
    assert len(observed_delays) == len(RETRY_DELAYS_SECONDS)
    for actual, expected in zip(observed_delays, RETRY_DELAYS_SECONDS, strict=True):
        assert expected - 0.5 <= actual <= expected + 0.5


def test_fourth_crashed_attempt_is_closed_without_a_fifth_claim(job_schema: JobTestEnv) -> None:
    job = seed_job(job_schema)
    for attempt in range(MAX_ATTEMPTS):
        with Session(job_schema.engine) as db:
            lease = claim_next_job(db, f"synthetic-crashed-{attempt}")
            assert lease is not None
            current = db.get(OperationJob, job.id)
            assert current is not None
            current.lease_expires_at = datetime.now(UTC) - timedelta(seconds=1)
            db.commit()
    with Session(job_schema.engine) as db:
        assert claim_next_job(db, "synthetic-fifth-worker") is None
        current = db.get(OperationJob, job.id)
        assert current is not None
        assert current.state == "failed"
        assert current.error_code == "retry_limit_exceeded"
