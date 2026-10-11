"""Durable student submissions, private attempt reads, and deterministic checks."""

from __future__ import annotations

import hashlib
import json
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Header, HTTPException, Response
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from ..access.service import ResourceNotFound, authorize_course
from ..identity.models import Subject
from ..identity.router import get_db, get_subject
from .exercises import _published_revision
from .models import Attempt, AttemptFeedback, Exercise, ExerciseRevision
from .schemas import AttemptInput, AttemptView, FeedbackView

router = APIRouter(prefix="/api/v1")


def _private(response: Response) -> None:
    response.headers["Cache-Control"] = "private, no-store"
    response.headers["Vary"] = "Cookie"
    response.headers["X-Content-Type-Options"] = "nosniff"


def _latest_feedback(db: Session, attempt_id: UUID) -> AttemptFeedback | None:
    return db.scalar(
        select(AttemptFeedback)
        .where(AttemptFeedback.attempt_id == attempt_id)
        .order_by(AttemptFeedback.created_at.desc(), AttemptFeedback.id.desc())
        .limit(1)
    )


def attempt_view(db: Session, attempt: Attempt) -> AttemptView:
    feedback = _latest_feedback(db, attempt.id)
    feedback_view = (
        FeedbackView(
            text=feedback.text,
            preliminary=feedback.preliminary,
            reviewer_type=feedback.reviewer_type,
        )
        if feedback is not None
        else None
    )
    return AttemptView(
        id=attempt.id,
        exercise_id=attempt.exercise_id,
        exercise_revision=attempt.exercise_revision,
        review_version=attempt.review_version,
        status=attempt.status,
        submitted_answer=attempt.answer,
        shared_with_author=attempt.shared_with_author,
        feedback=feedback_view,
    )


def _request_hash(dto: AttemptInput) -> str:
    payload = dto.model_dump(mode="json")
    canonical = json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def _existing_attempt(
    db: Session, owner_id: UUID, exercise_id: UUID, revision: int, key: UUID
) -> Attempt | None:
    return db.scalar(
        select(Attempt).where(
            Attempt.owner_id == owner_id,
            Attempt.exercise_id == exercise_id,
            Attempt.exercise_revision == revision,
            Attempt.idempotency_key == key,
        )
    )


def _evaluate_self_check(db: Session, attempt: Attempt, revision: ExerciseRevision) -> None:
    expected = revision.answer_key.get("expected_option_id")
    if not isinstance(expected, str):
        attempt.status = "awaiting_review"
        return
    is_match = attempt.answer.strip() == expected
    db.add(
        AttemptFeedback(
            org_id=attempt.org_id,
            course_id=attempt.course_id,
            attempt_id=attempt.id,
            reviewer_id=attempt.owner_id,
            reviewer_type="deterministic",
            text=(
                "Ответ принят и совпал с целевым вариантом."
                if is_match
                else "Ответ сохранён; вернитесь к условию и объясните свой выбор."
            ),
            preliminary=False,
        )
    )
    attempt.status = "evaluated"


