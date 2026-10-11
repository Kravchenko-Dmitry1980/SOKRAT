"""Private, subject-scoped retrieval cache records."""

from __future__ import annotations

from datetime import datetime
from uuid import UUID, uuid4

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    Uuid,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from ..identity.models import IdentityBase


class RetrievalCache(IdentityBase):
    __tablename__ = "content_retrieval_cache"
    __table_args__ = (
        UniqueConstraint(
            "subject_id",
            "entitlement_version",
            "course_id",
            "edition_id",
            "publication_revision",
            "query_hash",
            "retrieval_version",
            name="uq_content_retrieval_cache_scope",
        ),
        CheckConstraint("entitlement_version >= 1", name="ck_retrieval_cache_entitlement_version"),
        CheckConstraint(
            "publication_revision >= 1", name="ck_retrieval_cache_publication_revision"
        ),
        CheckConstraint("query_hash ~ '^[0-9a-f]{64}$'", name="ck_retrieval_cache_query_hash"),
        CheckConstraint("retrieval_version <> ''", name="ck_retrieval_cache_version"),
        CheckConstraint(
            "jsonb_typeof(fragment_ids) = 'array' AND jsonb_array_length(fragment_ids) <= 5",
            name="ck_retrieval_cache_fragment_ids",
        ),
        CheckConstraint("expires_at > created_at", name="ck_retrieval_cache_expiry"),
        Index("ix_content_retrieval_cache_expiry", "expires_at"),
        Index("ix_content_retrieval_cache_subject_created", "subject_id", "created_at", "id"),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    subject_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("identity_subjects.id", ondelete="CASCADE"), nullable=False
    )
    entitlement_version: Mapped[int] = mapped_column(Integer, nullable=False)
    course_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("content_courses.id", ondelete="CASCADE"), nullable=False
    )
    edition_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("content_editions.id", ondelete="CASCADE"), nullable=False
    )
    publication_revision: Mapped[int] = mapped_column(Integer, nullable=False)
    query_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    retrieval_version: Mapped[str] = mapped_column(String(40), nullable=False)
    fragment_ids: Mapped[list[str]] = mapped_column(JSONB, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class Conversation(IdentityBase):
    """Private learner dialogue scoped to one currently authorized course edition."""

    __tablename__ = "dialogue_conversations"
    __table_args__ = (
        CheckConstraint("mode IN ('explain', 'discuss', 'check')", name="ck_dialogue_mode"),
        UniqueConstraint("id", "owner_id", name="uq_dialogue_conversations_id_owner"),
        Index("ix_dialogue_conversations_owner_updated", "owner_id", "updated_at"),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    owner_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("identity_subjects.id", ondelete="CASCADE"), nullable=False
    )
    course_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("content_courses.id", ondelete="CASCADE"), nullable=False
    )
    edition_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("content_editions.id", ondelete="RESTRICT"), nullable=False
    )
    mode: Mapped[str] = mapped_column(String(16), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now()
    )


