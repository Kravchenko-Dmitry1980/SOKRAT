"""Owner-private notes tied to an authorized immutable book edition."""

from __future__ import annotations

from typing import Annotated
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from sqlalchemy import select
from sqlalchemy.orm import Session

from ...pagination import decode_cursor, read_cursor_page
from ..access.service import ResourceNotFound, authorize_edition
from ..identity.models import Subject
from ..identity.router import get_db, get_subject
from .models import LearningNote
from .schemas import NoteInput, NoteList, NoteView
from .state import parse_locator, validate_edition_locator

router = APIRouter(prefix="/api/v1")


def _private(response: Response) -> None:
    response.headers["Cache-Control"] = "private, no-store"
    response.headers["Pragma"] = "no-cache"
    response.headers["Vary"] = "Cookie"
    response.headers["X-Content-Type-Options"] = "nosniff"


def _view(note: LearningNote) -> NoteView:
    return NoteView(
        id=note.id,
        body=note.body,
        locator=note.locator,
        edition_id=note.edition_id,
        version=note.version,
    )


@router.get("/me/notes", response_model=NoteList, tags=["me"])
def get_notes(
    response: Response,
    subject: Annotated[Subject, Depends(get_subject)],
    db: Annotated[Session, Depends(get_db)],
    cursor: Annotated[str | None, Query(max_length=200)] = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
) -> NoteList:
    try:
        position = decode_cursor(cursor)
    except ValueError as error:
        raise HTTPException(status_code=422, detail="Курсор страницы недопустим.") from error
    rows, next_cursor = read_cursor_page(
        db,
        select(LearningNote).where(LearningNote.owner_id == subject.id),
        timestamp_column=LearningNote.updated_at,
        id_column=LearningNote.id,
        timestamp_attribute="updated_at",
        cursor=position,
        limit=limit,
    )
    visible: list[NoteView] = []
    for note in rows:
        locator = parse_locator(note.locator)
        if locator is None:
            continue
        try:
            validate_edition_locator(db, subject, note.edition_id, locator)
        except ResourceNotFound:
            continue
        visible.append(_view(note))
    _private(response)
    return NoteList(items=visible, next_cursor=next_cursor)


@router.post("/me/notes", response_model=NoteView, status_code=201, tags=["me"])
def create_note(
    dto: NoteInput,
    response: Response,
    subject: Annotated[Subject, Depends(get_subject)],
    db: Annotated[Session, Depends(get_db)],
) -> NoteView:
    if dto.expected_version != 0:
        raise HTTPException(status_code=409, detail="Версия заметки уже изменилась.")
    try:
        _, edition, _ = authorize_edition(db, subject, dto.edition_id, "book.read")
        validate_edition_locator(db, subject, edition.id, dto.locator)
    except ResourceNotFound as error:
        db.rollback()
        raise HTTPException(status_code=404, detail="Редакция книги недоступна.") from error
    note = LearningNote(
        id=uuid4(),
        owner_id=subject.id,
        org_id=edition.org_id,
        edition_id=edition.id,
        body=dto.body.strip(),
        locator=dto.locator.model_dump(mode="json"),
        version=1,
    )
    db.add(note)
    db.commit()
    db.refresh(note)
    _private(response)
    return _view(note)


@router.patch("/me/notes/{id}", response_model=NoteView, tags=["me"])
def update_note(
    id: UUID,
    dto: NoteInput,
    response: Response,
    subject: Annotated[Subject, Depends(get_subject)],
    db: Annotated[Session, Depends(get_db)],
) -> NoteView:
    note = db.scalar(
        select(LearningNote)
        .where(LearningNote.id == id, LearningNote.owner_id == subject.id)
        .with_for_update()
    )
    if note is None:
        raise HTTPException(status_code=404, detail="Заметка не найдена.")
    if dto.edition_id != note.edition_id or dto.expected_version != note.version:
        raise HTTPException(status_code=409, detail="Версия заметки уже изменилась.")
    try:
        validate_edition_locator(db, subject, note.edition_id, dto.locator)
    except ResourceNotFound as error:
        db.rollback()
        raise HTTPException(status_code=404, detail="Редакция книги недоступна.") from error
    note.body = dto.body.strip()
    note.locator = dto.locator.model_dump(mode="json")
    note.version += 1
    db.commit()
    db.refresh(note)
    _private(response)
    return _view(note)


@router.delete("/me/notes/{id}", status_code=204, tags=["me"])
def delete_note(
    id: UUID,
    response: Response,
    subject: Annotated[Subject, Depends(get_subject)],
    db: Annotated[Session, Depends(get_db)],
) -> Response:
    note = db.scalar(
        select(LearningNote)
        .where(LearningNote.id == id, LearningNote.owner_id == subject.id)
        .with_for_update()
    )
    if note is None:
        raise HTTPException(status_code=404, detail="Заметка не найдена.")
    try:
        authorize_edition(db, subject, note.edition_id, "book.read")
    except ResourceNotFound as error:
        db.rollback()
        raise HTTPException(status_code=404, detail="Заметка не найдена.") from error
    db.delete(note)
    db.commit()
    _private(response)
    return response
