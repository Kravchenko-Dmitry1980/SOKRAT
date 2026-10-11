"""Authorization and locator checks shared by learning state endpoints."""

from __future__ import annotations

from pydantic import TypeAdapter, ValidationError
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..access.service import ResourceNotFound, authorize_course, authorize_edition
from ..content.models import BookEdition, Chapter, Course, SourceFragment
from ..content.schemas import Locator, MediaLocator, PdfLocator, TextLocator
from ..identity.models import Subject
from .models import Lesson, LessonMedia, MediaAsset

_locator_adapter = TypeAdapter(Locator)


def parse_locator(value: dict[str, object]) -> Locator | None:
    try:
        return _locator_adapter.validate_python(value)
    except ValidationError:
        return None


def validate_edition_locator(
    db: Session,
    subject: Subject,
    edition_id,
    locator: Locator,
) -> BookEdition:
    _, edition, _ = authorize_edition(db, subject, edition_id, "book.read")
    if isinstance(locator, (PdfLocator, TextLocator)):
        if isinstance(locator, PdfLocator):
            if locator.pdf_page_index >= edition.page_count:
                raise ResourceNotFound("Resource not found.")
            if locator.fragment_id is not None:
                fragment = db.scalar(
                    select(SourceFragment.id).where(
                        SourceFragment.id == locator.fragment_id,
                        SourceFragment.edition_id == edition.id,
                        SourceFragment.is_published.is_(True),
                    )
                )
                if fragment is None:
                    raise ResourceNotFound("Resource not found.")
        elif (
            locator.chapter_id is None
            or db.scalar(
                select(Chapter.id).where(
                    Chapter.id == locator.chapter_id,
                    Chapter.edition_id == edition.id,
                )
            )
            is None
        ):
            raise ResourceNotFound("Resource not found.")
        return edition

    courses = db.scalars(
        select(Course)
        .where(
            Course.edition_id == edition_id,
            Course.is_published.is_(True),
        )
        .order_by(Course.id)
    ).all()
    for course in courses:
        try:
            located_edition = validate_course_locator(db, subject, course, locator)
            if located_edition.id == edition.id:
                return edition
        except ResourceNotFound:
            continue
    raise ResourceNotFound("Resource not found.")


def validate_course_locator(
    db: Session,
    subject: Subject,
    course: Course,
    locator: Locator,
) -> BookEdition:
    if course.edition_id is None:
        raise ResourceNotFound("Resource not found.")
    if isinstance(locator, MediaLocator):
        authorize_course(db, subject, course.id, "media.read")
        media = db.scalar(
            select(MediaAsset).where(
                MediaAsset.id == locator.media_id,
                MediaAsset.org_id == course.org_id,
                MediaAsset.course_id == course.id,
                MediaAsset.is_published.is_(True),
            )
        )
        if media is None or locator.end_ms > media.duration_ms:
            raise ResourceNotFound("Resource not found.")
        lesson = db.scalar(
            select(Lesson.id)
            .join(
                LessonMedia,
                (LessonMedia.lesson_id == Lesson.id)
                & (LessonMedia.org_id == Lesson.org_id)
                & (LessonMedia.course_id == Lesson.course_id),
            )
            .where(
                LessonMedia.media_asset_id == media.id,
                LessonMedia.org_id == course.org_id,
                LessonMedia.course_id == course.id,
                Lesson.is_published.is_(True),
            )
            .order_by(Lesson.order_index, Lesson.id)
            .limit(1)
        )
        if lesson is None:
            raise ResourceNotFound("Resource not found.")
        edition = db.get(BookEdition, course.edition_id)
        if edition is None or not edition.is_published:
            raise ResourceNotFound("Resource not found.")
        return edition

    edition = validate_edition_locator(db, subject, course.edition_id, locator)
    return edition
