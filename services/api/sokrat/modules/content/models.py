"""Published book and course resources backed by generated private object keys."""

from __future__ import annotations

from datetime import datetime
from typing import Any
from uuid import UUID, uuid4

from sqlalchemy import (
    JSON,
    BigInteger,
    Boolean,
    CheckConstraint,
    Computed,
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
from sqlalchemy.dialects.postgresql import TSVECTOR
from sqlalchemy.orm import Mapped, mapped_column

from ..identity.models import IdentityBase

ContentBase = IdentityBase


class Book(ContentBase):
    __tablename__ = "content_books"
    __table_args__ = (UniqueConstraint("org_id", "id", name="uq_content_books_org_id"),)

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    org_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("identity_organizations.id", ondelete="RESTRICT"),
        nullable=False,
    )
    slug: Mapped[str] = mapped_column(String(120), nullable=False, unique=True)
    title: Mapped[str] = mapped_column(String(300), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False, default="")
    author_display_name: Mapped[str] = mapped_column(String(200), nullable=False)
    is_published: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class BookEdition(ContentBase):
    __tablename__ = "content_editions"
    __table_args__ = (
        UniqueConstraint("org_id", "id", name="uq_content_editions_org_id"),
        UniqueConstraint("book_id", "version", name="uq_content_editions_book_version"),
        ForeignKeyConstraint(
            ["org_id", "book_id"], ["content_books.org_id", "content_books.id"], ondelete="CASCADE"
        ),
        CheckConstraint("version >= 1", name="ck_content_editions_version"),
        CheckConstraint("page_count >= 1", name="ck_content_editions_page_count"),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    org_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    book_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    version: Mapped[int] = mapped_column(Integer, nullable=False)
    title: Mapped[str] = mapped_column(String(300), nullable=False)
    storage_key: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), nullable=False, unique=True)
    content_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    page_count: Mapped[int] = mapped_column(Integer, nullable=False)
    is_published: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class Chapter(ContentBase):
    __tablename__ = "content_chapters"
    __table_args__ = (
        UniqueConstraint("edition_id", "first_page_index", name="uq_content_chapters_edition_page"),
        CheckConstraint("first_page_index >= 0", name="ck_content_chapters_page_index"),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    edition_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("content_editions.id", ondelete="CASCADE"), nullable=False
    )
    title: Mapped[str] = mapped_column(String(300), nullable=False)
    first_page_index: Mapped[int] = mapped_column(Integer, nullable=False)


