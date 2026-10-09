"""Add private source assets, immutable imports, draft fragments and fenced jobs."""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "20261009_0004_imports"
down_revision: str | None = "20261009_0003"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "content_assets",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("org_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("uploaded_by", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("display_name", sa.String(length=300), nullable=False),
        sa.Column("media_type", sa.String(length=120), nullable=False),
        sa.Column("size_bytes", sa.BigInteger(), nullable=False),
        sa.Column("sha256", sa.String(length=64), nullable=False),
        sa.Column("storage_key", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("state", sa.String(length=20), nullable=False, server_default="ready"),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.CheckConstraint("size_bytes > 0", name="ck_content_assets_size"),
        sa.CheckConstraint("state IN ('ready', 'rejected')", name="ck_content_assets_state"),
        sa.ForeignKeyConstraint(["org_id"], ["identity_organizations.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["uploaded_by"], ["identity_subjects.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("org_id", "id", name="uq_content_assets_org_id"),
        sa.UniqueConstraint("storage_key", name="uq_content_assets_storage_key"),
    )
    op.create_index("ix_content_assets_org_created", "content_assets", ["org_id", "created_at"])

    op.create_table(
        "content_import_sources",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("org_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("asset_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("edition_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("source_version", sa.Integer(), nullable=False),
        sa.Column("content_hash", sa.String(length=64), nullable=False),
        sa.Column("parser_version", sa.String(length=80), nullable=False),
        sa.Column("page_count", sa.Integer(), nullable=True),
        sa.Column("quality_state", sa.String(length=24), nullable=False),
        sa.Column("quality_report", sa.JSON(), nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.CheckConstraint("source_version >= 1", name="ck_content_import_sources_version"),
        sa.CheckConstraint(
            "page_count IS NULL OR page_count >= 1", name="ck_content_import_sources_pages"
        ),
        sa.CheckConstraint(
            "quality_state IN ('ready_for_review', 'needs_review', 'ocr_required')",
            name="ck_content_import_sources_quality",
        ),
        sa.ForeignKeyConstraint(
            ["org_id", "edition_id"],
            ["content_editions.org_id", "content_editions.id"],
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["org_id", "asset_id"],
            ["content_assets.org_id", "content_assets.id"],
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("org_id", "id", name="uq_content_import_sources_org_id"),
        sa.UniqueConstraint(
            "edition_id",
            "content_hash",
            "parser_version",
            name="uq_content_import_sources_dedupe",
        ),
    )
    op.create_index(
        "ix_content_import_sources_edition",
        "content_import_sources",
        ["org_id", "edition_id", "source_version"],
    )

    op.create_table(
        "content_publications",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("org_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("resource_type", sa.String(length=40), nullable=False),
        sa.Column("resource_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("revision", sa.Integer(), nullable=False),
        sa.Column("state", sa.String(length=20), nullable=False, server_default="draft"),
        sa.Column("created_by", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.CheckConstraint("revision >= 1", name="ck_content_publications_revision"),
        sa.CheckConstraint(
            "state IN ('draft', 'approved', 'published', 'archived')",
            name="ck_content_publications_state",
        ),
        sa.ForeignKeyConstraint(["org_id"], ["identity_organizations.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["created_by"], ["identity_subjects.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("resource_type", "resource_id", "revision", name="uq_publication_rev"),
    )

    op.alter_column(
        "content_fragments", "course_id", existing_type=postgresql.UUID(), nullable=True
    )
    op.add_column(
        "content_fragments",
        sa.Column("edition_id", postgresql.UUID(as_uuid=True), nullable=True),
    )
    op.add_column(
        "content_fragments",
        sa.Column("source_id", postgresql.UUID(as_uuid=True), nullable=True),
    )
    op.add_column(
        "content_fragments",
        sa.Column("source_version", sa.Integer(), nullable=False, server_default="1"),
    )
    op.add_column(
        "content_fragments",
        sa.Column("quality_state", sa.String(length=24), nullable=False, server_default="draft"),
    )
    op.create_foreign_key(
        "fk_content_fragments_org_edition",
        "content_fragments",
        "content_editions",
        ["org_id", "edition_id"],
        ["org_id", "id"],
        ondelete="CASCADE",
    )
    op.create_foreign_key(
        "fk_content_fragments_org_source",
        "content_fragments",
        "content_import_sources",
        ["org_id", "source_id"],
        ["org_id", "id"],
        ondelete="CASCADE",
    )
    op.create_check_constraint(
        "ck_content_fragments_source_version", "content_fragments", "source_version >= 1"
    )
    op.create_check_constraint(
        "ck_content_fragments_quality_state",
        "content_fragments",
        "quality_state IN ('draft', 'needs_review', 'approved', 'published', 'rejected')",
    )
    op.create_check_constraint(
        "ck_content_fragments_has_parent",
        "content_fragments",
        "course_id IS NOT NULL OR (edition_id IS NOT NULL AND source_id IS NOT NULL)",
    )
    op.create_unique_constraint(
        "uq_content_fragments_source_version_hash",
        "content_fragments",
        ["edition_id", "source_id", "source_version", "content_hash"],
    )
    op.create_index(
        "ix_content_fragments_edition_quality",
        "content_fragments",
        ["org_id", "edition_id", "quality_state"],
    )

    op.create_table(
        "operations_jobs",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("org_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("owner_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("job_type", sa.String(length=40), nullable=False),
        sa.Column("resource_kind", sa.String(length=24), nullable=False),
        sa.Column("resource_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("asset_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("idempotency_key", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("request_hash", sa.String(length=64), nullable=False),
        sa.Column("parser_version", sa.String(length=80), nullable=False),
        sa.Column("state", sa.String(length=20), nullable=False, server_default="queued"),
        sa.Column("stage", sa.String(length=40), nullable=False, server_default="queued"),
        sa.Column("attempt_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column(
            "available_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column("lease_owner", sa.String(length=120), nullable=True),
        sa.Column("lease_expires_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("fencing_token", sa.BigInteger(), nullable=False, server_default="0"),
        sa.Column("result_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("error_code", sa.String(length=80), nullable=True),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.CheckConstraint("job_type IN ('content_import')", name="ck_operations_jobs_type"),
        sa.CheckConstraint(
            "resource_kind IN ('book', 'lesson', 'transcript', 'captions')",
            name="ck_operations_jobs_resource_kind",
        ),
        sa.CheckConstraint(
            "state IN ('queued', 'running', 'succeeded', 'failed')",
            name="ck_operations_jobs_state",
        ),
        sa.CheckConstraint("attempt_count >= 0", name="ck_operations_jobs_attempt_count"),
        sa.CheckConstraint("fencing_token >= 0", name="ck_operations_jobs_fencing_token"),
        sa.ForeignKeyConstraint(["org_id"], ["identity_organizations.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["owner_id"], ["identity_subjects.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(
            ["org_id", "asset_id"],
            ["content_assets.org_id", "content_assets.id"],
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "owner_id", "job_type", "idempotency_key", name="uq_operations_jobs_idempotency"
        ),
    )
    op.create_index(
        "ix_operations_jobs_claim",
        "operations_jobs",
        ["state", "available_at", "created_at"],
    )
    op.create_index(
        "ix_operations_jobs_owner_created", "operations_jobs", ["owner_id", "created_at"]
    )


def downgrade() -> None:
    op.drop_index("ix_operations_jobs_owner_created", table_name="operations_jobs")
    op.drop_index("ix_operations_jobs_claim", table_name="operations_jobs")
    op.drop_table("operations_jobs")
    op.drop_index("ix_content_fragments_edition_quality", table_name="content_fragments")
    op.drop_constraint(
        "uq_content_fragments_source_version_hash", "content_fragments", type_="unique"
    )
    op.drop_constraint("ck_content_fragments_has_parent", "content_fragments", type_="check")
    op.drop_constraint("ck_content_fragments_quality_state", "content_fragments", type_="check")
    op.drop_constraint("ck_content_fragments_source_version", "content_fragments", type_="check")
    op.drop_constraint("fk_content_fragments_org_source", "content_fragments", type_="foreignkey")
    op.drop_constraint("fk_content_fragments_org_edition", "content_fragments", type_="foreignkey")
    op.drop_column("content_fragments", "quality_state")
    op.drop_column("content_fragments", "source_version")
    op.drop_column("content_fragments", "source_id")
    op.drop_column("content_fragments", "edition_id")
    op.alter_column(
        "content_fragments", "course_id", existing_type=postgresql.UUID(), nullable=False
    )
    op.drop_table("content_publications")
    op.drop_index("ix_content_import_sources_edition", table_name="content_import_sources")
    op.drop_table("content_import_sources")
    op.drop_index("ix_content_assets_org_created", table_name="content_assets")
    op.drop_table("content_assets")
