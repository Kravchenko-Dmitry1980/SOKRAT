"""Organization-scoped administration for offers and entitlements."""

from __future__ import annotations

import hashlib
import json
from datetime import date, datetime, timedelta
from typing import Annotated, Literal
from uuid import UUID
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, Header, HTTPException, Request, Response
from pydantic import BaseModel, ConfigDict, Field, field_validator
from sqlalchemy import CheckConstraint, DateTime, ForeignKey, String, Uuid, select
from sqlalchemy.orm import Mapped, Session, mapped_column

from ...config import BUDGET_PROJECT_ID
from ..costs.models import BudgetPeriod
from ..identity.models import IdentityBase, Membership, Subject
from ..identity.router import get_db, get_subject
from ..identity.service import user_roles
from .models import AccessOffer, ActivationCode, AuditEvent, Entitlement
from .service import (
    RESOURCE_CAPABILITIES,
    _validate_offer,
    _write_audit,
    code_digest,
    issue_activation_code,
    revoke_entitlement,
    snapshot_offer,
    utc_now,
)

router = APIRouter(prefix="/api/v1")


class AccessAdminRequest(IdentityBase):
    __tablename__ = "access_admin_requests"
    __table_args__ = (
        CheckConstraint(
            "operation IN ('entitlement_grant', 'activation_code')",
            name="ck_access_admin_requests_operation",
        ),
        CheckConstraint("request_hash ~ '^[0-9a-f]{64}$'", name="ck_access_admin_request_hash"),
    )

    actor_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("identity_subjects.id", ondelete="CASCADE"), primary_key=True
    )
    operation: Mapped[str] = mapped_column(String(32), primary_key=True)
    idempotency_key: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True)
    request_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    resource_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default="now()"
    )