class Course(ContentBase):
    __tablename__ = "content_courses"
    __table_args__ = (
        UniqueConstraint("org_id", "id", name="uq_content_courses_org_id"),
        ForeignKeyConstraint(
            ["org_id", "edition_id"],
            ["content_editions.org_id", "content_editions.id"],
            ondelete="RESTRICT",
            use_alter=True,
        ),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    org_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("identity_organizations.id", ondelete="RESTRICT"),
        nullable=False,
    )
    title: Mapped[str] = mapped_column(String(300), nullable=False)
    edition_id: Mapped[UUID | None] = mapped_column(Uuid(as_uuid=True))
    is_published: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class ContentAsset(ContentBase):
    __tablename__ = "content_assets"
    __table_args__ = (
        UniqueConstraint("org_id", "id", name="uq_content_assets_org_id"),
        CheckConstraint("size_bytes > 0", name="ck_content_assets_size"),
        CheckConstraint("state IN ('ready', 'rejected')", name="ck_content_assets_state"),
        Index("ix_content_assets_org_created", "org_id", "created_at"),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    org_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("identity_organizations.id", ondelete="RESTRICT"),
        nullable=False,
    )
    uploaded_by: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("identity_subjects.id", ondelete="RESTRICT"),
        nullable=False,
    )
    display_name: Mapped[str] = mapped_column(String(300), nullable=False)
    media_type: Mapped[str] = mapped_column(String(120), nullable=False)
    size_bytes: Mapped[int] = mapped_column(BigInteger, nullable=False)
    sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    storage_key: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), nullable=False, unique=True)
    state: Mapped[str] = mapped_column(String(20), nullable=False, default="ready")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class ImportSource(ContentBase):
    __tablename__ = "content_import_sources"
    __table_args__ = (
        UniqueConstraint("org_id", "id", name="uq_content_import_sources_org_id"),
        UniqueConstraint(
            "edition_id",
            "content_hash",
            "parser_version",
            name="uq_content_import_sources_dedupe",
        ),
        ForeignKeyConstraint(
            ["org_id", "edition_id"],
            ["content_editions.org_id", "content_editions.id"],
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["org_id", "asset_id"],
            ["content_assets.org_id", "content_assets.id"],
            ondelete="RESTRICT",
        ),
        CheckConstraint("source_version >= 1", name="ck_content_import_sources_version"),
        CheckConstraint(
            "page_count IS NULL OR page_count >= 1", name="ck_content_import_sources_pages"
        ),
        CheckConstraint(
            "quality_state IN ('ready_for_review', 'needs_review', 'ocr_required')",
            name="ck_content_import_sources_quality",
        ),
        Index("ix_content_import_sources_edition", "org_id", "edition_id", "source_version"),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    org_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    asset_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    edition_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    source_version: Mapped[int] = mapped_column(Integer, nullable=False)
    content_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    parser_version: Mapped[str] = mapped_column(String(80), nullable=False)
    page_count: Mapped[int | None] = mapped_column(Integer)
    quality_state: Mapped[str] = mapped_column(String(24), nullable=False)
    quality_report: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class Publication(ContentBase):
    __tablename__ = "content_publications"
    __table_args__ = (
        UniqueConstraint("resource_type", "resource_id", "revision", name="uq_publication_rev"),
        CheckConstraint("revision >= 1", name="ck_content_publications_revision"),
        CheckConstraint(
            "state IN ('draft', 'approved', 'published', 'archived')",
            name="ck_content_publications_state",
        ),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    org_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("identity_organizations.id", ondelete="RESTRICT"),
        nullable=False,
    )
    resource_type: Mapped[str] = mapped_column(String(40), nullable=False)
    resource_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    revision: Mapped[int] = mapped_column(Integer, nullable=False)
    state: Mapped[str] = mapped_column(String(20), nullable=False, default="draft")
    created_by: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("identity_subjects.id", ondelete="RESTRICT"),
        nullable=False,
    )
    content_snapshot: Mapped[dict[str, Any] | None] = mapped_column(JSON)
    approved_by: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("identity_subjects.id", ondelete="RESTRICT")
    )
    approval_label: Mapped[str | None] = mapped_column(String(200))
    reviewer_attestation: Mapped[str | None] = mapped_column(Text)
    approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    published_by: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("identity_subjects.id", ondelete="RESTRICT")
    )
    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class SourceFragment(ContentBase):
    __tablename__ = "content_fragments"
    __table_args__ = (
        UniqueConstraint("org_id", "id", name="uq_content_fragments_org_id"),
        ForeignKeyConstraint(
            ["org_id", "course_id"],
            ["content_courses.org_id", "content_courses.id"],
            ondelete="CASCADE",
        ),
        ForeignKeyConstraint(
            ["org_id", "edition_id"],
            ["content_editions.org_id", "content_editions.id"],
            ondelete="CASCADE",
        ),
        ForeignKeyConstraint(
            ["org_id", "source_id"],
            ["content_import_sources.org_id", "content_import_sources.id"],
            ondelete="CASCADE",
        ),
        UniqueConstraint(
            "edition_id",
            "source_id",
            "source_version",
            "content_hash",
            name="uq_content_fragments_source_version_hash",
        ),
        CheckConstraint("source_version >= 1", name="ck_content_fragments_source_version"),
        CheckConstraint(
            "quality_state IN ('draft', 'needs_review', 'approved', 'published', 'rejected')",
            name="ck_content_fragments_quality_state",
        ),
        CheckConstraint(
            "course_id IS NOT NULL OR (edition_id IS NOT NULL AND source_id IS NOT NULL)",
            name="ck_content_fragments_has_parent",
        ),
        Index("ix_content_fragments_edition_quality", "org_id", "edition_id", "quality_state"),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    org_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    course_id: Mapped[UUID | None] = mapped_column(Uuid(as_uuid=True))
    edition_id: Mapped[UUID | None] = mapped_column(Uuid(as_uuid=True))
    source_id: Mapped[UUID | None] = mapped_column(Uuid(as_uuid=True))
    source_version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    title: Mapped[str] = mapped_column(String(300), nullable=False)
    locator: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False)
    text: Mapped[str] = mapped_column(Text, nullable=False)
    search_vector: Mapped[str] = mapped_column(
        TSVECTOR,
        Computed(
            "setweight(to_tsvector('russian'::regconfig, coalesce(title, '')), 'A') || "
            "setweight(to_tsvector('simple'::regconfig, coalesce(title, '')), 'A') || "
            "setweight(to_tsvector('russian'::regconfig, coalesce(text, '')), 'B') || "
            "setweight(to_tsvector('simple'::regconfig, coalesce(text, '')), 'B')",
            persisted=True,
        ),
        nullable=False,
    )
    content_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    publication_revision: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    quality_state: Mapped[str] = mapped_column(String(24), nullable=False, default="draft")
    is_published: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
