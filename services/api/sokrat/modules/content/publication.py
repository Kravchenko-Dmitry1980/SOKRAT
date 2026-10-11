"""Versioned author drafts and human-attested publication transitions."""

from __future__ import annotations

import hashlib
from datetime import UTC, datetime
from typing import Annotated, Literal
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import BaseModel, ConfigDict, Field, field_validator
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..access.models import AuditEvent
from ..identity.models import Membership, Subject
from ..identity.router import get_db, get_subject
from ..identity.service import user_roles
from ..learning.models import Exercise, ExerciseRevision, Lesson
from .models import BookEdition, Course, Publication
from .service import (
    AuthorAccessDenied,
    AuthorOrganizationAmbiguous,
    author_organization,
)

router = APIRouter(prefix="/api/v1")

ResourceType = Literal["course", "lesson", "exercise"]


class CourseDraftInput(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    title: str = Field(min_length=1, max_length=300)
    edition_id: UUID
    expected_version: int = Field(ge=0)

    @field_validator("title")
    @classmethod
    def trim_title(cls, value: str) -> str:
        return value.strip()


class LessonDraftInput(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    course_id: UUID
    title: str = Field(min_length=1, max_length=300)
    body_markdown: str = Field(max_length=50_000)
    order_index: int = Field(ge=0, le=1000)
    expected_version: int = Field(ge=0)

    @field_validator("title")
    @classmethod
    def trim_title(cls, value: str) -> str:
        return value.strip()


class PublicationApprovalInput(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    reviewer_attestation: str = Field(min_length=12, max_length=2000)
    expected_version: int = Field(ge=1)

    @field_validator("reviewer_attestation")
    @classmethod
    def trim_attestation(cls, value: str) -> str:
        return value.strip()


class PublicationVersionInput(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    expected_version: int = Field(ge=1)


class AuthorDraftView(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    id: UUID
    publication_id: UUID
    resource_type: ResourceType
    revision: int = Field(ge=1)
    title: str = Field(min_length=1, max_length=300)
    created_by: UUID
    state: Literal["draft", "approved", "published", "archived"]
    approved_by: UUID | None
    published_at: datetime | None


class AuthorPublicationList(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    items: list[AuthorDraftView]


class AuthorEditionView(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    id: UUID
    title: str = Field(min_length=1, max_length=300)
    is_published: bool


class AuthorEditionList(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    items: list[AuthorEditionView]


class AuthorPublicationDetail(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    item: AuthorDraftView
    content_snapshot: dict[str, object] | None


def _private(response: Response) -> None:
    response.headers["Cache-Control"] = "private, no-store"
    response.headers["Vary"] = "Cookie"
    response.headers["X-Content-Type-Options"] = "nosniff"


def _now() -> datetime:
    return datetime.now(UTC)


def _author_org(db: Session, subject: Subject) -> UUID:
    try:
        return author_organization(db, subject)
    except AuthorOrganizationAmbiguous as error:
        raise HTTPException(
            status_code=409, detail="Выберите единственную рабочую организацию."
        ) from error
    except AuthorAccessDenied as error:
        raise HTTPException(status_code=403, detail="Нет авторских прав.") from error


def _has_org_role(db: Session, subject: Subject, org_id: UUID, allowed: set[str]) -> bool:
    roles = set(user_roles(subject)) & allowed
    if not roles:
        return False
    return (
        db.scalar(
            select(Membership.subject_id).where(
                Membership.subject_id == subject.id,
                Membership.org_id == org_id,
                Membership.role.in_(roles),
            )
        )
        is not None
    )


def _course_owner(db: Session, course: Course) -> UUID | None:
    return db.scalar(
        select(Publication.created_by)
        .where(
            Publication.org_id == course.org_id,
            Publication.resource_type == "course",
            Publication.resource_id == course.id,
        )
        .order_by(Publication.revision)
        .limit(1)
    )


def require_course_author(db: Session, subject: Subject, course: Course) -> None:
    if not _has_org_role(db, subject, course.org_id, {"author", "admin"}):
        raise HTTPException(status_code=404, detail="Курс не найден.")
    is_admin = _has_org_role(db, subject, course.org_id, {"admin"})
    owner_id = _course_owner(db, course)
    if not is_admin and (owner_id is None or owner_id != subject.id):
        raise HTTPException(status_code=404, detail="Курс не найден.")


def _latest_publication(
    db: Session, org_id: UUID, resource_type: str, resource_id: UUID, *, lock: bool = False
) -> Publication | None:
    query = (
        select(Publication)
        .where(
            Publication.org_id == org_id,
            Publication.resource_type == resource_type,
            Publication.resource_id == resource_id,
        )
        .order_by(Publication.revision.desc())
        .limit(1)
    )
    if lock:
        query = query.with_for_update()
    return db.scalar(query)


def _publication(
    *,
    org_id: UUID,
    resource_type: str,
    resource_id: UUID,
    revision: int,
    created_by: UUID,
    snapshot: dict[str, object],
) -> Publication:
    return Publication(
        org_id=org_id,
        resource_type=resource_type,
        resource_id=resource_id,
        revision=revision,
        state="draft",
        created_by=created_by,
        content_snapshot=snapshot,
    )


def _audit(
    db: Session,
    *,
    subject: Subject,
    publication: Publication,
    event_type: str,
    metadata: dict[str, object],
) -> None:
    db.add(
        AuditEvent(
            id=uuid4(),
            org_id=publication.org_id,
            actor_id=subject.id,
            event_type=event_type,
            resource_type=publication.resource_type,
            resource_id=publication.resource_id,
            aggregate_version=publication.revision,
            result="success",
            metadata_json={"publication_id": str(publication.id), **metadata},
        )
    )


def _view(publication: Publication) -> AuthorDraftView:
    snapshot = publication.content_snapshot or {}
    title = snapshot.get("title") or snapshot.get("prompt")
    if not isinstance(title, str) or not title.strip():
        title = f"Материал: {publication.resource_type}"
    return AuthorDraftView(
        id=publication.resource_id,
        publication_id=publication.id,
        resource_type=publication.resource_type,
        revision=publication.revision,
        title=title[:300],
        created_by=publication.created_by,
        state=publication.state,
        approved_by=publication.approved_by,
        published_at=publication.published_at,
    )


@router.get("/author/editions", response_model=AuthorEditionList, tags=["author"])
def list_author_editions(
    response: Response,
    subject: Annotated[Subject, Depends(get_subject)],
    db: Annotated[Session, Depends(get_db)],
) -> AuthorEditionList:
    org_id = _author_org(db, subject)
    editions = db.scalars(
        select(BookEdition)
        .where(BookEdition.org_id == org_id)
        .order_by(BookEdition.title, BookEdition.id)
        .limit(100)
    ).all()
    _private(response)
    return AuthorEditionList(
        items=[
            AuthorEditionView(id=item.id, title=item.title, is_published=item.is_published)
            for item in editions
        ]
    )


def _revision_snapshot(revision: ExerciseRevision) -> dict[str, object]:
    return {
        "kind": revision.kind,
        "prompt": revision.prompt,
        "options": revision.options,
        "sample": revision.sample,
        "rubric": revision.rubric,
        "answer_key": revision.answer_key,
    }


def register_exercise_draft(
    db: Session,
    *,
    exercise: Exercise,
    revision: ExerciseRevision,
    created_by: UUID,
) -> Publication:
    publication = _publication(
        org_id=exercise.org_id,
        resource_type="exercise",
        resource_id=exercise.id,
        revision=revision.revision,
        created_by=created_by,
        snapshot=_revision_snapshot(revision),
    )
    db.add(publication)
    db.flush()
    return publication


@router.get("/author/materials", response_model=AuthorPublicationList, tags=["author"])
def list_author_materials(
    response: Response,
    subject: Annotated[Subject, Depends(get_subject)],
    db: Annotated[Session, Depends(get_db)],
) -> AuthorPublicationList:
    org_id = _author_org(db, subject)
    rows = db.scalars(
        select(Publication)
        .where(Publication.org_id == org_id)
        .order_by(Publication.created_at.desc(), Publication.id)
        .limit(100)
    ).all()
    _private(response)
    return AuthorPublicationList(
        items=[_view(row) for row in rows if row.resource_type in {"course", "lesson", "exercise"}]
    )


@router.get("/author/publications/{id}", response_model=AuthorPublicationDetail, tags=["author"])
def get_author_publication(
    id: UUID,
    response: Response,
    subject: Annotated[Subject, Depends(get_subject)],
    db: Annotated[Session, Depends(get_db)],
) -> AuthorPublicationDetail:
    publication = db.get(Publication, id)
    if publication is None or not _has_org_role(
        db, subject, publication.org_id, {"author", "admin"}
    ):
        raise HTTPException(status_code=404, detail="Материал не найден.")
    if _reviewable_resource(db, publication) is None:
        raise HTTPException(status_code=404, detail="Материал не найден.")
    _private(response)
    return AuthorPublicationDetail(
        item=_view(publication), content_snapshot=publication.content_snapshot
    )


@router.post("/author/courses", response_model=AuthorDraftView, status_code=201, tags=["author"])
def create_course_draft(
    dto: CourseDraftInput,
    response: Response,
    subject: Annotated[Subject, Depends(get_subject)],
    db: Annotated[Session, Depends(get_db)],
) -> AuthorDraftView:
    org_id = _author_org(db, subject)
    if dto.expected_version != 0 or not dto.title:
        raise HTTPException(status_code=409, detail="Версия черновика изменилась.")
    edition = db.scalar(
        select(BookEdition).where(BookEdition.id == dto.edition_id, BookEdition.org_id == org_id)
    )
    if edition is None:
        raise HTTPException(status_code=404, detail="Редакция книги не найдена.")
    course = Course(
        id=uuid4(), org_id=org_id, title=dto.title, edition_id=edition.id, is_published=False
    )
    db.add(course)
    db.flush()
    publication = _publication(
        org_id=org_id,
        resource_type="course",
        resource_id=course.id,
        revision=1,
        created_by=subject.id,
        snapshot={"title": dto.title, "edition_id": str(edition.id)},
    )
    db.add(publication)
    db.flush()
    result = _view(publication)
    db.commit()
    _private(response)
    return result


@router.patch("/author/courses/{id}", response_model=AuthorDraftView, tags=["author"])
def update_course_draft(
    id: UUID,
    dto: CourseDraftInput,
    response: Response,
    subject: Annotated[Subject, Depends(get_subject)],
    db: Annotated[Session, Depends(get_db)],
) -> AuthorDraftView:
    course = db.scalar(select(Course).where(Course.id == id).with_for_update())
    if course is None:
        raise HTTPException(status_code=404, detail="Курс не найден.")
    require_course_author(db, subject, course)
    latest = _latest_publication(db, course.org_id, "course", course.id, lock=True)
    if latest is None or latest.state == "archived":
        raise HTTPException(status_code=404, detail="Курс не найден.")
    if dto.expected_version != latest.revision:
        raise HTTPException(status_code=409, detail="Версия черновика изменилась.")
    edition = db.scalar(
        select(BookEdition).where(
            BookEdition.id == dto.edition_id, BookEdition.org_id == course.org_id
        )
    )
    if edition is None:
        raise HTTPException(status_code=404, detail="Редакция книги не найдена.")
    publication = _publication(
        org_id=course.org_id,
        resource_type="course",
        resource_id=course.id,
        revision=latest.revision + 1,
        created_by=subject.id,
        snapshot={"title": dto.title, "edition_id": str(edition.id)},
    )
    db.add(publication)
    db.flush()
    result = _view(publication)
    db.commit()
    _private(response)
    return result


@router.post("/author/lessons", response_model=AuthorDraftView, status_code=201, tags=["author"])
def create_lesson_draft(
    dto: LessonDraftInput,
    response: Response,
    subject: Annotated[Subject, Depends(get_subject)],
    db: Annotated[Session, Depends(get_db)],
) -> AuthorDraftView:
    course = db.get(Course, dto.course_id)
    if course is None:
        raise HTTPException(status_code=404, detail="Курс не найден.")
    require_course_author(db, subject, course)
    if dto.expected_version != 0 or not dto.title:
        raise HTTPException(status_code=409, detail="Версия черновика изменилась.")
    lesson = Lesson(
        id=uuid4(),
        org_id=course.org_id,
        course_id=course.id,
        revision=1,
        title=dto.title,
        body_markdown=dto.body_markdown,
        order_index=dto.order_index,
        is_published=False,
    )
    db.add(lesson)
    db.flush()
    publication = _publication(
        org_id=course.org_id,
        resource_type="lesson",
        resource_id=lesson.id,
        revision=1,
        created_by=subject.id,
        snapshot={
            "course_id": str(course.id),
            "title": dto.title,
            "body_markdown": dto.body_markdown,
            "order_index": dto.order_index,
        },
    )
    db.add(publication)
    db.flush()
    result = _view(publication)
    db.commit()
    _private(response)
    return result


@router.patch("/author/lessons/{id}", response_model=AuthorDraftView, tags=["author"])
def update_lesson_draft(
    id: UUID,
    dto: LessonDraftInput,
    response: Response,
    subject: Annotated[Subject, Depends(get_subject)],
    db: Annotated[Session, Depends(get_db)],
) -> AuthorDraftView:
    lesson = db.scalar(select(Lesson).where(Lesson.id == id).with_for_update())
    if lesson is None or lesson.course_id != dto.course_id:
        raise HTTPException(status_code=404, detail="Урок не найден.")
    course = db.get(Course, lesson.course_id)
    if course is None:
        raise HTTPException(status_code=404, detail="Урок не найден.")
    require_course_author(db, subject, course)
    latest = _latest_publication(db, lesson.org_id, "lesson", lesson.id, lock=True)
    if latest is None and lesson.is_published:
        latest = _publication(
            org_id=lesson.org_id,
            resource_type="lesson",
            resource_id=lesson.id,
            revision=lesson.revision,
            created_by=subject.id,
            snapshot={
                "course_id": str(course.id),
                "title": lesson.title,
                "body_markdown": lesson.body_markdown,
                "order_index": lesson.order_index,
            },
        )
        latest.state = "published"
        latest.published_by = subject.id
        latest.published_at = _now()
        db.add(latest)
        db.flush()
    if latest is not None:
        if latest.state == "archived":
            raise HTTPException(status_code=404, detail="Урок не найден.")
        if dto.expected_version != latest.revision:
            raise HTTPException(status_code=409, detail="Версия черновика изменилась.")
        next_revision = latest.revision + 1
    else:
        if dto.expected_version != 0:
            raise HTTPException(status_code=409, detail="Версия черновика изменилась.")
        next_revision = 1
    publication = _publication(
        org_id=lesson.org_id,
        resource_type="lesson",
        resource_id=lesson.id,
        revision=next_revision,
        created_by=subject.id,
        snapshot={
            "course_id": str(course.id),
            "title": dto.title,
            "body_markdown": dto.body_markdown,
            "order_index": dto.order_index,
        },
    )
    db.add(publication)
    db.flush()
    result = _view(publication)
    db.commit()
    _private(response)
    return result


def _reviewable_resource(db: Session, publication: Publication) -> tuple[Course, UUID] | None:
    if publication.resource_type == "course":
        course = db.scalar(
            select(Course).where(
                Course.id == publication.resource_id, Course.org_id == publication.org_id
            )
        )
    elif publication.resource_type in {"lesson", "exercise"}:
        if publication.resource_type == "lesson":
            row = db.scalar(
                select(Lesson).where(
                    Lesson.id == publication.resource_id, Lesson.org_id == publication.org_id
                )
            )
        else:
            row = db.scalar(
                select(Exercise).where(
                    Exercise.id == publication.resource_id, Exercise.org_id == publication.org_id
                )
            )
        course = db.get(Course, row.course_id) if row is not None else None
    else:
        return None
    if course is None:
        return None
    return course, course.id


@router.post(
    "/author/publications/{id}/approve",
    response_model=AuthorDraftView,
    tags=["author"],
)
def approve_publication(
    id: UUID,
    dto: PublicationApprovalInput,
    response: Response,
    subject: Annotated[Subject, Depends(get_subject)],
    db: Annotated[Session, Depends(get_db)],
) -> AuthorDraftView:
    publication = db.scalar(select(Publication).where(Publication.id == id).with_for_update())
    if publication is None:
        raise HTTPException(status_code=404, detail="Материал не найден.")
    if dto.expected_version != publication.revision:
        raise HTTPException(status_code=409, detail="Версия материала изменилась.")
    if publication.state != "draft":
        raise HTTPException(status_code=409, detail="Утверждать можно только черновик.")
    resource = _reviewable_resource(db, publication)
    if resource is None or not _has_org_role(db, subject, publication.org_id, {"author", "admin"}):
        raise HTTPException(status_code=404, detail="Материал не найден.")
    if subject.id == publication.created_by:
        raise HTTPException(
            status_code=403, detail="Автор не может утверждать собственную редакцию."
        )
    attestation = dto.reviewer_attestation
    if len(attestation) < 12:
        raise HTTPException(status_code=422, detail="Укажите проверку этой редакции.")
    now = _now()
    publication.state = "approved"
    publication.approved_by = subject.id
    publication.approval_label = subject.display_name[:200]
    publication.reviewer_attestation = attestation
    publication.approved_at = now
    if publication.resource_type == "exercise":
        exercise_revision = db.get(
            ExerciseRevision, (publication.resource_id, publication.revision)
        )
        if exercise_revision is not None:
            exercise_revision.approved_by = subject.id
            exercise_revision.approval_label = publication.approval_label
            exercise_revision.approved_at = now
    _audit(
        db,
        subject=subject,
        publication=publication,
        event_type="PublicationApproved",
        metadata={"attestation_sha256": hashlib.sha256(attestation.encode("utf-8")).hexdigest()},
    )
    db.flush()
    result = _view(publication)
    db.commit()
    _private(response)
    return result


@router.post(
    "/author/publications/{id}/publish",
    response_model=AuthorDraftView,
    tags=["author"],
)
def publish_publication(
    id: UUID,
    dto: PublicationVersionInput,
    response: Response,
    subject: Annotated[Subject, Depends(get_subject)],
    db: Annotated[Session, Depends(get_db)],
) -> AuthorDraftView:
    publication = db.scalar(select(Publication).where(Publication.id == id).with_for_update())
    if publication is None:
        raise HTTPException(status_code=404, detail="Материал не найден.")
    if dto.expected_version != publication.revision:
        raise HTTPException(status_code=409, detail="Версия материала изменилась.")
    if publication.state != "approved" or publication.approved_by is None:
        raise HTTPException(status_code=409, detail="Сначала требуется утверждение человека.")
    resource = _reviewable_resource(db, publication)
    if resource is None:
        raise HTTPException(status_code=404, detail="Материал не найден.")
    course, _ = resource
    require_course_author(db, subject, course)
    snapshot = publication.content_snapshot
    now = _now()
    if publication.resource_type == "course":
        assert snapshot is not None
        course.title = str(snapshot["title"])
        course.edition_id = UUID(str(snapshot["edition_id"]))
        course.is_published = True
    elif publication.resource_type == "lesson":
        lesson = db.get(Lesson, publication.resource_id)
        assert lesson is not None and snapshot is not None
        lesson.title = str(snapshot["title"])
        lesson.body_markdown = str(snapshot["body_markdown"])
        lesson.order_index = int(snapshot["order_index"])
        lesson.revision = publication.revision
        lesson.is_published = True
    elif publication.resource_type == "exercise":
        exercise = db.get(Exercise, publication.resource_id)
        revision = db.get(ExerciseRevision, (publication.resource_id, publication.revision))
        if exercise is None or revision is None or revision.approved_by is None:
            raise HTTPException(status_code=409, detail="Утверждённая редакция задания недоступна.")
        exercise.published_revision = publication.revision
        exercise.is_published = True
        revision.state = "published"
        revision.published_at = now
    publication.state = "published"
    publication.published_by = subject.id
    publication.published_at = now
    _audit(
        db,
        subject=subject,
        publication=publication,
        event_type="PublicationPublished",
        metadata={"approved_by": str(publication.approved_by)},
    )
    db.flush()
    result = _view(publication)
    db.commit()
    _private(response)
    return result


@router.post(
    "/author/publications/{id}/archive",
    response_model=AuthorDraftView,
    tags=["author"],
)
def archive_publication(
    id: UUID,
    dto: PublicationVersionInput,
    response: Response,
    subject: Annotated[Subject, Depends(get_subject)],
    db: Annotated[Session, Depends(get_db)],
) -> AuthorDraftView:
    publication = db.scalar(select(Publication).where(Publication.id == id).with_for_update())
    if publication is None:
        raise HTTPException(status_code=404, detail="Материал не найден.")
    if dto.expected_version != publication.revision:
        raise HTTPException(status_code=409, detail="Версия материала изменилась.")
    resource = _reviewable_resource(db, publication)
    if resource is None:
        raise HTTPException(status_code=404, detail="Материал не найден.")
    course, _ = resource
    require_course_author(db, subject, course)
    publication.state = "archived"
    if publication.resource_type == "course":
        course.is_published = False
    elif publication.resource_type == "lesson":
        lesson = db.get(Lesson, publication.resource_id)
        if lesson is not None and lesson.revision == publication.revision:
            lesson.is_published = False
    elif publication.resource_type == "exercise":
        exercise = db.get(Exercise, publication.resource_id)
        if exercise is not None and exercise.published_revision == publication.revision:
            exercise.published_revision = None
            exercise.is_published = False
    _audit(
        db,
        subject=subject,
        publication=publication,
        event_type="PublicationArchived",
        metadata={},
    )
    db.flush()
    result = _view(publication)
    db.commit()
    _private(response)
    return result
