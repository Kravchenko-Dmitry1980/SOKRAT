"""Authorized lesson views, protected media streams, and transcript endpoints."""

from __future__ import annotations

import html
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from fastapi.responses import StreamingResponse
from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from ...config import PROJECT_ROOT
from ..access.service import ResourceNotFound, authorize_course
from ..content.models import ContentAsset, Course
from ..content.storage import (
    InvalidByteRange,
    PrivateObjectMissing,
    PrivateObjectStorage,
    select_range,
)
from ..identity.models import Subject
from ..identity.router import get_db, get_subject
from .models import Lesson, LessonMedia, MediaAsset, TranscriptSegment
from .schemas import (
    LessonList,
    LessonView,
    MediaAssetView,
    TranscriptSegmentView,
    TranscriptView,
)

router = APIRouter(prefix="/api/v1")
MEDIA_EXTENSIONS = {
    "audio/wav": ".wav",
    "audio/mpeg": ".mp3",
    "video/mp4": ".mp4",
    "video/webm": ".webm",
}
MAX_TRANSCRIPT_SEGMENTS = 10_000
MAX_CUE_TEXT_CHARS = 4_000


def _private(response: Response) -> None:
    response.headers["Cache-Control"] = "private, no-store"
    response.headers["Pragma"] = "no-cache"
    response.headers["Vary"] = "Cookie"
    response.headers["X-Content-Type-Options"] = "nosniff"


def _lesson_view(db: Session, subject: Subject, lesson: Lesson) -> LessonView:
    course = db.get(Course, lesson.course_id)
    if course is None or course.edition_id is None:
        raise HTTPException(status_code=404, detail="Урок не найден.")
    try:
        authorize_course(db, subject, lesson.course_id, "media.read")
        media_rows = db.scalars(
            select(MediaAsset)
            .join(
                LessonMedia,
                (LessonMedia.media_asset_id == MediaAsset.id)
                & (LessonMedia.org_id == MediaAsset.org_id)
                & (LessonMedia.course_id == MediaAsset.course_id),
            )
            .where(
                LessonMedia.lesson_id == lesson.id,
                LessonMedia.org_id == lesson.org_id,
                LessonMedia.course_id == lesson.course_id,
                MediaAsset.is_published.is_(True),
            )
            .order_by(LessonMedia.position, MediaAsset.id)
        ).all()
    except ResourceNotFound:
        media_rows = []
    media_ids = [row.id for row in media_rows]
    transcript_ids: list[UUID] = []
    if media_ids:
        transcript_ids = db.scalars(
            select(TranscriptSegment.media_asset_id)
            .where(TranscriptSegment.media_asset_id.in_(media_ids))
            .distinct()
            .order_by(TranscriptSegment.media_asset_id)
        ).all()
    return LessonView(
        id=lesson.id,
        course_id=lesson.course_id,
        edition_id=course.edition_id,
        revision=lesson.revision,
        title=lesson.title,
        text=lesson.body_markdown,
        media_refs=media_ids,
        media_assets=[
            MediaAssetView(
                id=row.id,
                media_type=row.media_type,
                duration_ms=row.duration_ms,
                synthetic=row.is_synthetic,
            )
            for row in media_rows
        ],
        transcript_refs=transcript_ids,
        exercise_ids=[],
        synthetic=lesson.is_synthetic,
    )


def _authorized_media(
    db: Session, subject: Subject, media_id: UUID
) -> tuple[MediaAsset, ContentAsset, Course]:
    row = db.execute(
        select(MediaAsset, ContentAsset)
        .join(
            ContentAsset,
            (ContentAsset.id == MediaAsset.content_asset_id)
            & (ContentAsset.org_id == MediaAsset.org_id),
        )
        .where(
            MediaAsset.id == media_id,
            MediaAsset.is_published.is_(True),
            ContentAsset.state == "ready",
        )
    ).one_or_none()
    if row is None:
        raise HTTPException(status_code=404, detail="Медиа не найдено.")
    media, asset = row
    try:
        course, _scope = authorize_course(db, subject, media.course_id, "media.read")
    except ResourceNotFound as error:
        raise HTTPException(status_code=404, detail="Медиа не найдено.") from error
    if course.org_id != media.org_id or course.edition_id is None:
        raise HTTPException(status_code=404, detail="Медиа не найдено.")
    published_lesson = db.scalar(
        select(Lesson.id)
        .join(
            LessonMedia,
            (LessonMedia.lesson_id == Lesson.id)
            & (LessonMedia.org_id == Lesson.org_id)
            & (LessonMedia.course_id == Lesson.course_id),
        )
        .where(
            LessonMedia.media_asset_id == media.id,
            LessonMedia.org_id == media.org_id,
            LessonMedia.course_id == media.course_id,
            Lesson.is_published.is_(True),
        )
        .limit(1)
    )
    if published_lesson is None or MEDIA_EXTENSIONS.get(media.media_type) is None:
        raise HTTPException(status_code=404, detail="Медиа не найдено.")
    return media, asset, course


def _authorized_lesson(db: Session, subject: Subject, lesson_id: UUID) -> Lesson:
    lesson = db.scalar(select(Lesson).where(Lesson.id == lesson_id, Lesson.is_published.is_(True)))
    if lesson is None:
        raise HTTPException(status_code=404, detail="Урок не найден.")
    try:
        authorize_course(db, subject, lesson.course_id, "lesson.read")
    except ResourceNotFound as error:
        raise HTTPException(status_code=404, detail="Урок не найден.") from error
    return lesson


