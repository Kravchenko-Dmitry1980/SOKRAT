"""Public book metadata and current-entitlement-protected reader resources."""

from __future__ import annotations

from pathlib import Path
from typing import Annotated
from uuid import UUID

from fastapi import (
    APIRouter,
    Depends,
    Header,
    HTTPException,
    Request,
    Response,
)
from fastapi.responses import StreamingResponse
from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session as DatabaseSession
from starlette.datastructures import UploadFile
from starlette.formparsers import MultiPartException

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
from ..operations.jobs import IdempotencyConflict
from ..operations.models import OperationJob
from ..operations.schemas import JobView
from .importer import ImportFileError
from .integrity import FragmentIntegrityError, verified_fragment_locator
from .models import Book, BookEdition, Chapter, ContentAsset, Course, SourceFragment
from .schemas import (
    AssetView,
    BookLanding,
    ChapterView,
    DialogueCoverage,
    EditionManifest,
    FragmentView,
    ImportInput,
)
from .service import (
    AuthorAccessDenied,
    AuthorOrganizationAmbiguous,
    ImportTargetConflict,
    ImportTargetNotFound,
    author_organization,
    create_import_job,
    current_published_revision,
)
from .storage import InvalidByteRange, PrivateObjectMissing, PrivateObjectStorage, select_range
from .uploads import parse_private_upload_form, store_upload

router = APIRouter(prefix="/api/v1")


def _job_view(job: OperationJob) -> JobView:
    return JobView(
        id=job.id,
        state=job.state,
        stage=job.stage,
        result_id=job.result_id,
        error_code=job.error_code,
    )


@router.post("/author/assets", response_model=AssetView, status_code=201, tags=["author"])
async def upload_author_asset(
    request: Request,
    subject: Annotated[Subject, Depends(get_subject)],
    db: Annotated[DatabaseSession, Depends(get_db)],
) -> AssetView:
    try:
        org_id = author_organization(db, subject)
    except AuthorAccessDenied as error:
        status = 409 if isinstance(error, AuthorOrganizationAmbiguous) else 403
        raise HTTPException(
            status_code=status, detail="Нет однозначной авторской организации."
        ) from error

    object_path: Path | None = None
    form = None
    try:
        form = await parse_private_upload_form(request, _storage_root(request.app.state.settings))
        if set(form.keys()) != {"file", "display_name", "media_type"}:
            raise ImportFileError("invalid_upload_form", "Форма загрузки содержит неверные поля.")
        file_values = form.getlist("file")
        name_values = form.getlist("display_name")
        media_values = form.getlist("media_type")
        if (
            len(file_values) != 1
            or not isinstance(file_values[0], UploadFile)
            or len(name_values) != 1
            or not isinstance(name_values[0], str)
            or len(media_values) != 1
            or not isinstance(media_values[0], str)
        ):
            raise ImportFileError("invalid_upload_form", "Укажите один файл и его тип.")
        file = file_values[0]
        display_name = name_values[0]
        media_type = media_values[0]
        storage_key, size_bytes, sha256, object_path, _extension = await store_upload(
            file,
            root=_storage_root(request.app.state.settings),
            display_name=display_name,
            declared_media_type=media_type,
        )
        asset = ContentAsset(
            org_id=org_id,
            uploaded_by=subject.id,
            display_name=display_name.strip(),
            media_type=media_type.strip().casefold(),
            size_bytes=size_bytes,
            sha256=sha256,
            storage_key=storage_key,
            state="ready",
        )
        db.add(asset)
        db.commit()
        db.refresh(asset)
    except MultiPartException as error:
        db.rollback()
        raise HTTPException(status_code=400, detail="Multipart upload повреждён.") from error
    except ImportFileError as error:
        db.rollback()
        if object_path is not None:
            object_path.unlink(missing_ok=True)
        code_status = {
            "file_too_large": 413,
            "media_type_mismatch": 415,
            "file_type_mismatch": 415,
            "unsupported_file_type": 415,
            "unsupported_upload_media_type": 415,
        }
        raise HTTPException(
            status_code=code_status.get(error.code, 422), detail=str(error)
        ) from error
    except SQLAlchemyError as error:
        db.rollback()
        if object_path is not None:
            object_path.unlink(missing_ok=True)
        raise HTTPException(status_code=503, detail="Хранилище материалов недоступно.") from error
    finally:
        if form is not None:
            await form.close()

    return AssetView(
        id=asset.id,
        display_name=asset.display_name,
        media_type=asset.media_type,
        size_bytes=asset.size_bytes,
        state=asset.state,
    )


