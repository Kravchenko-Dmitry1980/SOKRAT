"""Private, subject-scoped retrieval cache records."""

from __future__ import annotations

from datetime import datetime
from uuid import UUID, uuid4

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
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
