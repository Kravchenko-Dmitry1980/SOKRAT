"""Transactional activation and action-specific authorization services."""

from __future__ import annotations

import hashlib
import hmac
import secrets
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Literal
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from ...config import Settings
from ..content.models import Book, BookEdition, Course
from ..identity.models import Membership, Organization, Subject
from .models import AccessOffer, AccessRedemption, ActivationCode, AuditEvent, Entitlement

Capability = Literal[
    "book.read",
    "book.download",
    "media.read",
    "corpus.read",
    "assistant.use",
    "lesson.read",
]
RESOURCE_CAPABILITIES: dict[str, set[str]] = {
    "book": {"book.read", "book.download"},
    "course": {"media.read", "corpus.read", "assistant.use", "lesson.read"},
}


class AccessConfigurationError(RuntimeError):
    """A protected access operation lacks its server-only pepper."""


class AccessCodeInvalid(ValueError):
    """A code is unknown, expired, revoked, or owned by another subject."""


class AccessConflict(ValueError):
    """An idempotency key was reused for a different activation request."""


class AccessDenied(PermissionError):
    """The subject lacks the requested organization or action grant."""


class ResourceNotFound(LookupError):
    """The resource is unknown or intentionally hidden from this subject."""


@dataclass(frozen=True)
class AccessScope:
    subject_id: UUID
    org_id: UUID
    resource_type: str
    resource_id: UUID
    edition_id: UUID | None
    entitlement_id: UUID
    entitlement_version: int
    capabilities: frozenset[str]


def utc_now() -> datetime:
    return datetime.now(UTC)


def _pepper(settings: Settings) -> bytes:
    if settings.token_pepper is None:
        raise AccessConfigurationError("Activation security configuration is unavailable.")
    value = settings.token_pepper.get_secret_value().strip()
    if len(value) < 32:
        raise AccessConfigurationError("Activation security configuration is unavailable.")
    return value.encode("utf-8")


def code_digest(settings: Settings, raw_code: str) -> str:
    return hmac.new(_pepper(settings), raw_code.encode("utf-8"), hashlib.sha256).hexdigest()


def snapshot_offer(offer: AccessOffer) -> dict[str, object]:
    return {
        "offer_id": str(offer.id),
        "offer_version": offer.version,
        "title": offer.title,
        "resource_type": offer.resource_type,
        "resource_id": str(offer.resource_id),
        "edition_id": str(offer.edition_id) if offer.edition_id else None,
        "capabilities": sorted(offer.capabilities),
        "access_duration_days": offer.access_duration_days,
        "terms_text": offer.terms_text,
        "version_policy": "exact_edition" if offer.edition_id else "current",
    }


def _write_audit(
    db: Session,
    *,
    org_id: UUID,
    actor_id: UUID | None,
    event_type: str,
    resource_type: str,
    resource_id: UUID,
    aggregate_version: int,
    metadata: dict[str, object],
) -> None:
    db.add(
        AuditEvent(
            id=UUID(bytes=secrets.token_bytes(16), version=4),
            org_id=org_id,
            actor_id=actor_id,
            event_type=event_type,
            resource_type=resource_type,
            resource_id=resource_id,
            aggregate_version=aggregate_version,
            result="success",
            metadata_json=metadata,
        )
    )


def _validate_offer(db: Session, offer: AccessOffer) -> None:
    if not offer.is_active:
        raise ValueError("Offer is not active.")
    allowed = RESOURCE_CAPABILITIES.get(offer.resource_type)
    if not allowed or not offer.capabilities or not set(offer.capabilities) <= allowed:
        raise ValueError("Offer capabilities do not match its resource type.")
    organization = db.get(Organization, offer.org_id)
    if organization is None:
        raise ValueError("Offer organization is unavailable.")
    if offer.resource_type == "book":
        book = db.scalar(
            select(Book).where(
                Book.id == offer.resource_id,
                Book.org_id == offer.org_id,
                Book.is_published.is_(True),
            )
        )
        edition = db.scalar(
            select(BookEdition).where(
                BookEdition.id == offer.edition_id,
                BookEdition.book_id == offer.resource_id,
                BookEdition.org_id == offer.org_id,
                BookEdition.is_published.is_(True),
            )
        )
        if book is None or edition is None or "book.read" not in offer.capabilities:
            raise ValueError("Book offers require a published exact edition and book.read.")
    elif offer.edition_id is not None:
        raise ValueError("Course offers do not pin a PDF edition.")
    else:
        course = db.scalar(
            select(Course).where(
                Course.id == offer.resource_id,
                Course.org_id == offer.org_id,
                Course.is_published.is_(True),
            )
        )
        if course is None:
            raise ValueError("Course offer requires a published course.")


