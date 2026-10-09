"""Add scoped Russian/simple full-text retrieval and private ID-only cache."""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "20261009_0005_search"
down_revision: str | None = "20261009_0004_imports"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

SEARCH_VECTOR = (
    "setweight(to_tsvector('russian'::regconfig, coalesce(title, '')), 'A') || "
    "setweight(to_tsvector('simple'::regconfig, coalesce(title, '')), 'A') || "
    "setweight(to_tsvector('russian'::regconfig, coalesce(text, '')), 'B') || "
    "setweight(to_tsvector('simple'::regconfig, coalesce(text, '')), 'B')"
)


def upgrade() -> None:
    op.add_column(
        "content_fragments",
        sa.Column(
            "search_vector",
            postgresql.TSVECTOR(),
            sa.Computed(SEARCH_VECTOR, persisted=True),
            nullable=False,
        ),
    )
    op.create_index(
        "ix_content_fragments_search_vector_gin",
        "content_fragments",
        ["search_vector"],
        postgresql_using="gin",
    )
    op.create_index(
        "ix_content_fragments_course_revision",
        "content_fragments",
        ["org_id", "course_id", "edition_id", "publication_revision"],
        postgresql_where=sa.text("is_published IS TRUE"),
    )
    op.create_table(
        "content_retrieval_cache",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("subject_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("entitlement_version", sa.Integer(), nullable=False),
        sa.Column("course_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("edition_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("publication_revision", sa.Integer(), nullable=False),
        sa.Column("query_hash", sa.String(length=64), nullable=False),
        sa.Column("retrieval_version", sa.String(length=40), nullable=False),
        sa.Column("fragment_ids", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "entitlement_version >= 1", name="ck_retrieval_cache_entitlement_version"
        ),
        sa.CheckConstraint(
            "publication_revision >= 1", name="ck_retrieval_cache_publication_revision"
        ),
        sa.CheckConstraint("query_hash ~ '^[0-9a-f]{64}$'", name="ck_retrieval_cache_query_hash"),
        sa.CheckConstraint("retrieval_version <> ''", name="ck_retrieval_cache_version"),
        sa.CheckConstraint(
            "jsonb_typeof(fragment_ids) = 'array' AND jsonb_array_length(fragment_ids) <= 5",
            name="ck_retrieval_cache_fragment_ids",
        ),
        sa.CheckConstraint("expires_at > created_at", name="ck_retrieval_cache_expiry"),
        sa.ForeignKeyConstraint(["subject_id"], ["identity_subjects.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["course_id"], ["content_courses.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["edition_id"], ["content_editions.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "subject_id",
            "entitlement_version",
            "course_id",
            "edition_id",
            "publication_revision",
            "query_hash",
            "retrieval_version",
            name="uq_content_retrieval_cache_scope",
        ),
    )
    op.create_index("ix_content_retrieval_cache_expiry", "content_retrieval_cache", ["expires_at"])
    op.create_index(
        "ix_content_retrieval_cache_subject_created",
        "content_retrieval_cache",
        ["subject_id", "created_at", "id"],
    )


def downgrade() -> None:
    op.drop_index(
        "ix_content_retrieval_cache_subject_created", table_name="content_retrieval_cache"
    )
    op.drop_index("ix_content_retrieval_cache_expiry", table_name="content_retrieval_cache")
    op.drop_table("content_retrieval_cache")
    op.drop_index("ix_content_fragments_course_revision", table_name="content_fragments")
    op.drop_index("ix_content_fragments_search_vector_gin", table_name="content_fragments")
    op.drop_column("content_fragments", "search_vector")
