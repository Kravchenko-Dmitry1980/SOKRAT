"""Owner-scoped, optimistic learning progress writes."""

from __future__ import annotations

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Response
from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.orm import Session

from ..access.service import ResourceNotFound, authorize_course
from ..identity.models import Subject
from ..identity.router import get_db, get_subject
from .models import LearningProgress
from .schemas import ProgressInput, ProgressView
from .state import validate_course_locator

router = APIRouter(prefix="/api/v1")


def _private(response: Response) -> None:
    response.headers["Cache-Control"] = "private, no-store"
    response.headers["Pragma"] = "no-cache"
    response.headers["Vary"] = "Cookie"
    response.headers["X-Content-Type-Options"] = "nosniff"


@router.put("/me/progress/{resource_id}", response_model=ProgressView, tags=["me"])
def put_progress(
    resource_id: UUID,
    dto: ProgressInput,
    response: Response,
    subject: Annotated[Subject, Depends(get_subject)],
    db: Annotated[Session, Depends(get_db)],
) -> ProgressView:
    try:
        course, _ = authorize_course(db, subject, resource_id, "lesson.read")
        validate_course_locator(db, subject, course, dto.locator)
    except ResourceNotFound as error:
        db.rollback()
        raise HTTPException(status_code=404, detail="Учебный материал недоступен.") from error

    row = db.scalar(
        select(LearningProgress)
        .where(
            LearningProgress.owner_id == subject.id,
            LearningProgress.course_id == course.id,
        )
        .with_for_update()
    )
    if row is None:
        if dto.expected_version != 0:
            raise HTTPException(status_code=409, detail="Позиция обучения уже изменилась.")
        inserted = db.execute(
            pg_insert(LearningProgress)
            .values(
                owner_id=subject.id,
                course_id=course.id,
                org_id=course.org_id,
                locator=dto.locator.model_dump(mode="json"),
                version=1,
            )
            .on_conflict_do_nothing(
                index_elements=[LearningProgress.owner_id, LearningProgress.course_id]
            )
            .returning(LearningProgress.owner_id)
        ).scalar_one_or_none()
        if inserted is None:
            db.rollback()
            raise HTTPException(status_code=409, detail="Позиция обучения уже изменилась.")
        db.commit()
        row = db.get(LearningProgress, (subject.id, course.id))
    else:
        if dto.expected_version != row.version:
            raise HTTPException(status_code=409, detail="Позиция обучения уже изменилась.")
        row.locator = dto.locator.model_dump(mode="json")
        row.version += 1
        row.updated_at = func.now()
        db.commit()
        db.refresh(row)

    if row is None:
        raise HTTPException(status_code=503, detail="Не удалось сохранить позицию обучения.")
    _private(response)
    return ProgressView(
        resource_id=course.id,
        locator=dto.locator,
        version=row.version,
        saved_at=row.updated_at,
    )
