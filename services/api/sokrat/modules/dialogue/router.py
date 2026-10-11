"""Private HTTP routes for conversations, questions, and checked citations."""

from __future__ import annotations

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Header, HTTPException, Response
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import Session

from ..access.service import ResourceNotFound
from ..identity.models import Subject
from ..identity.router import get_db, get_subject
from .citations import InvalidMediaTimeRange
from .policy import is_personal_medical_advice_request
from .schemas import (
    ConversationInput,
    ConversationList,
    ConversationView,
    MessageAccepted,
    MessageInput,
    MessageList,
)
from .service import (
    DialogueConflict,
    DialogueRateLimited,
    DialogueUnavailable,
    create_conversation,
    list_conversations,
    read_messages,
    submit_message,
)

router = APIRouter(prefix="/api/v1")


def _private(response: Response) -> None:
    response.headers["Cache-Control"] = "private, no-store"
    response.headers["Vary"] = "Cookie"
    response.headers["X-Content-Type-Options"] = "nosniff"


@router.post(
    "/conversations",
    response_model=ConversationView,
    status_code=201,
    tags=["conversations"],
)
def post_conversation(
    dto: ConversationInput,
    response: Response,
    subject: Annotated[Subject, Depends(get_subject)],
    db: Annotated[Session, Depends(get_db)],
) -> ConversationView:
    try:
        view = create_conversation(db, subject, dto)
        db.commit()
    except ResourceNotFound as error:
        db.rollback()
        raise HTTPException(status_code=404, detail="Учебный материал недоступен.") from error
    except SQLAlchemyError as error:
        db.rollback()
        raise HTTPException(status_code=503, detail="Диалог временно недоступен.") from error
    _private(response)
    return view


@router.get("/conversations", response_model=ConversationList, tags=["conversations"])
def get_conversations(
    response: Response,
    subject: Annotated[Subject, Depends(get_subject)],
    db: Annotated[Session, Depends(get_db)],
) -> ConversationList:
    try:
        items = list_conversations(db, subject)
    except SQLAlchemyError as error:
        raise HTTPException(status_code=503, detail="Диалог временно недоступен.") from error
    _private(response)
    return ConversationList(items=items)


@router.get(
    "/conversations/{id}/messages",
    response_model=MessageList,
    tags=["conversations"],
)
def get_messages(
    id: UUID,
    response: Response,
    subject: Annotated[Subject, Depends(get_subject)],
    db: Annotated[Session, Depends(get_db)],
) -> MessageList:
    try:
        items = read_messages(db, subject, id)
    except ResourceNotFound as error:
        raise HTTPException(status_code=404, detail="Диалог недоступен.") from error
    except SQLAlchemyError as error:
        raise HTTPException(status_code=503, detail="Диалог временно недоступен.") from error
    _private(response)
    return MessageList(items=items)


@router.post(
    "/conversations/{id}/messages",
    response_model=MessageAccepted,
    status_code=202,
    tags=["conversations"],
    description=(
        "Explicit personal diagnosis or treatment requests are rejected with HTTP 422 "
        "before the message or job is persisted."
    ),
)
def post_message(
    id: UUID,
    dto: MessageInput,
    response: Response,
    subject: Annotated[Subject, Depends(get_subject)],
    db: Annotated[Session, Depends(get_db)],
    idempotency_key: Annotated[UUID, Header(alias="Idempotency-Key")],
) -> MessageAccepted:
    if is_personal_medical_advice_request(dto.question):
        raise HTTPException(
            status_code=422,
            detail={
                "code": "PERSONAL_MEDICAL_ADVICE_BLOCKED",
                "message": (
                    "Персональный диагноз, назначение или решение о лечении не принимается. "
                    "Не отправляйте данные пациента."
                ),
            },
        )
    try:
        accepted = submit_message(db, subject, id, dto, idempotency_key)
        db.commit()
    except InvalidMediaTimeRange as error:
        db.rollback()
        raise HTTPException(
            status_code=422, detail="Таймкод медиа вне доступного диапазона."
        ) from error
    except ResourceNotFound as error:
        db.rollback()
        raise HTTPException(status_code=404, detail="Диалог или материал недоступен.") from error
    except DialogueConflict as error:
        db.rollback()
        message = (
            "Ключ уже использован для другого запроса."
            if error.code == "IDEMPOTENCY_CONFLICT"
            else "Достигнут лимит вопросов. Отправьте «Подведи итог»."
        )
        detail = {"code": error.code, "message": message}
        raise HTTPException(status_code=409, detail=detail) from error
    except DialogueRateLimited as error:
        db.rollback()
        raise HTTPException(
            status_code=429,
            detail={
                "code": "DIALOGUE_QUEUE_LIMIT",
                "message": "У вас уже три активных запроса. Дождитесь их завершения и повторите.",
            },
            headers={"Retry-After": "60"},
        ) from error
    except DialogueUnavailable as error:
        db.rollback()
        raise HTTPException(status_code=503, detail="Очередь диалога недоступна.") from error
    except IntegrityError as error:
        db.rollback()
        raise HTTPException(
            status_code=409,
            detail={"code": "IDEMPOTENCY_CONFLICT", "message": "Запрос уже принят."},
        ) from error
    except SQLAlchemyError as error:
        db.rollback()
        raise HTTPException(status_code=503, detail="Очередь диалога недоступна.") from error
    _private(response)
    return accepted
