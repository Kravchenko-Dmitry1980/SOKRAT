"""Author-scoped private asset intake and book import enqueueing."""

from __future__ import annotations

from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..identity.models import Membership, Subject
from ..identity.service import user_roles
from ..operations.jobs import canonical_request_hash, enqueue_import
from ..operations.models import OperationJob
from .importer import PARSER_VERSION
from .models import BookEdition, ContentAsset, Course, Publication


def current_published_revision(db: Session, course: Course) -> int | None:
    return db.scalar(
        select(func.max(Publication.revision)).where(
            Publication.org_id == course.org_id,
            Publication.resource_type == "course",
            Publication.resource_id == course.id,
            Publication.state == "published",
        )
    )


class AuthorAccessDenied(PermissionError):
    """The subject has no single eligible author organization."""


class AuthorOrganizationAmbiguous(AuthorAccessDenied):
    """The current API contract has no organization selector for this subject."""


class ImportTargetNotFound(LookupError):
    """The target or source is unavailable in the caller's organization."""


class ImportTargetConflict(ValueError):
    """The target is already published or the asset is no longer importable."""


def author_organization(db: Session, subject: Subject) -> UUID:
    roles = set(user_roles(subject))
    memberships = db.scalars(
        select(Membership).where(
            Membership.subject_id == subject.id,
            Membership.role.in_(("author", "admin")),
        )
    ).all()
    organization_ids = sorted(
        {membership.org_id for membership in memberships if membership.role in roles}, key=str
    )
    if not organization_ids:
        raise AuthorAccessDenied
    if len(organization_ids) != 1:
        raise AuthorOrganizationAmbiguous
    return organization_ids[0]


def create_import_job(
    db: Session,
    subject: Subject,
    *,
    asset_id: UUID,
    resource_kind: str,
    resource_id: UUID,
    idempotency_key: UUID,
) -> OperationJob:
    if resource_kind != "book":
        raise ImportTargetNotFound
    org_id = author_organization(db, subject)
    asset = db.scalar(
        select(ContentAsset).where(
            ContentAsset.id == asset_id,
            ContentAsset.org_id == org_id,
            ContentAsset.state == "ready",
        )
    )
    edition = db.scalar(
        select(BookEdition).where(
            BookEdition.id == resource_id,
            BookEdition.org_id == org_id,
        )
    )
    if asset is None or edition is None:
        raise ImportTargetNotFound
    if edition.is_published:
        raise ImportTargetConflict
    request_hash = canonical_request_hash(
        asset_id=asset.id,
        asset_hash=asset.sha256,
        resource_kind=resource_kind,
        resource_id=edition.id,
        parser_version=PARSER_VERSION,
    )
    return enqueue_import(
        db,
        org_id=org_id,
        owner_id=subject.id,
        asset_id=asset.id,
        resource_kind=resource_kind,
        resource_id=edition.id,
        idempotency_key=idempotency_key,
        request_hash=request_hash,
        parser_version=PARSER_VERSION,
    )


def asset_for_org(db: Session, asset_id: UUID, org_id: UUID) -> ContentAsset | None:
    return db.scalar(
        select(ContentAsset).where(ContentAsset.id == asset_id, ContentAsset.org_id == org_id)
    )


def may_read_org_jobs(db: Session, subject: Subject, org_id: UUID) -> bool:
    roles = set(user_roles(subject))
    allowed_roles = roles.intersection({"author", "admin"})
    if not allowed_roles:
        return False
    return (
        db.scalar(
            select(Membership.org_id).where(
                Membership.subject_id == subject.id,
                Membership.org_id == org_id,
                Membership.role.in_(allowed_roles),
            )
        )
        is not None
    )