def issue_activation_code(
    db: Session,
    settings: Settings,
    offer: AccessOffer,
    *,
    created_by: UUID | None,
    expires_at: datetime | None = None,
) -> str:
    """Persist a single-use HMAC and return its raw value once to the caller."""
    _validate_offer(db, offer)
    raw_code = f"SKR-{secrets.token_urlsafe(24)}"
    row = ActivationCode(
        id=UUID(bytes=secrets.token_bytes(16), version=4),
        org_id=offer.org_id,
        offer_id=offer.id,
        code_hmac=code_digest(settings, raw_code),
        offer_snapshot=snapshot_offer(offer),
        expires_at=expires_at,
        created_by=created_by,
    )
    db.add(row)
    _write_audit(
        db,
        org_id=offer.org_id,
        actor_id=created_by,
        event_type="ActivationCodeIssued",
        resource_type="activation_code",
        resource_id=row.id,
        aggregate_version=1,
        metadata={"offer_id": str(offer.id), "offer_version": offer.version},
    )
    db.flush()
    return raw_code


def _snapshot_value(snapshot: dict[str, object], key: str) -> str:
    value = snapshot.get(key)
    if not isinstance(value, str):
        raise AccessCodeInvalid("Activation code is invalid.")
    return value


def _apply_snapshot(
    db: Session,
    subject: Subject,
    code: ActivationCode,
    now: datetime,
) -> Entitlement:
    snapshot = code.offer_snapshot
    resource_type = _snapshot_value(snapshot, "resource_type")
    resource_id = UUID(_snapshot_value(snapshot, "resource_id"))
    edition_value = snapshot.get("edition_id")
    edition_id = UUID(edition_value) if isinstance(edition_value, str) else None
    capabilities_value = snapshot.get("capabilities")
    if (
        resource_type not in RESOURCE_CAPABILITIES
        or not isinstance(capabilities_value, list)
        or not capabilities_value
        or not all(isinstance(capability, str) for capability in capabilities_value)
        or not set(capabilities_value) <= RESOURCE_CAPABILITIES[resource_type]
    ):
        raise AccessCodeInvalid("Activation code is invalid.")
    duration = snapshot.get("access_duration_days")
    if duration is not None and (not isinstance(duration, int) or duration < 1 or duration > 3650):
        raise AccessCodeInvalid("Activation code is invalid.")
    if resource_type == "book" and (edition_id is None or "book.read" not in capabilities_value):
        raise AccessCodeInvalid("Activation code is invalid.")
    if resource_type == "book":
        resource_exists = db.scalar(
            select(Book.id)
            .join(BookEdition, BookEdition.book_id == Book.id)
            .where(
                Book.id == resource_id,
                Book.org_id == code.org_id,
                Book.is_published.is_(True),
                BookEdition.id == edition_id,
                BookEdition.org_id == code.org_id,
                BookEdition.is_published.is_(True),
            )
        )
        if resource_exists is None:
            raise AccessCodeInvalid("Activation code is invalid.")
    elif (
        edition_id is not None
        or db.scalar(
            select(Course.id).where(
                Course.id == resource_id,
                Course.org_id == code.org_id,
                Course.is_published.is_(True),
            )
        )
        is None
    ):
        raise AccessCodeInvalid("Activation code is invalid.")
    version_policy = snapshot.get("version_policy")
    if version_policy not in {"exact_edition", "current"}:
        raise AccessCodeInvalid("Activation code is invalid.")
    if resource_type == "book" and version_policy != "exact_edition":
        raise AccessCodeInvalid("Activation code is invalid.")

    entitlement = Entitlement(
        id=UUID(bytes=secrets.token_bytes(16), version=4),
        org_id=code.org_id,
        subject_id=subject.id,
        resource_type=resource_type,
        resource_id=resource_id,
        edition_id=edition_id,
        capabilities=sorted(set(capabilities_value)),
        offer_snapshot=snapshot,
        version_policy=version_policy,
        source_code_id=code.id,
        granted_at=now,
        expires_at=(now + timedelta(days=duration)) if duration is not None else None,
        version=1,
    )
    db.add(entitlement)
    db.flush()
    return entitlement