class OfferView(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    id: UUID
    title: str
    version: int = Field(ge=1)
    resource_type: Literal["book", "course"]
    resource_id: UUID
    edition_id: UUID | None
    capabilities: list[str]
    access_duration_days: int | None
    terms_text: str
    is_active: bool


class OfferList(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    items: list[OfferView]


class OfferUpdateInput(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    title: str = Field(min_length=1, max_length=200)
    capabilities: list[str] = Field(min_length=1, max_length=6)
    access_duration_days: int | None = Field(default=None, ge=1, le=3650)
    terms_text: str = Field(max_length=2000)
    is_active: bool
    expected_version: int = Field(ge=1)

    @field_validator("title", "terms_text")
    @classmethod
    def trim_text(cls, value: str) -> str:
        return value.strip()


class AdminGrantInput(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    subject_id: UUID
    offer_id: UUID
    expires_at: datetime | None = None


class EntitlementAdminView(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    id: UUID
    subject_id: UUID
    resource_type: Literal["book", "course"]
    resource_id: UUID
    capabilities: list[str]
    expires_at: datetime | None
    version: int


class ActivationCodeInput(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    offer_id: UUID
    expires_at: datetime | None = None


class ActivationCodeView(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    id: UUID
    code: str | None
    expires_at: datetime | None


class RevokeInput(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    reason: str = Field(min_length=1, max_length=500)

    @field_validator("reason")
    @classmethod
    def trim_reason(cls, value: str) -> str:
        return value.strip()


class UsageView(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    period_start: date
    spent_kop: int
    held_kop: int
    eval_spent_kop: int
    eval_held_kop: int


class AuditView(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    id: UUID
    actor_id: UUID | None
    event_type: str
    resource_type: str
    resource_id: UUID
    aggregate_version: int
    result: str
    occurred_at: datetime


class AuditList(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    items: list[AuditView]


def _admin_org(db: Session, subject: Subject) -> UUID:
    if "admin" not in user_roles(subject):
        raise HTTPException(status_code=403, detail="Действие доступно только администратору.")
    org_ids = sorted(
        set(
            db.scalars(
                select(Membership.org_id).where(
                    Membership.subject_id == subject.id,
                    Membership.role == "admin",
                )
            ).all()
        ),
        key=str,
    )
    if not org_ids:
        raise HTTPException(status_code=403, detail="Нет административных прав в организации.")
    if len(org_ids) != 1:
        raise HTTPException(status_code=409, detail="Выберите единственную рабочую организацию.")
    return org_ids[0]


def _view_offer(offer: AccessOffer) -> OfferView:
    return OfferView(
        id=offer.id,
        title=offer.title,
        version=offer.version,
        resource_type=offer.resource_type,
        resource_id=offer.resource_id,
        edition_id=offer.edition_id,
        capabilities=list(offer.capabilities),
        access_duration_days=offer.access_duration_days,
        terms_text=offer.terms_text,
        is_active=offer.is_active,
    )


def _canonical_hash(payload: BaseModel) -> str:
    raw = json.dumps(payload.model_dump(mode="json"), sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def _prior_request(
    db: Session, subject: Subject, operation: str, key: UUID, request_hash: str
) -> AccessAdminRequest | None:
    row = db.get(AccessAdminRequest, (subject.id, operation, key))
    if row is not None and row.request_hash != request_hash:
        raise HTTPException(status_code=409, detail="Ключ идемпотентности уже использован.")
    return row


def _offer_for_org(db: Session, offer_id: UUID, org_id: UUID) -> AccessOffer:
    offer = db.scalar(
        select(AccessOffer).where(AccessOffer.id == offer_id, AccessOffer.org_id == org_id)
    )
    if offer is None:
        raise HTTPException(status_code=404, detail="Предложение не найдено.")
    return offer


@router.get("/admin/offers", response_model=OfferList, tags=["admin"])
def list_offers(
    response: Response,
    subject: Annotated[Subject, Depends(get_subject)],
    db: Annotated[Session, Depends(get_db)],
) -> OfferList:
    org_id = _admin_org(db, subject)
    offers = db.scalars(
        select(AccessOffer)
        .where(AccessOffer.org_id == org_id)
        .order_by(AccessOffer.title, AccessOffer.id)
    ).all()
    response.headers["Cache-Control"] = "private, no-store"
    return OfferList(items=[_view_offer(item) for item in offers])


@router.patch("/admin/offers/{id}", response_model=OfferView, tags=["admin"])
def update_offer(
    id: UUID,
    dto: OfferUpdateInput,
    response: Response,
    subject: Annotated[Subject, Depends(get_subject)],
    db: Annotated[Session, Depends(get_db)],
) -> OfferView:
    org_id = _admin_org(db, subject)
    offer = db.scalar(
        select(AccessOffer)
        .where(AccessOffer.id == id, AccessOffer.org_id == org_id)
        .with_for_update()
    )
    if offer is None:
        raise HTTPException(status_code=404, detail="Предложение не найдено.")
    if dto.expected_version != offer.version:
        raise HTTPException(status_code=409, detail="Версия предложения изменилась.")
    if not dto.title or not set(dto.capabilities) <= RESOURCE_CAPABILITIES[offer.resource_type]:
        raise HTTPException(status_code=422, detail="Параметры предложения не разрешены.")
    offer.title = dto.title
    offer.capabilities = dto.capabilities
    offer.access_duration_days = dto.access_duration_days
    offer.terms_text = dto.terms_text
    offer.is_active = dto.is_active
    offer.version += 1
    _write_audit(
        db,
        org_id=org_id,
        actor_id=subject.id,
        event_type="AccessOfferUpdated",
        resource_type="offer",
        resource_id=offer.id,
        aggregate_version=offer.version,
        metadata={"offer_version": offer.version},
    )
    db.flush()
    result = _view_offer(offer)
    db.commit()
    response.headers["Cache-Control"] = "private, no-store"
    return result


@router.post(
    "/admin/entitlements", response_model=EntitlementAdminView, status_code=201, tags=["admin"]
)
def grant_entitlement(
    dto: AdminGrantInput,
    request: Request,
    response: Response,
    subject: Annotated[Subject, Depends(get_subject)],
    db: Annotated[Session, Depends(get_db)],
    idempotency_key: Annotated[UUID, Header(alias="Idempotency-Key")],
) -> EntitlementAdminView:
    org_id = _admin_org(db, subject)
    request_hash = _canonical_hash(dto)
    prior = _prior_request(db, subject, "entitlement_grant", idempotency_key, request_hash)
    if prior is not None:
        row = db.get(Entitlement, prior.resource_id)
        if row is None or row.org_id != org_id:
            raise HTTPException(status_code=409, detail="Результат запроса больше недоступен.")
        return EntitlementAdminView(
            id=row.id,
            subject_id=row.subject_id,
            resource_type=row.resource_type,
            resource_id=row.resource_id,
            capabilities=list(row.capabilities),
            expires_at=row.expires_at,
            version=row.version,
        )
    offer = _offer_for_org(db, dto.offer_id, org_id)
    try:
        _validate_offer(db, offer)
    except ValueError as error:
        raise HTTPException(status_code=409, detail="Предложение нельзя выдать.") from error
    reader = db.scalar(
        select(Subject)
        .join(Membership, Membership.subject_id == Subject.id)
        .where(
            Subject.id == dto.subject_id,
            Subject.is_active.is_(True),
            Membership.org_id == org_id,
            Membership.role == "reader",
        )
    )
    if reader is None:
        raise HTTPException(status_code=404, detail="Читатель не найден.")
    now = utc_now()
    max_expiry = (
        now + timedelta(days=offer.access_duration_days)
        if offer.access_duration_days is not None
        else None
    )
    expires_at = dto.expires_at or max_expiry
    if expires_at is not None and (expires_at.tzinfo is None or expires_at <= now):
        raise HTTPException(status_code=422, detail="Срок действия должен быть в будущем.")
    if max_expiry is not None and expires_at is not None and expires_at > max_expiry:
        raise HTTPException(status_code=422, detail="Срок превышает длительность предложения.")
    snapshot = snapshot_offer(offer)
    entitlement = Entitlement(
        org_id=org_id,
        subject_id=reader.id,
        resource_type=offer.resource_type,
        resource_id=offer.resource_id,
        edition_id=offer.edition_id,
        capabilities=sorted(offer.capabilities),
        offer_snapshot=snapshot,
        version_policy=str(snapshot["version_policy"]),
        expires_at=expires_at,
        version=1,
    )
    db.add(entitlement)
    db.flush()
    db.add(
        AccessAdminRequest(
            actor_id=subject.id,
            operation="entitlement_grant",
            idempotency_key=idempotency_key,
            request_hash=request_hash,
            resource_id=entitlement.id,
        )
    )
    _write_audit(
        db,
        org_id=org_id,
        actor_id=subject.id,
        event_type="EntitlementGranted",
        resource_type=offer.resource_type,
        resource_id=offer.resource_id,
        aggregate_version=entitlement.version,
        metadata={"entitlement_id": str(entitlement.id), "offer_version": offer.version},
    )
    result = EntitlementAdminView(
        id=entitlement.id,
        subject_id=entitlement.subject_id,
        resource_type=entitlement.resource_type,
        resource_id=entitlement.resource_id,
        capabilities=list(entitlement.capabilities),
        expires_at=entitlement.expires_at,
        version=entitlement.version,
    )
    db.commit()
    response.headers["Cache-Control"] = "private, no-store"
    return result


@router.post(
    "/admin/activation-codes",
    response_model=ActivationCodeView,
    status_code=201,
    tags=["admin"],
)
def create_activation_code(
    dto: ActivationCodeInput,
    request: Request,
    response: Response,
    subject: Annotated[Subject, Depends(get_subject)],
    db: Annotated[Session, Depends(get_db)],
    idempotency_key: Annotated[UUID, Header(alias="Idempotency-Key")],
) -> ActivationCodeView:
    org_id = _admin_org(db, subject)
    request_hash = _canonical_hash(dto)
    prior = _prior_request(db, subject, "activation_code", idempotency_key, request_hash)
    if prior is not None:
        row = db.get(ActivationCode, prior.resource_id)
        if row is None:
            raise HTTPException(status_code=409, detail="Результат запроса больше недоступен.")
        return ActivationCodeView(id=row.id, code=None, expires_at=row.expires_at)
    offer = _offer_for_org(db, dto.offer_id, org_id)
    if dto.expires_at is not None and (
        dto.expires_at.tzinfo is None
        or not utc_now() < dto.expires_at <= utc_now() + timedelta(days=365)
    ):
        raise HTTPException(status_code=422, detail="Срок действия кода выходит за лимит.")
    try:
        settings = request.app.state.settings
        raw_code = issue_activation_code(
            db, settings, offer, created_by=subject.id, expires_at=dto.expires_at
        )
        row = db.scalar(
            select(ActivationCode).where(
                ActivationCode.code_hmac == code_digest(settings, raw_code)
            )
        )
    except ValueError as error:
        raise HTTPException(status_code=409, detail="Предложение нельзя активировать.") from error
    if row is None:
        raise HTTPException(status_code=503, detail="Код активации не удалось сохранить.")
    db.add(
        AccessAdminRequest(
            actor_id=subject.id,
            operation="activation_code",
            idempotency_key=idempotency_key,
            request_hash=request_hash,
            resource_id=row.id,
        )
    )
    db.commit()
    response.headers["Cache-Control"] = "private, no-store"
    return ActivationCodeView(id=row.id, code=raw_code, expires_at=row.expires_at)


@router.post(
    "/admin/entitlements/{id}/revoke",
    response_model=EntitlementAdminView,
    tags=["admin"],
)
def revoke_admin_entitlement(
    id: UUID,
    dto: RevokeInput,
    response: Response,
    subject: Annotated[Subject, Depends(get_subject)],
    db: Annotated[Session, Depends(get_db)],
) -> EntitlementAdminView:
    org_id = _admin_org(db, subject)
    entitlement = db.scalar(
        select(Entitlement).where(Entitlement.id == id, Entitlement.org_id == org_id)
    )
    if entitlement is None:
        raise HTTPException(status_code=404, detail="Право доступа не найдено.")
    try:
        entitlement = revoke_entitlement(db, entitlement.id, dto.reason, actor_id=subject.id)
    except (ValueError, LookupError) as error:
        raise HTTPException(status_code=409, detail="Право доступа не удалось отозвать.") from error
    result = EntitlementAdminView(
        id=entitlement.id,
        subject_id=entitlement.subject_id,
        resource_type=entitlement.resource_type,
        resource_id=entitlement.resource_id,
        capabilities=list(entitlement.capabilities),
        expires_at=entitlement.expires_at,
        version=entitlement.version,
    )
    db.commit()
    response.headers["Cache-Control"] = "private, no-store"
    return result


@router.get("/admin/usage", response_model=UsageView, tags=["admin"])
def get_admin_usage(
    response: Response,
    subject: Annotated[Subject, Depends(get_subject)],
    db: Annotated[Session, Depends(get_db)],
) -> UsageView:
    _admin_org(db, subject)
    local_today = datetime.now(ZoneInfo("Europe/Moscow")).date()
    period_start = local_today.replace(day=1)
    row = db.get(BudgetPeriod, (BUDGET_PROJECT_ID, period_start))
    response.headers["Cache-Control"] = "private, no-store"
    return UsageView(
        period_start=period_start,
        spent_kop=row.spent_kop if row else 0,
        held_kop=row.held_kop if row else 0,
        eval_spent_kop=row.eval_spent_kop if row else 0,
        eval_held_kop=row.eval_held_kop if row else 0,
    )


@router.get("/admin/audit", response_model=AuditList, tags=["admin"])
def get_admin_audit(
    response: Response,
    subject: Annotated[Subject, Depends(get_subject)],
    db: Annotated[Session, Depends(get_db)],
) -> AuditList:
    org_id = _admin_org(db, subject)
    rows = db.scalars(
        select(AuditEvent)
        .where(AuditEvent.org_id == org_id)
        .order_by(AuditEvent.occurred_at.desc(), AuditEvent.id)
        .limit(100)
    ).all()
    response.headers["Cache-Control"] = "private, no-store"
    return AuditList(
        items=[
            AuditView(
                id=row.id,
                actor_id=row.actor_id,
                event_type=row.event_type,
                resource_type=row.resource_type,
                resource_id=row.resource_id,
                aggregate_version=row.aggregate_version,
                result=row.result,
                occurred_at=row.occurred_at,
            )
            for row in rows
        ]
    )
