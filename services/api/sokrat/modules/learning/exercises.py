"""Redacted student exercise reads and author-owned immutable draft revisions."""

from __future__ import annotations

from typing import Annotated
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, HTTPException, Response
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..access.service import ResourceNotFound, authorize_course
from ..content.models import Course
from ..content.publication import register_exercise_draft, require_course_author
from ..identity.models import Membership, Subject
from ..identity.router import get_db, get_subject
from .models import Exercise, ExerciseRevision, Lesson
from .schemas import ExerciseDraftInput, ExerciseDraftView, ExercisePublic

router = APIRouter(prefix="/api/v1")


def _private(response: Response) -> None:
    response.headers["Cache-Control"] = "private, no-store"
    response.headers["Vary"] = "Cookie"
    response.headers["X-Content-Type-Options"] = "nosniff"


def _revision_draft_view(
    exercise: Exercise, revision: ExerciseRevision, publication_id: UUID | None = None
) -> ExerciseDraftView:
    return ExerciseDraftView(
        id=exercise.id,
        publication_id=publication_id,
        lesson_id=exercise.lesson_id,
        revision=revision.revision,
        state=revision.state,
        approved_by=revision.approved_by,
        approval_label=revision.approval_label,
        approved_at=revision.approved_at,
        published_at=revision.published_at,
    )


def _public_exercise(exercise: Exercise, revision: ExerciseRevision) -> ExercisePublic:
    return ExercisePublic(
        id=exercise.id,
        revision=revision.revision,
        kind=revision.kind,
        prompt=revision.prompt,
        options=revision.options,
        sample=revision.sample,
        synthetic=exercise.is_synthetic,
    )


def _answer_key(dto: ExerciseDraftInput) -> dict[str, object]:
    return {
        "expected_option_id": dto.rubric.expected_option_id,
        "acceptable_answer": dto.rubric.acceptable_answer,
    }


def _rubric(dto: ExerciseDraftInput) -> dict[str, object]:
    return {
        "required_concepts": dto.rubric.required_concepts,
        "common_errors": dto.rubric.common_errors,
    }


def _require_author(db: Session, subject: Subject, org_id: UUID) -> None:
    membership = db.scalar(
        select(Membership.subject_id).where(
            Membership.subject_id == subject.id,
            Membership.org_id == org_id,
            Membership.role == "author",
        )
    )
    if membership is None:
        raise HTTPException(status_code=403, detail="Недостаточно прав для работы с заданием.")


def _published_revision(db: Session, exercise: Exercise) -> ExerciseRevision:
    if not exercise.is_published:
        raise HTTPException(status_code=404, detail="Задание не найдено.")
    revision_number = exercise.published_revision or exercise.current_revision
    revision = db.get(ExerciseRevision, (exercise.id, revision_number))
    if (
        revision is None
        or revision.state != "published"
        or revision.approved_by is None
        or revision.approved_at is None
    ):
        raise HTTPException(status_code=404, detail="Задание не найдено.")
    lesson = db.scalar(
        select(Lesson.id).where(
            Lesson.id == exercise.lesson_id,
            Lesson.org_id == exercise.org_id,
            Lesson.course_id == exercise.course_id,
            Lesson.is_published.is_(True),
        )
    )
    if lesson is None:
        raise HTTPException(status_code=404, detail="Задание не найдено.")
    return revision


def _draft_revision(
    db: Session,
    exercise: Exercise,
    dto: ExerciseDraftInput,
    revision_number: int,
    subject: Subject,
) -> ExerciseRevision:
    revision = ExerciseRevision(
        exercise_id=exercise.id,
        revision=revision_number,
        org_id=exercise.org_id,
        course_id=exercise.course_id,
        kind=dto.kind,
        prompt=dto.prompt.strip(),
        options=[option.model_dump(mode="json") for option in dto.options],
        sample=dto.sample.strip() if dto.sample else None,
        rubric=_rubric(dto),
        answer_key=_answer_key(dto),
        state="draft",
        created_by=subject.id,
    )
    db.add(revision)
    return revision


@router.get("/exercises/{id}", response_model=ExercisePublic, tags=["exercises"])
def get_exercise(
    id: UUID,
    response: Response,
    subject: Annotated[Subject, Depends(get_subject)],
    db: Annotated[Session, Depends(get_db)],
) -> ExercisePublic:
    exercise = db.get(Exercise, id)
    if exercise is None:
        raise HTTPException(status_code=404, detail="Задание не найдено.")
    try:
        authorize_course(db, subject, exercise.course_id, "lesson.read")
    except ResourceNotFound as error:
        raise HTTPException(status_code=404, detail="Задание не найдено.") from error
    revision = _published_revision(db, exercise)
    result = _public_exercise(exercise, revision)
    _private(response)
    return result


