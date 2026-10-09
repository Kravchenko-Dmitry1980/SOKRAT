"""Idempotent enqueueing and lease/fencing operations for local workers."""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

from sqlalchemy import Engine, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from .models import OperationJob

JOB_TYPE_IMPORT = "content_import"
LEASE_SECONDS = 60
MAX_ATTEMPTS = 4
RETRY_DELAYS_SECONDS = (5, 20, 60)


class IdempotencyConflict(ValueError):
    """The same idempotency key was presented with a different request."""


@dataclass(frozen=True)
class JobLease:
    job_id: UUID
    worker_id: str
    fencing_token: int
    attempt_count: int


def canonical_request_hash(
    *, asset_id: UUID, asset_hash: str, resource_kind: str, resource_id: UUID, parser_version: str
) -> str:
    encoded = json.dumps(
        {
            "asset_id": str(asset_id),
            "asset_hash": asset_hash,
            "resource_kind": resource_kind,
            "resource_id": str(resource_id),
            "parser_version": parser_version,
        },
        sort_keys=True,
        separators=(",", ":"),
    ).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def enqueue_import(
    db: Session,
    *,
    org_id: UUID,
    owner_id: UUID,
    asset_id: UUID,
    resource_kind: str,
    resource_id: UUID,
    idempotency_key: UUID,
    request_hash: str,
    parser_version: str,
) -> OperationJob:
    existing = db.scalar(
        select(OperationJob).where(
            OperationJob.owner_id == owner_id,
            OperationJob.job_type == JOB_TYPE_IMPORT,
            OperationJob.idempotency_key == idempotency_key,
        )
    )
    if existing is not None:
        if existing.request_hash != request_hash:
            raise IdempotencyConflict
        return existing

    job = OperationJob(
        id=uuid4(),
        org_id=org_id,
        owner_id=owner_id,
        job_type=JOB_TYPE_IMPORT,
        resource_kind=resource_kind,
        resource_id=resource_id,
        asset_id=asset_id,
        idempotency_key=idempotency_key,
        request_hash=request_hash,
        parser_version=parser_version,
        state="queued",
        stage="queued",
        attempt_count=0,
        fencing_token=0,
    )
    db.add(job)
    try:
        db.flush()
    except IntegrityError:
        db.rollback()
        raced = db.scalar(
            select(OperationJob).where(
                OperationJob.owner_id == owner_id,
                OperationJob.job_type == JOB_TYPE_IMPORT,
                OperationJob.idempotency_key == idempotency_key,
            )
        )
        if raced is None or raced.request_hash != request_hash:
            raise IdempotencyConflict from None
        return raced
    return job


def claim_next_job(db: Session, worker_id: str) -> JobLease | None:
    if not worker_id or len(worker_id) > 120:
        raise ValueError("worker_id must contain 1 to 120 characters")
    now = datetime.now(UTC)
    while True:
        job = db.scalar(
            select(OperationJob)
            .where(
                or_(
                    (OperationJob.state == "queued") & (OperationJob.available_at <= now),
                    (OperationJob.state == "running") & (OperationJob.lease_expires_at <= now),
                )
            )
            .order_by(OperationJob.available_at, OperationJob.created_at, OperationJob.id)
            .with_for_update(skip_locked=True)
            .limit(1)
        )
        if job is None:
            db.commit()
            return None
        if job.attempt_count >= MAX_ATTEMPTS:
            job.state = "failed"
            job.stage = "failed"
            job.error_code = "retry_limit_exceeded"
            job.lease_owner = None
            job.lease_expires_at = None
            db.commit()
            continue
        job.state = "running"
        job.stage = "processing"
        job.attempt_count += 1
        job.lease_owner = worker_id
        job.lease_expires_at = now + timedelta(seconds=LEASE_SECONDS)
        job.fencing_token += 1
        job.updated_at = now
        lease = JobLease(job.id, worker_id, job.fencing_token, job.attempt_count)
        db.commit()
        return lease


def heartbeat_job(engine: Engine, lease: JobLease) -> bool:
    now = datetime.now(UTC)
    with Session(engine) as db:
        job = db.scalar(
            select(OperationJob).where(OperationJob.id == lease.job_id).with_for_update()
        )
        if (
            job is None
            or job.state != "running"
            or job.lease_owner != lease.worker_id
            or job.fencing_token != lease.fencing_token
            or job.lease_expires_at is None
            or job.lease_expires_at <= now
        ):
            db.rollback()
            return False
        job.lease_expires_at = now + timedelta(seconds=LEASE_SECONDS)
        job.updated_at = now
        db.commit()
        return True


def retry_or_fail(engine: Engine, lease: JobLease, error_code: str, *, retryable: bool) -> None:
    now = datetime.now(UTC)
    with Session(engine) as db:
        job = db.scalar(
            select(OperationJob).where(OperationJob.id == lease.job_id).with_for_update()
        )
        if (
            job is None
            or job.state != "running"
            or job.lease_owner != lease.worker_id
            or job.fencing_token != lease.fencing_token
            or job.lease_expires_at is None
            or job.lease_expires_at <= now
        ):
            db.rollback()
            return
        job.error_code = error_code[:80]
        job.lease_owner = None
        job.lease_expires_at = None
        job.updated_at = now
        if retryable and job.attempt_count < MAX_ATTEMPTS:
            delay = RETRY_DELAYS_SECONDS[job.attempt_count - 1]
            job.state = "queued"
            job.stage = "retry_wait"
            job.available_at = now + timedelta(seconds=delay)
        else:
            job.state = "failed"
            job.stage = "failed"
        db.commit()


def current_job_for_lease(db: Session, lease: JobLease) -> OperationJob | None:
    now = datetime.now(UTC)
    job = db.scalar(select(OperationJob).where(OperationJob.id == lease.job_id).with_for_update())
    if (
        job is None
        or job.state != "running"
        or job.lease_owner != lease.worker_id
        or job.fencing_token != lease.fencing_token
        or job.lease_expires_at is None
        or job.lease_expires_at <= now
    ):
        return None
    return job