def _reader_membership(db: Session, subject_id: UUID, org_id: UUID) -> None:
    membership = db.get(Membership, (org_id, subject_id, "reader"))
    if membership is None:
        db.add(Membership(org_id=org_id, subject_id=subject_id, role="reader"))


def redeem_code(
    db: Session, settings: Settings, subject: Subject, raw_code: str, key: UUID
) -> Entitlement:
    if not subject.is_active:
        raise AccessCodeInvalid("Activation code is invalid.")
    now = utc_now()
    subject_row = db.scalar(select(Subject).where(Subject.id == subject.id).with_for_update())
    if subject_row is None or not subject_row.is_active:
        raise AccessCodeInvalid("Activation code is invalid.")

    digest = code_digest(settings, raw_code)
    request_hash = hashlib.sha256(digest.encode("ascii")).hexdigest()
    previous = db.get(AccessRedemption, (subject.id, key))
    if previous is not None:
        if not hmac.compare_digest(previous.request_hash, request_hash):
            raise AccessConflict("Idempotency key was already used for another activation.")
        entitlement = db.get(Entitlement, previous.entitlement_id)
        if entitlement is None:
            raise AccessCodeInvalid("Activation code is invalid.")
        return entitlement

    code = db.scalar(
        select(ActivationCode).where(ActivationCode.code_hmac == digest).with_for_update()
    )
    if code is None or not hmac.compare_digest(code.code_hmac, digest):
        raise AccessCodeInvalid("Activation code is invalid.")
    if code.revoked_at is not None or (code.expires_at is not None and code.expires_at <= now):
        raise AccessCodeInvalid("Activation code is invalid.")

    if code.consumed_at is not None:
        if code.consumed_by != subject.id:
            raise AccessCodeInvalid("Activation code is invalid.")
        entitlement = db.scalar(select(Entitlement).where(Entitlement.source_code_id == code.id))
        if entitlement is None:
            raise AccessCodeInvalid("Activation code is invalid.")
    else:
        if not subject_row.is_active:
            raise AccessCodeInvalid("Activation code is invalid.")
        entitlement = _apply_snapshot(db, subject_row, code, now)
        code.consumed_by = subject_row.id
        code.consumed_at = now
        _reader_membership(db, subject_row.id, code.org_id)
        _write_audit(
            db,
            org_id=code.org_id,
            actor_id=subject_row.id,
            event_type="CodeRedeemed",
            resource_type="activation_code",
            resource_id=code.id,
            aggregate_version=1,
            metadata={"offer_version": code.offer_snapshot.get("offer_version", 1)},
        )
        _write_audit(
            db,
            org_id=code.org_id,
            actor_id=subject_row.id,
            event_type="EntitlementGranted",
            resource_type=entitlement.resource_type,
            resource_id=entitlement.resource_id,
            aggregate_version=entitlement.version,
            metadata={
                "entitlement_id": str(entitlement.id),
                "capabilities": entitlement.capabilities,
            },
        )

    db.add(
        AccessRedemption(
            subject_id=subject_row.id,
            idempotency_key=key,
            request_hash=request_hash,
            entitlement_id=entitlement.id,
        )
    )
    db.flush()
    return entitlement


