"""Append-only human review of attempts explicitly shared with their author."""

from __future__ import annotations

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Response
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..identity.models import Membership, Subject
from ..identity.router import get_db, get_subject
from .attempts import attempt_view
from .models import Attempt, AttemptFeedback, ExerciseRevision
from .schemas import AttemptList, FeedbackView, ReviewInput

router = APIRouter(prefix="/api/v1")


def _private(response: Response) -> None:
    response.headers["Cache-Control"] = "private, no-store"
    response.headers["Vary"] = "Cookie"
    response.headers["X-Content-Type-Options"] = "nosniff"


def _author_membership(db: Session, subject: Subject, org_id: UUID) -> bool:
    return (
        db.scalar(
            select(Membership.subject_id).where(
                Membership.subject_id == subject.id,
                Membership.org_id == org_id,
                Membership.role == "author",
            )
        )
        is not None
    )


def _reviewable_revision(
    db: Session, attempt: Attempt, subject: Subject
) -> ExerciseRevision | None:
    revision = db.get(ExerciseRevision, (attempt.exercise_id, attempt.exercise_revision))
    if (
        not attempt.shared_with_author
        or revision is None
        or revision.created_by != subject.id
        or not _author_membership(db, subject, attempt.org_id)
    ):
        return None
    return revision


@router.get("/author/attempts", response_model=AttemptList, tags=["author"])
def list_author_attempts(
    response: Response,
    subject: Annotated[Subject, Depends(get_subject)],
    db: Annotated[Session, Depends(get_db)],
) -> AttemptList:
    rows = (
        db.execute(
            select(Attempt)
            .join(
                ExerciseRevision,
                (ExerciseRevision.exercise_id == Attempt.exercise_id)
                & (ExerciseRevision.revision == Attempt.exercise_revision)
                & (ExerciseRevision.org_id == Attempt.org_id)
                & (ExerciseRevision.course_id == Attempt.course_id),
            )
            .join(
                Membership,
                (Membership.org_id == Attempt.org_id)
                & (Membership.subject_id == subject.id)
                & (Membership.role == "author"),
            )
            .where(Attempt.shared_with_author.is_(True), ExerciseRevision.created_by == subject.id)
            .order_by(Attempt.created_at.desc(), Attempt.id)
            .limit(100)
        )
        .scalars()
        .all()
    )
    _private(response)
    return AttemptList(items=[attempt_view(db, row) for row in rows])


@router.post(
    "/author/attempts/{id}/reviews",
    response_model=FeedbackView,
    status_code=201,
    tags=["author"],
)
def review_attempt(
    id: UUID,
    dto: ReviewInput,
    response: Response,
    subject: Annotated[Subject, Depends(get_subject)],
    db: Annotated[Session, Depends(get_db)],
) -> FeedbackView:
    attempt = db.scalar(select(Attempt).where(Attempt.id == id).with_for_update())
    if attempt is None or _reviewable_revision(db, attempt, subject) is None:
        raise HTTPException(status_code=404, detail="Попытка не найдена.")
    if dto.expected_version != attempt.review_version:
        raise HTTPException(status_code=409, detail="История проверки уже изменилась.")
    feedback = AttemptFeedback(
        org_id=attempt.org_id,
        course_id=attempt.course_id,
        attempt_id=attempt.id,
        reviewer_id=subject.id,
        reviewer_type="human",
        text=dto.assessment.strip(),
        preliminary=False,
    )
    db.add(feedback)
    attempt.review_version += 1
    attempt.status = "reviewed"
    db.flush()
    result = FeedbackView(text=feedback.text, preliminary=False, reviewer_type="human")
    db.commit()
    _private(response)
    return result
