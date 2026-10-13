"""HTTP boundary for reader-side activation code redemption."""

from __future__ import annotations

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Header, HTTPException, Request
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session as DatabaseSession

from ...config import Settings
from ..identity.models import Subject
from ..identity.router import get_db, get_subject, record_sensitive_http_failure
from ..identity.throttle import clear_sensitive_failures
from .schemas import CodeInput, EntitlementView
from .service import (
    AccessCodeInvalid,
    AccessConfigurationError,
    AccessConflict,
    redeem_code,
)

router = APIRouter(prefix="/api/v1")


@router.post("/access/redeem", response_model=EntitlementView, tags=["access"])
def redeem_activation_code(
    payload: CodeInput,
    request: Request,
    subject: Annotated[Subject, Depends(get_subject)],
    db: Annotated[DatabaseSession, Depends(get_db)],
    idempotency_key: Annotated[UUID, Header(alias="Idempotency-Key")],
) -> EntitlementView:
    settings: Settings = request.app.state.settings
    remote_address = request.client.host if request.client else "unknown"
    try:
        entitlement = redeem_code(db, settings, subject, payload.code, idempotency_key)
        clear_sensitive_failures(
            db,
            settings,
            "activation-code",
            str(subject.id),
            remote_address,
        )
        db.commit()
    except AccessCodeInvalid as error:
        db.rollback()
        record_sensitive_http_failure(
            request,
            db,
            settings,
            "activation-code",
            str(subject.id),
        )
        raise HTTPException(status_code=400, detail="Код активации недействителен.") from error
    except AccessConflict as error:
        db.rollback()
        raise HTTPException(status_code=409, detail="Ключ запроса уже использован.") from error
    except AccessConfigurationError as error:
        db.rollback()
        raise HTTPException(status_code=503, detail="Активация временно недоступна.") from error
    except SQLAlchemyError as error:
        db.rollback()
        raise HTTPException(
            status_code=503, detail="Хранилище доступа временно недоступно."
        ) from error
    return EntitlementView(
        id=entitlement.id,
        resource_id=entitlement.resource_id,
        capabilities=entitlement.capabilities,
        expires_at=entitlement.expires_at,
    )