def revoke_entitlement(
    db: Session, entitlement_id: UUID, reason: str, *, actor_id: UUID | None = None
) -> Entitlement:
    if not reason.strip() or len(reason) > 500:
        raise ValueError("A bounded revocation reason is required.")
    entitlement = db.scalar(
        select(Entitlement).where(Entitlement.id == entitlement_id).with_for_update()
    )
    if entitlement is None:
        raise ResourceNotFound("Entitlement not found.")
    if entitlement.revoked_at is None:
        entitlement.revoked_at = utc_now()
        entitlement.revocation_reason = reason.strip()
        entitlement.version += 1
        _write_audit(
            db,
            org_id=entitlement.org_id,
            actor_id=actor_id,
            event_type="EntitlementRevoked",
            resource_type=entitlement.resource_type,
            resource_id=entitlement.resource_id,
            aggregate_version=entitlement.version,
            metadata={"entitlement_id": str(entitlement.id), "reason": reason.strip()},
        )
        db.flush()
    return entitlement


def _membership_exists(db: Session, subject_id: UUID, org_id: UUID) -> bool:
    return (
        db.scalar(
            select(Membership.org_id)
            .where(Membership.subject_id == subject_id, Membership.org_id == org_id)
            .limit(1)
        )
        is not None
    )


def _find_entitlement(
    db: Session,
    subject: Subject,
    *,
    org_id: UUID,
    resource_type: str,
    resource_id: UUID,
    action: str,
    edition_id: UUID | None = None,
) -> Entitlement | None:
    now = utc_now()
    statement = select(Entitlement).where(
        Entitlement.subject_id == subject.id,
        Entitlement.org_id == org_id,
        Entitlement.resource_type == resource_type,
        Entitlement.resource_id == resource_id,
        Entitlement.revoked_at.is_(None),
        (Entitlement.expires_at.is_(None) | (Entitlement.expires_at > now)),
    )
    if edition_id is not None:
        statement = statement.where(
            (Entitlement.version_policy == "current") | (Entitlement.edition_id == edition_id)
        )
    rows = db.scalars(statement).all()
    return next((grant for grant in rows if action in grant.capabilities), None)


def authorize_edition(
    db: Session,
    subject: Subject,
    edition_id: UUID,
    action: Literal["book.read", "book.download"],
) -> tuple[Book, BookEdition, AccessScope]:
    edition = db.scalar(
        select(BookEdition).where(
            BookEdition.id == edition_id,
            BookEdition.is_published.is_(True),
        )
    )
    if edition is None:
        raise ResourceNotFound("Resource not found.")
    book = db.scalar(
        select(Book).where(
            Book.id == edition.book_id,
            Book.org_id == edition.org_id,
            Book.is_published.is_(True),
        )
    )
    if book is None or not _membership_exists(db, subject.id, edition.org_id):
        raise ResourceNotFound("Resource not found.")
    entitlement = _find_entitlement(
        db,
        subject,
        org_id=edition.org_id,
        resource_type="book",
        resource_id=book.id,
        action=action,
        edition_id=edition.id,
    )
    if entitlement is None:
        raise ResourceNotFound("Resource not found.")
    return (
        book,
        edition,
        AccessScope(
            subject_id=subject.id,
            org_id=edition.org_id,
            resource_type="book",
            resource_id=book.id,
            edition_id=edition.id,
            entitlement_id=entitlement.id,
            entitlement_version=entitlement.version,
            capabilities=frozenset(entitlement.capabilities),
        ),
    )


def authorize_course(
    db: Session,
    subject: Subject,
    course_id: UUID,
    action: Literal["media.read", "corpus.read", "assistant.use", "lesson.read"],
) -> tuple[Course, AccessScope]:
    course = db.scalar(select(Course).where(Course.id == course_id, Course.is_published.is_(True)))
    if course is None or not _membership_exists(db, subject.id, course.org_id):
        raise ResourceNotFound("Resource not found.")
    entitlement = _find_entitlement(
        db,
        subject,
        org_id=course.org_id,
        resource_type="course",
        resource_id=course.id,
        action=action,
        edition_id=course.edition_id,
    )
    if entitlement is None:
        raise ResourceNotFound("Resource not found.")
    return course, AccessScope(
        subject_id=subject.id,
        org_id=course.org_id,
        resource_type="course",
        resource_id=course.id,
        edition_id=course.edition_id,
        entitlement_id=entitlement.id,
        entitlement_version=entitlement.version,
        capabilities=frozenset(entitlement.capabilities),
    )