@router.post(
    "/author/exercises",
    response_model=ExerciseDraftView,
    status_code=201,
    tags=["author"],
)
def create_exercise_draft(
    dto: ExerciseDraftInput,
    response: Response,
    subject: Annotated[Subject, Depends(get_subject)],
    db: Annotated[Session, Depends(get_db)],
) -> ExerciseDraftView:
    lesson = db.get(Lesson, dto.lesson_id)
    if lesson is None:
        raise HTTPException(status_code=404, detail="Урок не найден.")
    _require_author(db, subject, lesson.org_id)
    course = db.get(Course, lesson.course_id)
    if course is None:
        raise HTTPException(status_code=404, detail="Урок не найден.")
    require_course_author(db, subject, course)
    if dto.expected_version != 0:
        raise HTTPException(status_code=409, detail="Версия черновика изменилась.")
    exercise = Exercise(
        id=uuid4(),
        org_id=lesson.org_id,
        course_id=lesson.course_id,
        lesson_id=lesson.id,
        current_revision=1,
        is_published=False,
        is_synthetic=False,
    )
    db.add(exercise)
    db.flush()
    revision = _draft_revision(db, exercise, dto, 1, subject)
    db.flush()
    publication = register_exercise_draft(
        db, exercise=exercise, revision=revision, created_by=subject.id
    )
    db.commit()
    result = _revision_draft_view(exercise, revision, publication.id)
    _private(response)
    return result


@router.patch(
    "/author/exercises/{id}",
    response_model=ExerciseDraftView,
    tags=["author"],
)
def update_exercise_draft(
    id: UUID,
    dto: ExerciseDraftInput,
    response: Response,
    subject: Annotated[Subject, Depends(get_subject)],
    db: Annotated[Session, Depends(get_db)],
) -> ExerciseDraftView:
    exercise = db.scalar(select(Exercise).where(Exercise.id == id).with_for_update())
    if exercise is None or exercise.lesson_id != dto.lesson_id:
        raise HTTPException(status_code=404, detail="Задание не найдено.")
    _require_author(db, subject, exercise.org_id)
    course = db.get(Course, exercise.course_id)
    if course is None:
        raise HTTPException(status_code=404, detail="Задание не найдено.")
    require_course_author(db, subject, course)
    if dto.expected_version != exercise.current_revision:
        raise HTTPException(status_code=409, detail="Версия черновика изменилась.")
    previous = db.get(ExerciseRevision, (exercise.id, exercise.current_revision))
    if previous is None or previous.created_by != subject.id:
        raise HTTPException(status_code=404, detail="Задание не найдено.")
    if exercise.is_published and exercise.published_revision is None:
        exercise.published_revision = exercise.current_revision
    exercise.current_revision += 1
    revision = _draft_revision(db, exercise, dto, exercise.current_revision, subject)
    db.flush()
    publication = register_exercise_draft(
        db, exercise=exercise, revision=revision, created_by=subject.id
    )
    db.commit()
    result = _revision_draft_view(exercise, revision, publication.id)
    _private(response)
    return result


def first_published_exercise(
    db: Session, course_id: UUID
) -> tuple[Exercise, ExerciseRevision] | None:
    rows = db.execute(
        select(Exercise, ExerciseRevision)
        .join(
            ExerciseRevision,
            (ExerciseRevision.exercise_id == Exercise.id)
            & (
                ExerciseRevision.revision
                == func.coalesce(Exercise.published_revision, Exercise.current_revision)
            )
            & (ExerciseRevision.org_id == Exercise.org_id)
            & (ExerciseRevision.course_id == Exercise.course_id),
        )
        .join(
            Lesson,
            (Lesson.id == Exercise.lesson_id)
            & (Lesson.org_id == Exercise.org_id)
            & (Lesson.course_id == Exercise.course_id),
        )
        .join(Course, (Course.id == Exercise.course_id) & (Course.org_id == Exercise.org_id))
        .where(
            Exercise.course_id == course_id,
            Exercise.is_published.is_(True),
            ExerciseRevision.state == "published",
            ExerciseRevision.approved_by.is_not(None),
            ExerciseRevision.approved_at.is_not(None),
            Lesson.is_published.is_(True),
            Course.is_published.is_(True),
        )
        .order_by(Exercise.id)
        .limit(1)
    ).first()
    if rows is None:
        return None
    return rows[0], rows[1]


def published_exercise_by_id(
    db: Session, course_id: UUID, exercise_id: UUID
) -> tuple[Exercise, ExerciseRevision] | None:
    exercise = db.scalar(
        select(Exercise).where(
            Exercise.id == exercise_id,
            Exercise.course_id == course_id,
            Exercise.is_published.is_(True),
        )
    )
    if exercise is None:
        return None
    try:
        revision = _published_revision(db, exercise)
    except HTTPException:
        return None
    return exercise, revision
