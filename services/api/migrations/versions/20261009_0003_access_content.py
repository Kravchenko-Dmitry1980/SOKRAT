"""Add scoped memberships, access grants, offers, and protected content metadata."""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "20261009_0003"
down_revision: str | None = "20261009_0002"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "identity_organizations",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True),
        sa.Column("slug", sa.String(length=120), nullable=False),
        sa.Column("name", sa.String(length=200), nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.UniqueConstraint("slug", name="uq_identity_organizations_slug"),
    )
    op.create_table(
        "identity_memberships",
        sa.Column(
            "org_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("identity_organizations.id", ondelete="CASCADE"),
            primary_key=True,
        ),
        sa.Column(
            "subject_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("identity_subjects.id", ondelete="CASCADE"),
            primary_key=True,
        ),
        sa.Column("role", sa.String(length=20), primary_key=True),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.CheckConstraint(
            "role IN ('reader', 'author', 'admin')", name="ck_identity_memberships_role"
        ),
    )
    op.create_index(
        "ix_identity_memberships_subject_org", "identity_memberships", ["subject_id", "org_id"]
    )

    op.create_table(
        "content_books",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True),
        sa.Column(
            "org_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("identity_organizations.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column("slug", sa.String(length=120), nullable=False),
        sa.Column("title", sa.String(length=300), nullable=False),
        sa.Column("description", sa.Text(), nullable=False, server_default=""),
        sa.Column("author_display_name", sa.String(length=200), nullable=False),
        sa.Column("is_published", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.UniqueConstraint("org_id", "id", name="uq_content_books_org_id"),
        sa.UniqueConstraint("slug", name="uq_content_books_slug"),
    )
    op.create_table(
        "content_editions",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True),
        sa.Column("org_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("book_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("title", sa.String(length=300), nullable=False),
        sa.Column("storage_key", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("content_hash", sa.String(length=64), nullable=False),
        sa.Column("page_count", sa.Integer(), nullable=False),
        sa.Column("is_published", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.ForeignKeyConstraint(
            ["org_id", "book_id"],
            ["content_books.org_id", "content_books.id"],
            name="fk_content_editions_org_book",
            ondelete="CASCADE",
        ),
        sa.UniqueConstraint("org_id", "id", name="uq_content_editions_org_id"),
        sa.UniqueConstraint("book_id", "version", name="uq_content_editions_book_version"),
        sa.UniqueConstraint("storage_key", name="uq_content_editions_storage_key"),
        sa.CheckConstraint("version >= 1", name="ck_content_editions_version"),
        sa.CheckConstraint("page_count >= 1", name="ck_content_editions_page_count"),
    )
    op.create_index("ix_content_editions_book_id", "content_editions", ["book_id"])
    op.create_table(
        "content_chapters",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True),
        sa.Column(
            "edition_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("content_editions.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("title", sa.String(length=300), nullable=False),
        sa.Column("first_page_index", sa.Integer(), nullable=False),
        sa.UniqueConstraint(
            "edition_id", "first_page_index", name="uq_content_chapters_edition_page"
        ),
        sa.CheckConstraint("first_page_index >= 0", name="ck_content_chapters_page_index"),
    )
    op.create_index("ix_content_chapters_edition_id", "content_chapters", ["edition_id"])
    op.create_table(
        "content_courses",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True),
        sa.Column(
            "org_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("identity_organizations.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column("title", sa.String(length=300), nullable=False),
        sa.Column("edition_id", sa.Uuid(as_uuid=True), nullable=True),
        sa.Column("is_published", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.ForeignKeyConstraint(
            ["org_id", "edition_id"],
            ["content_editions.org_id", "content_editions.id"],
            name="fk_content_courses_org_edition",
            ondelete="RESTRICT",
        ),
        sa.UniqueConstraint("org_id", "id", name="uq_content_courses_org_id"),
    )
    op.create_index("ix_content_courses_edition_id", "content_courses", ["edition_id"])
    op.create_table(
        "content_fragments",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True),
        sa.Column("org_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("course_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("title", sa.String(length=300), nullable=False),
        sa.Column("locator", sa.JSON(), nullable=False),
        sa.Column("text", sa.Text(), nullable=False),
        sa.Column("content_hash", sa.String(length=64), nullable=False),
        sa.Column("publication_revision", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("is_published", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.ForeignKeyConstraint(
            ["org_id", "course_id"],
            ["content_courses.org_id", "content_courses.id"],
            name="fk_content_fragments_org_course",
            ondelete="CASCADE",
        ),
        sa.UniqueConstraint("org_id", "id", name="uq_content_fragments_org_id"),
    )
    op.create_index("ix_content_fragments_course_id", "content_fragments", ["course_id"])

    op.create_table(
        "access_offers",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True),
        sa.Column(
            "org_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("identity_organizations.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column("title", sa.String(length=200), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("resource_type", sa.String(length=20), nullable=False),
        sa.Column("resource_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("edition_id", sa.Uuid(as_uuid=True), nullable=True),
        sa.Column("capabilities", sa.JSON(), nullable=False),
        sa.Column("access_duration_days", sa.Integer(), nullable=True),
        sa.Column("terms_text", sa.String(length=2000), nullable=False, server_default=""),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.CheckConstraint("version >= 1", name="ck_access_offers_version"),
        sa.CheckConstraint("resource_type IN ('book', 'course')", name="ck_access_offers_resource"),
        sa.CheckConstraint(
            "access_duration_days IS NULL OR access_duration_days BETWEEN 1 AND 3650",
            name="ck_access_offers_duration",
        ),
    )
    op.create_index("ix_access_offers_org_id", "access_offers", ["org_id"])
    op.create_table(
        "access_activation_codes",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True),
        sa.Column(
            "org_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("identity_organizations.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column(
            "offer_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("access_offers.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column("code_hmac", sa.String(length=64), nullable=False),
        sa.Column("offer_snapshot", sa.JSON(), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "consumed_by",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("identity_subjects.id", ondelete="RESTRICT"),
            nullable=True,
        ),
        sa.Column("consumed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_by",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("identity_subjects.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.UniqueConstraint("code_hmac", name="uq_access_activation_codes_code_hmac"),
        sa.CheckConstraint(
            "expires_at IS NULL OR expires_at > created_at", name="ck_access_codes_expiry"
        ),
    )
    op.create_index("ix_access_activation_codes_org_id", "access_activation_codes", ["org_id"])
    op.create_index("ix_access_activation_codes_offer_id", "access_activation_codes", ["offer_id"])
    op.create_index(
        "ix_access_activation_codes_consumed_by", "access_activation_codes", ["consumed_by"]
    )
    op.create_table(
        "access_entitlements",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True),
        sa.Column(
            "org_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("identity_organizations.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column(
            "subject_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("identity_subjects.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("resource_type", sa.String(length=20), nullable=False),
        sa.Column("resource_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("edition_id", sa.Uuid(as_uuid=True), nullable=True),
        sa.Column("capabilities", sa.JSON(), nullable=False),
        sa.Column("offer_snapshot", sa.JSON(), nullable=False),
        sa.Column("version_policy", sa.String(length=20), nullable=False),
        sa.Column(
            "source_code_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("access_activation_codes.id", ondelete="RESTRICT"),
            nullable=True,
        ),
        sa.Column(
            "granted_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("revocation_reason", sa.String(length=500), nullable=True),
        sa.Column("version", sa.Integer(), nullable=False, server_default="1"),
        sa.UniqueConstraint("source_code_id", name="uq_access_entitlements_source_code"),
        sa.CheckConstraint(
            "resource_type IN ('book', 'course')", name="ck_access_entitlements_resource"
        ),
        sa.CheckConstraint("version >= 1", name="ck_access_entitlements_version"),
        sa.CheckConstraint(
            "version_policy IN ('exact_edition', 'current')",
            name="ck_access_entitlements_version_policy",
        ),
    )
    op.create_index(
        "ix_access_entitlements_subject_resource",
        "access_entitlements",
        ["subject_id", "resource_type", "resource_id"],
    )
    op.create_index("ix_access_entitlements_org_id", "access_entitlements", ["org_id"])
    op.create_table(
        "access_redemptions",
        sa.Column(
            "subject_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("identity_subjects.id", ondelete="CASCADE"),
            primary_key=True,
        ),
        sa.Column("idempotency_key", sa.Uuid(as_uuid=True), primary_key=True),
        sa.Column("request_hash", sa.String(length=64), nullable=False),
        sa.Column(
            "entitlement_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("access_entitlements.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
    )
    op.create_index(
        "ix_access_redemptions_entitlement_id", "access_redemptions", ["entitlement_id"]
    )
    op.create_table(
        "audit_events",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True),
        sa.Column(
            "org_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("identity_organizations.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column(
            "actor_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("identity_subjects.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("event_type", sa.String(length=60), nullable=False),
        sa.Column("resource_type", sa.String(length=40), nullable=False),
        sa.Column("resource_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("aggregate_version", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("result", sa.String(length=20), nullable=False),
        sa.Column("metadata", sa.JSON(), nullable=False),
        sa.Column(
            "occurred_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.CheckConstraint("aggregate_version >= 1", name="ck_audit_events_version"),
        sa.CheckConstraint("result IN ('success', 'denied')", name="ck_audit_events_result"),
    )
    op.create_index("ix_audit_events_org_id", "audit_events", ["org_id"])
    op.create_index("ix_audit_events_occurred_at", "audit_events", ["occurred_at"])


def downgrade() -> None:
    op.drop_index("ix_audit_events_occurred_at", table_name="audit_events")
    op.drop_index("ix_audit_events_org_id", table_name="audit_events")
    op.drop_table("audit_events")
    op.drop_index("ix_access_redemptions_entitlement_id", table_name="access_redemptions")
    op.drop_table("access_redemptions")
    op.drop_index("ix_access_entitlements_org_id", table_name="access_entitlements")
    op.drop_index("ix_access_entitlements_subject_resource", table_name="access_entitlements")
    op.drop_table("access_entitlements")
    op.drop_index("ix_access_activation_codes_consumed_by", table_name="access_activation_codes")
    op.drop_index("ix_access_activation_codes_offer_id", table_name="access_activation_codes")
    op.drop_index("ix_access_activation_codes_org_id", table_name="access_activation_codes")
    op.drop_table("access_activation_codes")
    op.drop_index("ix_access_offers_org_id", table_name="access_offers")
    op.drop_table("access_offers")
    op.drop_index("ix_content_fragments_course_id", table_name="content_fragments")
    op.drop_table("content_fragments")
    op.drop_index("ix_content_courses_edition_id", table_name="content_courses")
    op.drop_table("content_courses")
    op.drop_index("ix_content_chapters_edition_id", table_name="content_chapters")
    op.drop_table("content_chapters")
    op.drop_index("ix_content_editions_book_id", table_name="content_editions")
    op.drop_table("content_editions")
    op.drop_table("content_books")
    op.drop_index("ix_identity_memberships_subject_org", table_name="identity_memberships")
    op.drop_table("identity_memberships")
    op.drop_table("identity_organizations")
