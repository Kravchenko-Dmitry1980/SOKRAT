"""Explicit learner-to-instructor handoff; never reads private conversations."""

from __future__ import annotations

from datetime import datetime
from typing import Annotated
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import BaseModel, ConfigDict, Field, field_validator
from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    String,
    Text,
    UniqueConstraint,
    Uuid,
    and_,
    exists,
    func,
    or_,
    select,
)
from sqlalchemy.orm import Mapped, Session, mapped_column

from ..access.service import ResourceNotFound, authorize_course
from ..content.models import Course, Publication
from ..identity.models import IdentityBase, Membership, Subject
from ..identity.router import get_db, get_subject

router = APIRouter(prefix="/api/v1")


class TeacherQuestion(IdentityBase):
    __tablename__ = "learning_teacher_questions"
    __table_args__ = (
        CheckConstraint("length(question) BETWEEN 1 AND 5000", name="ck_teacher_question_text"),
        CheckConstraint(
            "approved_context IS NULL OR length(approved_context) <= 2000",
            name="ck_teacher_question_context",
        ),
        CheckConstraint(
            "state IN ('open', 'answered', 'closed')", name="ck_teacher_question_state"
        ),
        UniqueConstraint("org_id", "course_id", "id", name="uq_teacher_questions_scope_id"),
        ForeignKeyConstraint(
            ["org_id", "course_id"],
            ["content_courses.org_id", "content_courses.id"],
            ondelete="CASCADE",
        ),
        Index("ix_teacher_questions_author_created", "assigned_author_id", "created_at"),
        Index("ix_teacher_questions_owner_created", "owner_id", "created_at"),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    org_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    course_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    owner_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("identity_subjects.id", ondelete="CASCADE"), nullable=False
    )
    assigned_author_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("identity_subjects.id", ondelete="RESTRICT"), nullable=False
    )
    question: Mapped[str] = mapped_column(Text, nullable=False)
    approved_context: Mapped[str | None] = mapped_column(Text)
    state: Mapped[str] = mapped_column(String(16), nullable=False, default="open")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class TeacherReply(IdentityBase):
    __tablename__ = "learning_teacher_replies"
    __table_args__ = (
        CheckConstraint("length(text) BETWEEN 1 AND 10000", name="ck_teacher_reply_text"),
        ForeignKeyConstraint(
            ["org_id", "course_id", "question_id"],
            [
                "learning_teacher_questions.org_id",
                "learning_teacher_questions.course_id",
                "learning_teacher_questions.id",
            ],
            ondelete="CASCADE",
        ),
        Index("ix_teacher_replies_question_created", "question_id", "created_at"),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    org_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    course_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    question_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    author_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("identity_subjects.id", ondelete="RESTRICT"), nullable=False
    )
    text: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class TeacherQuestionInput(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    course_id: UUID
    question: str = Field(min_length=1, max_length=5000)
    approved_context: str | None = Field(default=None, max_length=2000)

    @field_validator("question", "approved_context")
    @classmethod
    def trim_text(cls, value: str | None) -> str | None:
        return value.strip() if value is not None else None


class TeacherReplyInput(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    text: str = Field(min_length=1, max_length=10000)

    @field_validator("text")
    @classmethod
    def trim_text(cls, value: str) -> str:
        return value.strip()


class TeacherReplyView(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    id: UUID
    text: str
    created_at: datetime


class TeacherQuestionView(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    id: UUID
    course_id: UUID
    question: str
    approved_context: str | None
    state: str
    created_at: datetime
    replies: list[TeacherReplyView]


class TeacherQuestionList(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    items: list[TeacherQuestionView]


def _private(response: Response) -> None:
    response.headers["Cache-Control"] = "private, no-store"
    response.headers["Vary"] = "Cookie"
    response.headers["X-Content-Type-Options"] = "nosniff"


def _view(db: Session, row: TeacherQuestion) -> TeacherQuestionView:
    replies = db.scalars(
        select(TeacherReply)
        .where(
            TeacherReply.org_id == row.org_id,
            TeacherReply.course_id == row.course_id,
            TeacherReply.question_id == row.id,
        )
        .order_by(TeacherReply.created_at, TeacherReply.id)
        .limit(50)
    ).all()
    return TeacherQuestionView(
        id=row.id,
        course_id=row.course_id,
        question=row.question,
        approved_context=row.approved_context,
        state=row.state,
        created_at=row.created_at,
        replies=[
            TeacherReplyView(id=item.id, text=item.text, created_at=item.created_at)
            for item in replies
        ],
    )


def _assigned_author(db: Session, course: Course) -> UUID | None:
    return db.scalar(
        select(Publication.created_by)
        .join(
            Membership,
            and_(
                Membership.subject_id == Publication.created_by,
                Membership.org_id == Publication.org_id,
                Membership.role == "author",
            ),
        )
        .where(
            Publication.org_id == course.org_id,
            Publication.resource_type == "course",
            Publication.resource_id == course.id,
            Publication.state == "published",
        )
        .order_by(Publication.revision.asc())
        .limit(1)
    )


@router.post(
    "/teacher-questions",
    response_model=TeacherQuestionView,
    status_code=201,
    tags=["teacher-questions"],
)
def submit_teacher_question(
    dto: TeacherQuestionInput,
    response: Response,
    subject: Annotated[Subject, Depends(get_subject)],
    db: Annotated[Session, Depends(get_db)],
) -> TeacherQuestionView:
    course = db.get(Course, dto.course_id)
    if course is None or not course.is_published:
        raise HTTPException(status_code=404, detail="Курс не найден.")
    try:
        authorize_course(db, subject, course.id, "corpus.read")
    except ResourceNotFound as error:
        raise HTTPException(status_code=404, detail="Курс не найден.") from error
    assigned_author_id = _assigned_author(db, course)
    if assigned_author_id is None or not dto.question:
        raise HTTPException(status_code=404, detail="Курс не найден.")
    row = TeacherQuestion(
        org_id=course.org_id,
        course_id=course.id,
        owner_id=subject.id,
        assigned_author_id=assigned_author_id,
        question=dto.question,
        approved_context=dto.approved_context or None,
    )
    db.add(row)
    db.flush()
    result = _view(db, row)
    db.commit()
    _private(response)
    return result


@router.get("/teacher-questions", response_model=TeacherQuestionList, tags=["teacher-questions"])
def list_teacher_questions(
    response: Response,
    subject: Annotated[Subject, Depends(get_subject)],
    db: Annotated[Session, Depends(get_db)],
) -> TeacherQuestionList:
    current_author_membership = exists(
        select(Membership.subject_id).where(
            Membership.subject_id == subject.id,
            Membership.org_id == TeacherQuestion.org_id,
            Membership.role == "author",
        )
    )
    rows = db.scalars(
        select(TeacherQuestion)
        .where(
            or_(
                TeacherQuestion.owner_id == subject.id,
                and_(
                    TeacherQuestion.assigned_author_id == subject.id,
                    current_author_membership,
                ),
            )
        )
        .order_by(TeacherQuestion.created_at.desc(), TeacherQuestion.id)
        .limit(100)
    ).all()
    _private(response)
    return TeacherQuestionList(items=[_view(db, row) for row in rows])


@router.post(
    "/teacher-questions/{id}/replies",
    response_model=TeacherReplyView,
    status_code=201,
    tags=["teacher-questions"],
)
def reply_to_teacher_question(
    id: UUID,
    dto: TeacherReplyInput,
    response: Response,
    subject: Annotated[Subject, Depends(get_subject)],
    db: Annotated[Session, Depends(get_db)],
) -> TeacherReplyView:
    question = db.scalar(select(TeacherQuestion).where(TeacherQuestion.id == id).with_for_update())
    author_membership = (
        db.scalar(
            select(Membership.subject_id).where(
                Membership.subject_id == subject.id,
                Membership.org_id == question.org_id if question else False,
                Membership.role == "author",
            )
        )
        if question is not None
        else None
    )
    if question is None or question.assigned_author_id != subject.id or author_membership is None:
        raise HTTPException(status_code=404, detail="Вопрос не найден.")
    if question.state == "closed":
        raise HTTPException(status_code=409, detail="Вопрос уже закрыт.")
    if not dto.text:
        raise HTTPException(status_code=422, detail="Ответ не может быть пустым.")
    reply = TeacherReply(
        org_id=question.org_id,
        course_id=question.course_id,
        question_id=question.id,
        author_id=subject.id,
        text=dto.text,
    )
    db.add(reply)
    question.state = "answered"
    db.flush()
    result = TeacherReplyView(id=reply.id, text=reply.text, created_at=reply.created_at)
    db.commit()
    _private(response)
    return result
