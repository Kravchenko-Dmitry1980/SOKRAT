"""Current authorized learning overview and resume locators."""

from __future__ import annotations

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Response
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..access.service import ResourceNotFound, authorize_course
from ..content.models import Course
from ..identity.models import Subject
from ..identity.router import get_db, get_subject
from .models import Attempt, LearningProgress, Lesson, LessonMedia
from .schemas import LearningCourseView, LearningView
from .state import parse_locator, validate_course_locator

router = APIRouter(prefix="/api/v1")


def _private(response: Response) -> None:
    response.headers["Cache-Control"] = "private, no-store"
    response.headers["Pragma"] = "no-cache"
    response.headers["Vary"] = "Cookie"
    response.headers["X-Content-Type-Options"] = "nosniff"


@router.get("/me/learning", response_model=LearningView, tags=["me"])
def get_learning(
    response: Response,
    subject: Annotated[Subject, Depends(get_subject)],
    db: Annotated[Session, Depends(get_db)],
) -> LearningView:
    courses = db.scalars(
        select(Course)
        .where(Course.is_published.is_(True), Course.edition_id.is_not(None))
        .order_by(Course.title, Course.id)
    ).all()
    active: list[Course] = []
    for course in courses:
        try:
            authorize_course(db, subject, course.id, "lesson.read")
        except ResourceNotFound:
            continue
        active.append(course)

    pending_by_course: dict[UUID, int] = {}
    if active:
        pending_by_course = dict(
            db.execute(
                select(Attempt.course_id, func.count(Attempt.id))
                .where(
                    Attempt.owner_id == subject.id,
                    Attempt.course_id.in_([course.id for course in active]),
                    Attempt.status.in_(["submitted", "awaiting_review"]),
                )
                .group_by(Attempt.course_id)
            ).all()
        )

    items: list[LearningCourseView] = []
    for course in active:
        progress = db.get(LearningProgress, (subject.id, course.id))
        locator = parse_locator(progress.locator) if progress is not None else None
        if locator is not None:
            try:
                validate_course_locator(db, subject, course, locator)
            except ResourceNotFound:
                locator = None
        resume_lesson_id = None
        if locator is not None and locator.kind == "media":
            resume_lesson_id = db.scalar(
                select(Lesson.id)
                .join(
                    LessonMedia,
                    (LessonMedia.lesson_id == Lesson.id)
                    & (LessonMedia.org_id == Lesson.org_id)
                    & (LessonMedia.course_id == Lesson.course_id),
                )
                .where(
                    LessonMedia.media_asset_id == locator.media_id,
                    LessonMedia.org_id == course.org_id,
                    LessonMedia.course_id == course.id,
                    Lesson.is_published.is_(True),
                )
                .order_by(Lesson.order_index, Lesson.id)
                .limit(1)
            )
        items.append(
            LearningCourseView(
                course_id=course.id,
                edition_id=course.edition_id,
                resume_lesson_id=resume_lesson_id,
                title=course.title,
                last_locator=locator,
                progress_version=(progress.version if locator is not None and progress else None),
                pending_attempts=pending_by_course.get(course.id, 0),
            )
        )
    _private(response)
    return LearningView(courses=items)