@router.post("/author/imports", response_model=JobView, status_code=202, tags=["author"])
def start_author_import(
    payload: ImportInput,
    subject: Annotated[Subject, Depends(get_subject)],
    db: Annotated[DatabaseSession, Depends(get_db)],
    idempotency_key: Annotated[UUID, Header(alias="Idempotency-Key")],
) -> JobView:
    try:
        job = create_import_job(
            db,
            subject,
            asset_id=payload.asset_id,
            resource_kind=payload.resource_kind,
            resource_id=payload.resource_id,
            idempotency_key=idempotency_key,
        )
        db.commit()
        db.refresh(job)
    except AuthorAccessDenied as error:
        db.rollback()
        status = 409 if isinstance(error, AuthorOrganizationAmbiguous) else 403
        raise HTTPException(
            status_code=status, detail="Нет однозначной авторской организации."
        ) from error
    except ImportTargetNotFound as error:
        db.rollback()
        raise HTTPException(status_code=404, detail="Материал не найден.") from error
    except ImportTargetConflict as error:
        db.rollback()
        raise HTTPException(
            status_code=409, detail="Опубликованную редакцию нельзя менять."
        ) from error
    except IdempotencyConflict as error:
        db.rollback()
        raise HTTPException(status_code=409, detail="Ключ запроса уже использован.") from error
    except SQLAlchemyError as error:
        db.rollback()
        raise HTTPException(status_code=503, detail="Очередь импорта недоступна.") from error
    return _job_view(job)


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
    response: Response,
) -> BookLanding:
    response.headers["Cache-Control"] = "private, no-store"
    response.headers["Vary"] = "Cookie"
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
    response: Response,
) -> EditionManifest:
    response.headers["Cache-Control"] = "private, no-store"
    response.headers["Vary"] = "Cookie"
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
        coverage.append(
            DialogueCoverage(course_id=course.id, title=course.title, fragment_ids=fragments)
        )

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
    response: Response,
) -> FragmentView:
    metadata = db.execute(
        select(
            SourceFragment.id,
            SourceFragment.org_id,
            SourceFragment.course_id,
            SourceFragment.edition_id,
            SourceFragment.publication_revision,
            SourceFragment.is_published,
            SourceFragment.quality_state,
        ).where(SourceFragment.id == id)
    ).one_or_none()
    if (
        metadata is None
        or not metadata.is_published
        or metadata.quality_state not in {"approved", "published"}
        or metadata.course_id is None
    ):
        raise HTTPException(status_code=404, detail="Материал не найден.")
    try:
        course, _scope = authorize_course(db, subject, metadata.course_id, "corpus.read")
    except ResourceNotFound as error:
        raise HTTPException(status_code=404, detail="Материал не найден.") from error
    publication_revision = current_published_revision(db, course)
    if (
        publication_revision is None
        or course.edition_id is None
        or metadata.org_id != course.org_id
        or metadata.edition_id != course.edition_id
        or metadata.publication_revision != publication_revision
    ):
        raise HTTPException(status_code=404, detail="Материал не найден.")

    fragment = db.scalar(
        select(SourceFragment).where(
            SourceFragment.id == id,
            SourceFragment.org_id == course.org_id,
            SourceFragment.course_id == course.id,
            SourceFragment.edition_id == course.edition_id,
            SourceFragment.publication_revision == publication_revision,
            SourceFragment.quality_state.in_(("approved", "published")),
            SourceFragment.is_published.is_(True),
        )
    )
    if fragment is None:
        raise HTTPException(status_code=404, detail="Материал не найден.")
    try:
        locator = verified_fragment_locator(fragment)
    except FragmentIntegrityError as error:
        raise HTTPException(status_code=503, detail="Материал временно недоступен.") from error
    if not fragment.text:
        raise HTTPException(status_code=503, detail="Материал временно недоступен.")
    response.headers["Cache-Control"] = "private, no-store"
    response.headers["Vary"] = "Cookie"
    response.headers["X-Content-Type-Options"] = "nosniff"
    return FragmentView(
        id=fragment.id,
        edition_id=course.edition_id,
        text=fragment.text[:12000],
        locator=locator,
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