class DialogueMessage(IdentityBase):
    """Private message body and server-resolved context; never a source of authority."""

    __tablename__ = "dialogue_messages"
    __table_args__ = (
        CheckConstraint("role IN ('user', 'assistant')", name="ck_dialogue_message_role"),
        CheckConstraint(
            "status IN ('queued', 'searching', 'answering', 'completed', "
            "'insufficient_sources', 'limited', 'unavailable', 'usage_unknown')",
            name="ck_dialogue_message_status",
        ),
        CheckConstraint("length(body) BETWEEN 1 AND 30000", name="ck_dialogue_message_body"),
        CheckConstraint(
            "idempotency_key IS NULL OR role = 'user'", name="ck_dialogue_message_idempotency_role"
        ),
        CheckConstraint(
            "(idempotency_key IS NULL AND request_hash IS NULL) OR "
            "(idempotency_key IS NOT NULL AND request_hash ~ '^[0-9a-f]{64}$')",
            name="ck_dialogue_message_idempotency_pair",
        ),
        CheckConstraint(
            "source_revision IS NULL OR source_revision >= 1",
            name="ck_dialogue_message_source_revision",
        ),
        UniqueConstraint("id", "owner_id", name="uq_dialogue_messages_id_owner"),
        UniqueConstraint("owner_id", "idempotency_key", name="uq_dialogue_message_idempotency"),
        Index("ix_dialogue_messages_conversation_created", "conversation_id", "created_at", "id"),
        ForeignKeyConstraint(
            ["conversation_id", "owner_id"],
            ["dialogue_conversations.id", "dialogue_conversations.owner_id"],
            name="fk_dialogue_message_conversation_owner",
            ondelete="CASCADE",
        ),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    conversation_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    owner_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("identity_subjects.id", ondelete="CASCADE"), nullable=False
    )
    role: Mapped[str] = mapped_column(String(12), nullable=False)
    body: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = mapped_column(String(24), nullable=False)
    context_selection: Mapped[dict[str, object] | None] = mapped_column(JSONB)
    related_exercise_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("learning_exercises.id", ondelete="SET NULL")
    )
    source_revision: Mapped[int | None] = mapped_column(Integer)
    synthetic: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    idempotency_key: Mapped[UUID | None] = mapped_column(Uuid(as_uuid=True))
    request_hash: Mapped[str | None] = mapped_column(String(64))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class DialogueJob(IdentityBase):
    """One-shot durable dialogue work item; it has no automatic provider retries."""

    __tablename__ = "dialogue_jobs"
    __table_args__ = (
        CheckConstraint(
            "state IN ('queued', 'running', 'succeeded', 'failed', 'usage_unknown')",
            name="ck_dialogue_jobs_state",
        ),
        CheckConstraint("attempt_count BETWEEN 0 AND 1", name="ck_dialogue_jobs_attempt"),
        CheckConstraint("fencing_token >= 0", name="ck_dialogue_jobs_fence"),
        UniqueConstraint("user_message_id", name="uq_dialogue_jobs_user_message"),
        Index("ix_dialogue_jobs_claim", "state", "available_at", "created_at"),
        Index("ix_dialogue_jobs_owner_created", "owner_id", "created_at"),
        ForeignKeyConstraint(
            ["conversation_id", "owner_id"],
            ["dialogue_conversations.id", "dialogue_conversations.owner_id"],
            name="fk_dialogue_job_conversation_owner",
            ondelete="CASCADE",
        ),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    conversation_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    owner_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("identity_subjects.id", ondelete="CASCADE"), nullable=False
    )
    user_message_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("dialogue_messages.id", ondelete="CASCADE"), nullable=False
    )
    state: Mapped[str] = mapped_column(String(20), nullable=False, default="queued")
    stage: Mapped[str] = mapped_column(String(40), nullable=False, default="queued")
    attempt_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    available_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    lease_owner: Mapped[str | None] = mapped_column(String(120))
    lease_expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    fencing_token: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    result_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("dialogue_messages.id", ondelete="SET NULL")
    )
    error_code: Mapped[str | None] = mapped_column(String(80))
    dispatch_started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now()
    )


class DialogueCitation(IdentityBase):
    """A citation persisted only after source membership and exact quote validation."""

    __tablename__ = "dialogue_citations"
    __table_args__ = (
        CheckConstraint("source_version >= 1", name="ck_dialogue_citation_source_version"),
        CheckConstraint("publication_revision >= 1", name="ck_dialogue_citation_publication_rev"),
        CheckConstraint("content_hash ~ '^[0-9a-f]{64}$'", name="ck_dialogue_citation_hash"),
        CheckConstraint("length(quote) BETWEEN 1 AND 600", name="ck_dialogue_citation_quote"),
        UniqueConstraint("message_id", "fragment_id", name="uq_dialogue_citation_message_fragment"),
        ForeignKeyConstraint(
            ["message_id", "owner_id"],
            ["dialogue_messages.id", "dialogue_messages.owner_id"],
            name="fk_dialogue_citation_message_owner",
            ondelete="CASCADE",
        ),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    message_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    owner_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("identity_subjects.id", ondelete="CASCADE"), nullable=False
    )
    fragment_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("content_fragments.id", ondelete="CASCADE"), nullable=False
    )
    edition_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("content_editions.id", ondelete="RESTRICT"), nullable=False
    )
    source_version: Mapped[int] = mapped_column(Integer, nullable=False)
    publication_revision: Mapped[int] = mapped_column(Integer, nullable=False)
    content_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    locator: Mapped[dict[str, object]] = mapped_column(JSONB, nullable=False)
    quote: Mapped[str] = mapped_column(String(600), nullable=False)
