"""Offer snapshots, activation codes, entitlements, and redemption idempotency."""

from __future__ import annotations

from datetime import datetime
from typing import Any
from uuid import UUID, uuid4

from sqlalchemy import (
    JSON,
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Integer,
    String,
    Uuid,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column

from ..identity.models import IdentityBase

AccessBase = IdentityBase


class AccessOffer(AccessBase):
    __tablename__ = "access_offers"
    __table_args__ = (
        CheckConstraint("version >= 1", name="ck_access_offers_version"),
        CheckConstraint("resource_type IN ('book', 'course')", name="ck_access_offers_resource"),
        CheckConstraint(
            "access_duration_days IS NULL OR access_duration_days BETWEEN 1 AND 3650",
            name="ck_access_offers_duration",
        ),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    org_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("identity_organizations.id", ondelete="RESTRICT"), index=True
    )
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    resource_type: Mapped[str] = mapped_column(String(20), nullable=False)
    resource_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    edition_id: Mapped[UUID | None] = mapped_column(Uuid(as_uuid=True))
    capabilities: Mapped[list[str]] = mapped_column(JSON, nullable=False)
    access_duration_days: Mapped[int | None] = mapped_column(Integer)
    terms_text: Mapped[str] = mapped_column(String(2000), nullable=False, default="")
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class ActivationCode(AccessBase):
    __tablename__ = "access_activation_codes"
    __table_args__ = (
        CheckConstraint(
            "expires_at IS NULL OR expires_at > created_at", name="ck_access_codes_expiry"
        ),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    org_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("identity_organizations.id", ondelete="RESTRICT"), index=True
    )
    offer_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("access_offers.id", ondelete="RESTRICT"), nullable=False
    )
    code_hmac: Mapped[str] = mapped_column(String(64), nullable=False, unique=True)
    offer_snapshot: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False)
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    consumed_by: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("identity_subjects.id", ondelete="RESTRICT")
    )
    consumed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_by: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("identity_subjects.id", ondelete="SET NULL")
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class Entitlement(AccessBase):
    __tablename__ = "access_entitlements"
    __table_args__ = (
        CheckConstraint(
            "resource_type IN ('book', 'course')", name="ck_access_entitlements_resource"
        ),
        CheckConstraint("version >= 1", name="ck_access_entitlements_version"),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    org_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("identity_organizations.id", ondelete="RESTRICT"), index=True
    )
    subject_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("identity_subjects.id", ondelete="CASCADE"), index=True
    )
    resource_type: Mapped[str] = mapped_column(String(20), nullable=False)
    resource_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    edition_id: Mapped[UUID | None] = mapped_column(Uuid(as_uuid=True))
    capabilities: Mapped[list[str]] = mapped_column(JSON, nullable=False)
    offer_snapshot: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False)
    version_policy: Mapped[str] = mapped_column(String(20), nullable=False, default="exact_edition")
    source_code_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("access_activation_codes.id", ondelete="RESTRICT"),
        unique=True,
    )
    granted_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    revocation_reason: Mapped[str | None] = mapped_column(String(500))
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)


class AccessRedemption(AccessBase):
    __tablename__ = "access_redemptions"

    subject_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("identity_subjects.id", ondelete="CASCADE"), primary_key=True
    )
    idempotency_key: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True)
    request_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    entitlement_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("access_entitlements.id", ondelete="RESTRICT"),
        nullable=False,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class AuditEvent(AccessBase):
    __tablename__ = "audit_events"
    __table_args__ = (
        CheckConstraint("aggregate_version >= 1", name="ck_audit_events_version"),
        CheckConstraint("result IN ('success', 'denied')", name="ck_audit_events_result"),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    org_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("identity_organizations.id", ondelete="RESTRICT"), index=True
    )
    actor_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("identity_subjects.id", ondelete="SET NULL")
    )
    event_type: Mapped[str] = mapped_column(String(60), nullable=False)
    resource_type: Mapped[str] = mapped_column(String(40), nullable=False)
    resource_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    aggregate_version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    result: Mapped[str] = mapped_column(String(20), nullable=False)
    metadata_json: Mapped[dict[str, Any]] = mapped_column("metadata", JSON, nullable=False)
    occurred_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