@router.get("/courses/{id}/lessons", response_model=LessonList, tags=["courses"])
def list_lessons(
    id: UUID,
    response: Response,
    subject: Annotated[Subject, Depends(get_subject)],
    db: Annotated[Session, Depends(get_db)],
) -> LessonList:
    try:
        course, _scope = authorize_course(db, subject, id, "lesson.read")
        lessons = db.scalars(
            select(Lesson)
            .where(
                Lesson.org_id == course.org_id,
                Lesson.course_id == course.id,
                Lesson.is_published.is_(True),
            )
            .order_by(Lesson.order_index, Lesson.id)
        ).all()
        result = LessonList(items=[_lesson_view(db, subject, lesson) for lesson in lessons])
    except ResourceNotFound as error:
        raise HTTPException(status_code=404, detail="Уроки курса недоступны.") from error
    except SQLAlchemyError as error:
        raise HTTPException(status_code=503, detail="Уроки временно недоступны.") from error
    _private(response)
    return result


@router.get("/lessons/{id}", response_model=LessonView, tags=["lessons"])
def get_lesson(
    id: UUID,
    response: Response,
    subject: Annotated[Subject, Depends(get_subject)],
    db: Annotated[Session, Depends(get_db)],
) -> LessonView:
    lesson = _authorized_lesson(db, subject, id)
    result = _lesson_view(db, subject, lesson)
    _private(response)
    return result


@router.api_route("/media/{id}/file", methods=["GET", "HEAD"], tags=["media"])
def get_media_file(
    id: UUID,
    request: Request,
    subject: Annotated[Subject, Depends(get_subject)],
    db: Annotated[Session, Depends(get_db)],
) -> Response:
    media, asset, _course = _authorized_media(db, subject, id)
    extension = MEDIA_EXTENSIONS[media.media_type]
    configured_root = request.app.state.settings.storage_root
    storage_root = (
        configured_root if configured_root.is_absolute() else PROJECT_ROOT / configured_root
    )
    try:
        path = PrivateObjectStorage(storage_root).asset_path(asset.storage_key, extension)
    except PrivateObjectMissing as error:
        raise HTTPException(status_code=404, detail="Медиа не найдено.") from error
    size = path.stat().st_size
    if size != asset.size_bytes:
        raise HTTPException(status_code=503, detail="Медиа временно недоступно.")
    range_value = request.headers.get("range")
    try:
        selected = select_range(range_value, size)
    except InvalidByteRange:
        response = Response(
            status_code=416,
            headers={
                "Accept-Ranges": "bytes",
                "Content-Range": f"bytes */{size}",
                "Content-Length": "0",
            },
        )
        _private(response)
        return response
    headers = {
        "Accept-Ranges": "bytes",
        "Content-Length": str(selected.length),
        "Content-Disposition": f'inline; filename="lesson-media{extension}"',
        "ETag": f'"{asset.sha256}"',
    }
    if range_value:
        headers["Content-Range"] = f"bytes {selected.start}-{selected.end}/{selected.total}"
    response_status = 206 if range_value else 200
    if request.method.upper() == "HEAD":
        response = Response(
            status_code=response_status,
            media_type=media.media_type,
            headers=headers,
        )
        _private(response)
        return response
    response = StreamingResponse(
        PrivateObjectStorage.stream(path, selected),
        status_code=response_status,
        media_type=media.media_type,
        headers=headers,
    )
    _private(response)
    return response


def _transcript_rows(db: Session, media_id: UUID) -> list[TranscriptSegment]:
    rows = db.scalars(
        select(TranscriptSegment)
        .where(TranscriptSegment.media_asset_id == media_id)
        .order_by(TranscriptSegment.start_ms, TranscriptSegment.end_ms)
        .limit(MAX_TRANSCRIPT_SEGMENTS + 1)
    ).all()
    if not rows or len(rows) > MAX_TRANSCRIPT_SEGMENTS:
        raise HTTPException(status_code=404, detail="Субтитры не найдены.")
    return rows


@router.get("/media/{id}/transcript", response_model=TranscriptView, tags=["media"])
def get_transcript(
    id: UUID,
    response: Response,
    subject: Annotated[Subject, Depends(get_subject)],
    db: Annotated[Session, Depends(get_db)],
) -> TranscriptView:
    media, _asset, _course = _authorized_media(db, subject, id)
    segments = _transcript_rows(db, media.id)
    result = TranscriptView(
        media_id=media.id,
        segments=[
            TranscriptSegmentView(
                start_ms=segment.start_ms,
                end_ms=segment.end_ms,
                text=segment.text[:MAX_CUE_TEXT_CHARS],
            )
            for segment in segments
        ],
    )
    _private(response)
    return result


def _vtt_time(milliseconds: int) -> str:
    hours, rest = divmod(milliseconds, 3_600_000)
    minutes, rest = divmod(rest, 60_000)
    seconds, millis = divmod(rest, 1000)
    return f"{hours:02d}:{minutes:02d}:{seconds:02d}.{millis:03d}"


@router.get("/media/{id}/captions", response_class=Response, tags=["media"])
def get_captions(
    id: UUID,
    subject: Annotated[Subject, Depends(get_subject)],
    db: Annotated[Session, Depends(get_db)],
) -> Response:
    media, _asset, _course = _authorized_media(db, subject, id)
    segments = _transcript_rows(db, media.id)
    cues = [
        f"{_vtt_time(segment.start_ms)} --> {_vtt_time(segment.end_ms)}\n"
        f"{html.escape(segment.text[:MAX_CUE_TEXT_CHARS], quote=False)}"
        for segment in segments
    ]
    response = Response("WEBVTT\n\n" + "\n\n".join(cues) + "\n", media_type="text/vtt")
    _private(response)
    return response