def _complete_durable_attempt(db: Session, attempt: Attempt, revision: ExerciseRevision) -> Attempt:
    """Resume evaluation after a crash without duplicating feedback under concurrent retries."""
    locked = db.scalar(
        select(Attempt)
        .where(Attempt.id == attempt.id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    if locked is None:
        raise RuntimeError("Durable attempt disappeared during evaluation.")
    if locked.status == "submitted":
        if revision.kind == "self_check":
            _evaluate_self_check(db, locked, revision)
        else:
            locked.status = "awaiting_review"
        db.commit()
    db.refresh(locked)
    return locked


def submit_attempt(
    db: Session,
    subject: Subject,
    exercise_id: UUID,
    dto: AttemptInput,
    idempotency_key: UUID,
) -> AttemptView:
    exercise = db.get(Exercise, exercise_id)
    if exercise is None:
        raise ResourceNotFound("Exercise not found.")
    try:
        authorize_course(db, subject, exercise.course_id, "lesson.read")
    except ResourceNotFound:
        raise
    revision = _published_revision(db, exercise)
    if dto.exercise_revision != revision.revision:
        raise ValueError("Exercise revision is stale.")
    digest = _request_hash(dto)
    existing = _existing_attempt(db, subject.id, exercise.id, revision.revision, idempotency_key)
    if existing is not None:
        if existing.request_hash != digest:
            raise ValueError("Idempotency key was used with different submission data.")
        if existing.status == "submitted":
            existing = _complete_durable_attempt(db, existing, revision)
        return attempt_view(db, existing)

    attempt = Attempt(
        org_id=exercise.org_id,
        course_id=exercise.course_id,
        owner_id=subject.id,
        exercise_id=exercise.id,
        exercise_revision=revision.revision,
        idempotency_key=idempotency_key,
        request_hash=digest,
        answer=dto.answer,
        shared_with_author=dto.share_with_author,
        status="submitted",
    )
    db.add(attempt)
    try:
        db.flush()
        db.commit()  # Submission is durable before evaluation starts.
    except IntegrityError as error:
        db.rollback()
        existing = _existing_attempt(
            db, subject.id, exercise.id, revision.revision, idempotency_key
        )
        if existing is None:
            raise
        if existing.request_hash != digest:
            raise ValueError("Idempotency key was used with different submission data.") from error
        if existing.status == "submitted":
            existing = _complete_durable_attempt(db, existing, revision)
        return attempt_view(db, existing)

    attempt = _complete_durable_attempt(db, attempt, revision)
    return attempt_view(db, attempt)


@router.post(
    "/exercises/{id}/attempts",
    response_model=AttemptView,
    status_code=201,
    tags=["exercises"],
)
def post_attempt(
    id: UUID,
    dto: AttemptInput,
    response: Response,
    subject: Annotated[Subject, Depends(get_subject)],
    db: Annotated[Session, Depends(get_db)],
    idempotency_key: Annotated[UUID, Header(alias="Idempotency-Key")],
) -> AttemptView:
    try:
        result = submit_attempt(db, subject, id, dto, idempotency_key)
    except ResourceNotFound as error:
        db.rollback()
        raise HTTPException(status_code=404, detail="Задание не найдено.") from error
    except ValueError as error:
        db.rollback()
        raise HTTPException(
            status_code=409, detail="Версия или ключ запроса уже изменились."
        ) from error
    _private(response)
    return result


@router.get(
    "/exercises/{id}/attempts/latest",
    response_model=AttemptView | None,
    tags=["attempts"],
)
def get_latest_attempt(
    id: UUID,
    response: Response,
    subject: Annotated[Subject, Depends(get_subject)],
    db: Annotated[Session, Depends(get_db)],
) -> AttemptView | None:
    exercise = db.get(Exercise, id)
    if exercise is None:
        raise HTTPException(status_code=404, detail="Задание не найдено.")
    try:
        authorize_course(db, subject, exercise.course_id, "lesson.read")
    except ResourceNotFound as error:
        raise HTTPException(status_code=404, detail="Задание не найдено.") from error
    revision = _published_revision(db, exercise)
    attempt = db.scalar(
        select(Attempt)
        .where(
            Attempt.owner_id == subject.id,
            Attempt.exercise_id == exercise.id,
            Attempt.exercise_revision == revision.revision,
        )
        .order_by(Attempt.created_at.desc(), Attempt.id.desc())
        .limit(1)
    )
    if attempt is not None and attempt.status == "submitted":
        attempt = _complete_durable_attempt(db, attempt, revision)
    _private(response)
    return attempt_view(db, attempt) if attempt is not None else None


@router.get("/attempts/{id}", response_model=AttemptView, tags=["attempts"])
def get_attempt(
    id: UUID,
    response: Response,
    subject: Annotated[Subject, Depends(get_subject)],
    db: Annotated[Session, Depends(get_db)],
) -> AttemptView:
    attempt = db.get(Attempt, id)
    if attempt is None or attempt.owner_id != subject.id:
        raise HTTPException(status_code=404, detail="Попытка не найдена.")
    _private(response)
    return attempt_view(db, attempt)
