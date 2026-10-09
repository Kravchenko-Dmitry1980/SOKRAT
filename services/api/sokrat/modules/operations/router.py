"""Owner- and organization-scoped job status endpoints."""

from __future__ import annotations

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session as DatabaseSession

from ..content.service import may_read_org_jobs
from ..identity.models import Subject
from ..identity.router import get_db, get_subject
from .models import OperationJob
from .schemas import JobView

router = APIRouter(prefix="/api/v1")


@router.get("/jobs/{id}", response_model=JobView, tags=["jobs"])
def get_job(
    id: UUID,
    subject: Annotated[Subject, Depends(get_subject)],
    db: Annotated[DatabaseSession, Depends(get_db)],
) -> JobView:
    job = db.get(OperationJob, id)
    if job is None or not may_read_org_jobs(db, subject, job.org_id):
        raise HTTPException(status_code=404, detail="Задача не найдена.")
    return JobView(
        id=job.id,
        state=job.state,
        stage=job.stage,
        result_id=job.result_id,
        error_code=job.error_code,
    )
