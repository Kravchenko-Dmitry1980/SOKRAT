"""Public book metadata and current-entitlement-protected reader resources."""

from __future__ import annotations

from pathlib import Path
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from fastapi.responses import StreamingResponse
from sqlalchemy import select
from sqlalchemy.orm import Session as DatabaseSession

from ...config import PROJECT_ROOT, Settings
from ..access.service import (
    ResourceNotFound,
    authorize_course,
    authorize_edition,
)
from ..identity.models import Subject
from ..identity.router import get_db, get_subject
from ..identity.service import (
    SESSION_COOKIE,
    IdentityConfigurationError,
    load_session_subject,
)
from .models import Book, BookEdition, Chapter, Course, SourceFragment
from .schemas import BookLanding, ChapterView, DialogueCoverage, EditionManifest, FragmentView
from .storage import InvalidByteRange, PrivateObjectMissing, PrivateObjectStorage, select_range

router = APIRouter(prefix="/api/v1")


def _optional_subject(request: Request, db: DatabaseSession) -> Subject | None:
    session_token = request.cookies.get(SESSION_COOKIE)
    if not session_token:
        return None
    try:
        return load_session_subject(db, request.app.state.settings, session_token)
    except IdentityConfigurationError as error:
        raise HTTPException(
            status_code=503, detail="Identity security configuration is unavailable."
        ) from error


def _published_edition(db: DatabaseSession, book: Book) -> BookEdition | None:
    return db.scalar(
        select(BookEdition)
        .where(BookEdition.book_id == book.id, BookEdition.org_id == book.org_id)
        .where(BookEdition.is_published.is_(True))
        .order_by(BookEdition.version.desc(), BookEdition.id)
        .limit(1)
    )


@router.get("/books/{slug}", response_model=BookLanding, tags=["books"])
def book_landing(
    slug: str,
    request: Request,
    db: Annotated[DatabaseSession, Depends(get_db)],
) -> BookLanding:
    book = db.scalar(select(Book).where(Book.slug == slug, Book.is_published.is_(True)))
    if book is None:
        raise HTTPException(status_code=404, detail="Материал не найден.")
    edition = _published_edition(db, book)
    if edition is None:
        return BookLanding(
            slug=book.slug,
            title=book.title,
            description=book.description[:2000],
            author_display_name=book.author_display_name,
            access_state="unavailable",
            edition_id=None,
        )
    subject = _optional_subject(request, db)
    state = "invite_required"
    visible_edition_id = None
    if subject is not None:
        try:
            authorize_edition(db, subject, edition.id, "book.read")
        except ResourceNotFound:
            pass
        else:
            state = "open"
            visible_edition_id = edition.id
    return BookLanding(
        slug=book.slug,
        title=book.title,
        description=book.description[:2000],
        author_display_name=book.author_display_name,
        access_state=state,
        edition_id=visible_edition_id,
    )


@router.get("/editions/{id}/manifest", response_model=EditionManifest, tags=["editions"])
def edition_manifest(
    id: UUID,
    subject: Annotated[Subject, Depends(get_subject)],
    db: Annotated[DatabaseSession, Depends(get_db)],
) -> EditionManifest:
    try:
        book, edition, scope = authorize_edition(db, subject, id, "book.read")
    except ResourceNotFound as error:
        raise HTTPException(status_code=404, detail="Материал не найден.") from error

    can_download = False
    try:
        authorize_edition(db, subject, id, "book.download")
    except ResourceNotFound:
        pass
    else:
        can_download = True

    chapters = db.scalars(
        select(Chapter)
        .where(Chapter.edition_id == edition.id)
        .order_by(Chapter.first_page_index, Chapter.id)
    ).all()
    coverage: list[DialogueCoverage] = []
    courses = db.scalars(
        select(Course)
        .where(
            Course.org_id == book.org_id,
            Course.edition_id == edition.id,
            Course.is_published.is_(True),
        )
        .order_by(Course.title, Course.id)
    ).all()
    for course in courses:
        try:
            authorize_course(db, subject, course.id, "corpus.read")
        except ResourceNotFound:
            continue
        fragments = db.scalars(
            select(SourceFragment.id)
            .where(
                SourceFragment.org_id == course.org_id,
                SourceFragment.course_id == course.id,
                SourceFragment.is_published.is_(True),
            )
            .order_by(SourceFragment.id)
        ).all()
        coverage.append(DialogueCoverage(title=course.title, fragment_ids=fragments))

    return EditionManifest(
        edition_id=edition.id,
        book_id=book.id,
        version=edition.version,
        title=edition.title,
        page_count=edition.page_count,
        chapters=[
            ChapterView(
                id=chapter.id, title=chapter.title, first_page_index=chapter.first_page_index
            )
            for chapter in chapters
        ],
        can_download=can_download,
        dialogue_coverage=coverage,
        last_locator=None,
    )


@router.get("/fragments/{id}", response_model=FragmentView, tags=["fragments"])
def permitted_fragment(
    id: UUID,
    subject: Annotated[Subject, Depends(get_subject)],
    db: Annotated[DatabaseSession, Depends(get_db)],
) -> FragmentView:
    fragment = db.scalar(
        select(SourceFragment).where(
            SourceFragment.id == id,
            SourceFragment.is_published.is_(True),
        )
    )
    if fragment is None:
        raise HTTPException(status_code=404, detail="Материал не найден.")
    course = db.scalar(
        select(Course).where(
            Course.id == fragment.course_id,
            Course.org_id == fragment.org_id,
            Course.is_published.is_(True),
        )
    )
    if course is None or course.edition_id is None:
        raise HTTPException(status_code=404, detail="Материал не найден.")
    try:
        authorize_course(db, subject, course.id, "corpus.read")
    except ResourceNotFound as error:
        raise HTTPException(status_code=404, detail="Материал не найден.") from error
    return FragmentView(
        id=fragment.id,
        edition_id=course.edition_id,
        text=fragment.text[:12000],
        locator=fragment.locator,
        source_title=fragment.title,
    )


def _storage_root(settings: Settings) -> Path:
    configured = settings.storage_root
    return configured if configured.is_absolute() else PROJECT_ROOT / configured


def _protected_pdf(
    edition_id: UUID,
    request: Request,
    subject: Subject,
    db: DatabaseSession,
    *,
    action: str,
    download: bool,
) -> Response:
    try:
        _, edition, _ = authorize_edition(db, subject, edition_id, action)  # type: ignore[arg-type]
    except ResourceNotFound as error:
        raise HTTPException(status_code=404, detail="Материал не найден.") from error

    try:
        path = PrivateObjectStorage(_storage_root(request.app.state.settings)).pdf_path(
            edition.storage_key
        )
    except PrivateObjectMissing as error:
        raise HTTPException(status_code=404, detail="Материал не найден.") from error
    size = path.stat().st_size
    range_value = request.headers.get("range")
    try:
        selected = select_range(range_value, size)
    except InvalidByteRange:
        return Response(
            status_code=416,
            headers={
                "Accept-Ranges": "bytes",
                "Cache-Control": "private, no-store",
                "Content-Range": f"bytes */{size}",
                "Content-Length": "0",
                "Vary": "Cookie",
                "X-Content-Type-Options": "nosniff",
            },
        )

    status_code = 206 if range_value else 200
    headers = {
        "Accept-Ranges": "bytes",
        "Cache-Control": "private, no-store",
        "Content-Disposition": 'attachment; filename="book.pdf"'
        if download
        else 'inline; filename="book.pdf"',
        "Content-Length": str(selected.length),
        "ETag": f'"{edition.content_hash}"',
        "Pragma": "no-cache",
        "Vary": "Cookie",
        "X-Content-Type-Options": "nosniff",
    }
    if range_value:
        headers["Content-Range"] = f"bytes {selected.start}-{selected.end}/{selected.total}"
    if request.method.upper() == "HEAD":
        return Response(status_code=status_code, media_type="application/pdf", headers=headers)
    return StreamingResponse(
        PrivateObjectStorage.stream(path, selected),
        status_code=status_code,
        media_type="application/pdf",
        headers=headers,
    )


@router.api_route("/editions/{id}/file", methods=["GET", "HEAD"], tags=["editions"])
def edition_file(
    id: UUID,
    request: Request,
    subject: Annotated[Subject, Depends(get_subject)],
    db: Annotated[DatabaseSession, Depends(get_db)],
) -> Response:
    return _protected_pdf(id, request, subject, db, action="book.read", download=False)


@router.get("/editions/{id}/download", tags=["editions"])
def download_edition(
    id: UUID,
    request: Request,
    subject: Annotated[Subject, Depends(get_subject)],
    db: Annotated[DatabaseSession, Depends(get_db)],
) -> Response:
    return _protected_pdf(id, request, subject, db, action="book.download", download=True)
