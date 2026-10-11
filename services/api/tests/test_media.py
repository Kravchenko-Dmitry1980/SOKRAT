"""PostgreSQL tests for protected lesson media and time-based context."""

from __future__ import annotations

import hashlib
import io
import wave
from uuid import UUID, uuid4

import pytest
from sqlalchemy import inspect, select
from sqlalchemy.orm import Session
from starlette.datastructures import Headers, UploadFile
from test_retrieval import RetrievalTestEnv, authenticated_client

from sokrat.modules.access.models import Entitlement
from sokrat.modules.content.integrity import fragment_content_hash
from sokrat.modules.content.models import ContentAsset, Course, SourceFragment
from sokrat.modules.content.uploads import UploadTooLarge, store_upload
from sokrat.modules.dialogue.models import DialogueMessage
from sokrat.modules.dialogue.service import run_dialogue_once
from sokrat.modules.learning.models import Lesson, LessonMedia, MediaAsset, TranscriptSegment

pytest_plugins = ("test_retrieval",)


class SeededMedia:
    def __init__(self, *, lesson_id: UUID, media_id: UUID, content_asset_id: UUID) -> None:
        self.lesson_id = lesson_id
        self.media_id = media_id
        self.content_asset_id = content_asset_id


def _grant_media_access(env: RetrievalTestEnv, subject_id: UUID, course_id: UUID) -> None:
    with Session(env.engine) as db:
        grant = db.scalar(
            select(Entitlement).where(
                Entitlement.subject_id == subject_id,
                Entitlement.resource_id == course_id,
                Entitlement.resource_type == "course",
            )
        )
        assert grant is not None
        grant.capabilities = sorted(
            set(grant.capabilities) | {"lesson.read", "media.read", "assistant.use"}
        )
        db.commit()


def _silent_wav() -> bytes:
    buffer = io.BytesIO()
    with wave.open(buffer, "wb") as output:
        output.setnchannels(1)
        output.setsampwidth(2)
        output.setframerate(8000)
        output.writeframes(bytes(8000))
    return buffer.getvalue()


def _seed_media(env: RetrievalTestEnv, course_id: UUID) -> SeededMedia:
    asset_id = uuid4()
    media_id = uuid4()
    lesson_id = uuid4()
    storage_key = uuid4()
    payload = _silent_wav()
    locator = {
        "kind": "media",
        "media_id": str(media_id),
        "start_ms": 1000,
        "end_ms": 2500,
    }
    transcript_text = "Синтетический технический фрагмент для проверки таймкода."

    with Session(env.engine) as db:
        course = db.get(Course, course_id)
        assert course is not None and course.edition_id is not None
        asset = ContentAsset(
            id=asset_id,
            org_id=course.org_id,
            uploaded_by=env.readers["alpha_reader"].id,
            display_name="synthetic-silence.wav",
            media_type="audio/wav",
            size_bytes=len(payload),
            sha256=hashlib.sha256(payload).hexdigest(),
            storage_key=storage_key,
            state="ready",
        )
        media = MediaAsset(
            id=media_id,
            org_id=course.org_id,
            course_id=course_id,
            content_asset_id=asset_id,
            media_type="audio/wav",
            duration_ms=20000,
            is_published=True,
            is_synthetic=True,
        )
        lesson = Lesson(
            id=lesson_id,
            org_id=course.org_id,
            course_id=course_id,
            revision=1,
            title="SYNTHETIC: media access fixture",
            body_markdown="Техническая демонстрация, не лекция профессора.",
            order_index=0,
            is_published=True,
            is_synthetic=True,
        )
        fragment = SourceFragment(
            org_id=course.org_id,
            course_id=course_id,
            edition_id=course.edition_id,
            source_id=None,
            source_version=1,
            title="Synthetic transcript segment",
            locator=locator,
            text=transcript_text,
            content_hash=fragment_content_hash(locator, transcript_text),
            publication_revision=1,
            quality_state="published",
            is_published=True,
        )
        db.add_all([asset, media, lesson, fragment])
        db.flush()
        db.add_all(
            [
                LessonMedia(
                    org_id=course.org_id,
                    course_id=course_id,
                    lesson_id=lesson_id,
                    media_asset_id=media_id,
                    position=0,
                ),
                TranscriptSegment(
                    org_id=course.org_id,
                    course_id=course_id,
                    media_asset_id=media_id,
                    start_ms=1000,
                    end_ms=2500,
                    text=transcript_text,
                ),
            ]
        )
        db.commit()

    env.settings.storage_root.mkdir(parents=True, exist_ok=True)
    (env.settings.storage_root / f"{storage_key.hex}.wav").write_bytes(payload)
    _grant_media_access(env, env.readers["alpha_reader"].id, course_id)
    return SeededMedia(lesson_id=lesson_id, media_id=media_id, content_asset_id=asset_id)


def test_lesson_media_migration_creates_private_content_tables(
    retrieval_schema: RetrievalTestEnv,
) -> None:
    tables = set(inspect(retrieval_schema.engine).get_table_names())

    assert {
        "learning_lessons",
        "learning_media_assets",
        "learning_lesson_media",
        "learning_transcript_segments",
    } <= tables


@pytest.mark.anyio
async def test_published_lesson_and_media_require_lesson_and_media_access(
    retrieval_schema: RetrievalTestEnv,
) -> None:
    env = retrieval_schema
    course_id = env.course_ids["00000000-0000-4000-8000-000000000101"]
    seeded = _seed_media(env, course_id)
    reader = env.readers["alpha_reader"]
    foreign_reader = env.readers["foreign_reader"]

    async with authenticated_client(env, reader) as client:
        lessons = await client.get(f"/api/v1/courses/{course_id}/lessons")
        lesson = await client.get(f"/api/v1/lessons/{seeded.lesson_id}")
        head = await client.head(f"/api/v1/media/{seeded.media_id}/file")
        ranged = await client.get(
            f"/api/v1/media/{seeded.media_id}/file", headers={"Range": "bytes=0-7"}
        )
        unsatisfiable = await client.get(
            f"/api/v1/media/{seeded.media_id}/file", headers={"Range": "bytes=99999-"}
        )
        transcript = await client.get(f"/api/v1/media/{seeded.media_id}/transcript")
        captions = await client.get(f"/api/v1/media/{seeded.media_id}/captions")

    assert lessons.status_code == 200
    assert lessons.json()["items"][0]["id"] == str(seeded.lesson_id)
    assert lessons.json()["items"][0]["media_refs"] == [str(seeded.media_id)]
    assert lesson.status_code == 200
    assert lesson.json()["edition_id"] == str(env.edition_ids[str(course_id)])
    assert lesson.json()["media_assets"] == [
        {
            "id": str(seeded.media_id),
            "media_type": "audio/wav",
            "duration_ms": 20000,
            "synthetic": True,
        }
    ]
    assert lesson.json()["synthetic"] is True
    assert "не лекция профессора" in lesson.json()["text"]
    assert head.status_code == 200
    assert head.content == b""
    assert int(head.headers["content-length"]) > 0
    assert head.headers["cache-control"] == "private, no-store"
    assert ranged.status_code == 206
    assert ranged.headers["content-range"].startswith("bytes 0-7/")
    assert ranged.headers["content-type"].startswith("audio/wav")
    assert ranged.content == _silent_wav()[:8]
    assert unsatisfiable.status_code == 416
    assert unsatisfiable.headers["content-range"].startswith("bytes */")
    assert transcript.status_code == 200
    assert transcript.json()["segments"] == [
        {
            "start_ms": 1000,
            "end_ms": 2500,
            "text": "Синтетический технический фрагмент для проверки таймкода.",
        }
    ]
    assert captions.status_code == 200
    assert captions.headers["content-type"].startswith("text/vtt")
    assert captions.text.startswith("WEBVTT\n")

    restricted_reader = env.readers["alpha_reader_second"]
    with Session(env.engine) as db:
        grant = db.scalar(
            select(Entitlement).where(
                Entitlement.subject_id == restricted_reader.id,
                Entitlement.resource_id == course_id,
            )
        )
        assert grant is not None
        grant.capabilities = ["corpus.read", "lesson.read"]
        db.commit()
    async with authenticated_client(env, restricted_reader) as client:
        lesson_without_media_permission = await client.get(f"/api/v1/lessons/{seeded.lesson_id}")
        transcript_without_media_permission = await client.get(
            f"/api/v1/media/{seeded.media_id}/transcript"
        )
        captions_without_media_permission = await client.get(
            f"/api/v1/media/{seeded.media_id}/captions"
        )
        file_without_media_permission = await client.get(f"/api/v1/media/{seeded.media_id}/file")
    assert lesson_without_media_permission.status_code == 200
    assert lesson_without_media_permission.json()["media_refs"] == []
    assert lesson_without_media_permission.json()["media_assets"] == []
    assert lesson_without_media_permission.json()["transcript_refs"] == []
    assert transcript_without_media_permission.status_code == 404
    assert captions_without_media_permission.status_code == 404
    assert file_without_media_permission.status_code == 404

    async with authenticated_client(env, foreign_reader) as client:
        denied = await client.get(f"/api/v1/media/{seeded.media_id}/transcript")
        denied_file = await client.get(f"/api/v1/media/{seeded.media_id}/file")
        denied_lesson = await client.get(f"/api/v1/lessons/{seeded.lesson_id}")

    assert denied.status_code == denied_file.status_code == denied_lesson.status_code == 404


@pytest.mark.anyio
async def test_media_timecode_must_be_within_duration_and_transcript_span(
    retrieval_schema: RetrievalTestEnv,
) -> None:
    env = retrieval_schema
    course_id = env.course_ids["00000000-0000-4000-8000-000000000101"]
    edition_id = env.edition_ids[str(course_id)]
    seeded = _seed_media(env, course_id)
    reader = env.readers["alpha_reader"]

    async with authenticated_client(env, reader) as client:
        csrf = (await client.get("/api/v1/auth/csrf")).json()["token"]
        headers = {"Origin": "http://sokrat.test", "X-CSRF-Token": csrf}
        created = await client.post(
            "/api/v1/conversations",
            headers=headers,
            json={"course_id": str(course_id), "edition_id": str(edition_id), "mode": "explain"},
        )
        assert created.status_code == 201
        conversation_id = created.json()["id"]

        valid = await client.post(
            f"/api/v1/conversations/{conversation_id}/messages",
            headers={**headers, "Idempotency-Key": str(uuid4())},
            json={
                "question": "Что происходит в этой части?",
                "context": {
                    "edition_id": str(edition_id),
                    "locator": {
                        "kind": "media",
                        "media_id": str(seeded.media_id),
                        "start_ms": 1000,
                        "end_ms": 2500,
                    },
                    "time_ms": 1734,
                },
            },
        )
        assert valid.status_code == 202
        assert run_dialogue_once(env.engine, env.settings, "test-media-context-worker")
        history = await client.get(f"/api/v1/conversations/{conversation_id}/messages")
        invalid_span = await client.post(
            f"/api/v1/conversations/{conversation_id}/messages",
            headers={**headers, "Idempotency-Key": str(uuid4())},
            json={
                "question": "Проверь другой отрезок.",
                "context": {
                    "edition_id": str(edition_id),
                    "locator": {
                        "kind": "media",
                        "media_id": str(seeded.media_id),
                        "start_ms": 1000,
                        "end_ms": 3000,
                    },
                    "time_ms": 1734,
                },
            },
        )

    assert valid.status_code == 202
    assert history.status_code == 200
    assistant = history.json()["items"][-1]
    assert assistant["role"] == "assistant"
    assert assistant["citations"][0]["locator"] == {
        "kind": "media",
        "media_id": str(seeded.media_id),
        "start_ms": 1000,
        "end_ms": 2500,
    }
    assert invalid_span.status_code == 422
    with Session(env.engine) as db:
        message = db.get(DialogueMessage, UUID(valid.json()["user_message_id"]))
        assert message is not None
        assert message.context_selection["time_ms"] == 1734
        assert message.context_selection["locator"] == {
            "kind": "media",
            "media_id": str(seeded.media_id),
            "start_ms": 1000,
            "end_ms": 2500,
        }
        assert UUID(message.context_selection["fragment_id"])


@pytest.mark.anyio
async def test_media_context_outside_duration_is_a_validation_error(
    retrieval_schema: RetrievalTestEnv,
) -> None:
    env = retrieval_schema
    course_id = env.course_ids["00000000-0000-4000-8000-000000000101"]
    edition_id = env.edition_ids[str(course_id)]
    seeded = _seed_media(env, course_id)
    reader = env.readers["alpha_reader"]

    async with authenticated_client(env, reader) as client:
        csrf = (await client.get("/api/v1/auth/csrf")).json()["token"]
        headers = {"Origin": "http://sokrat.test", "X-CSRF-Token": csrf}
        created = await client.post(
            "/api/v1/conversations",
            headers=headers,
            json={"course_id": str(course_id), "edition_id": str(edition_id), "mode": "explain"},
        )
        response = await client.post(
            f"/api/v1/conversations/{created.json()['id']}/messages",
            headers={**headers, "Idempotency-Key": str(uuid4())},
            json={
                "question": "Проверь этот отрезок.",
                "context": {
                    "edition_id": str(edition_id),
                    "locator": {
                        "kind": "media",
                        "media_id": str(seeded.media_id),
                        "start_ms": 1000,
                        "end_ms": 20001,
                    },
                    "time_ms": 19999,
                },
            },
        )

    assert response.status_code == 422


@pytest.mark.anyio
async def test_media_upload_uses_a_private_path_and_enforces_its_format_limit(
    tmp_path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from sokrat.modules.content import importer

    payload = _silent_wav()
    upload = UploadFile(
        file=io.BytesIO(payload),
        filename="synthetic-silence.wav",
        headers=Headers({"content-type": "audio/wav"}),
    )
    storage_key, size, digest, path, extension = await store_upload(
        upload,
        root=tmp_path,
        display_name="synthetic-silence.wav",
        declared_media_type="audio/wav",
    )

    assert extension == ".wav"
    assert path.parent == tmp_path.resolve()
    assert path.name == f"{storage_key.hex}.wav"
    assert path.read_bytes() == payload
    assert size == len(payload)
    assert digest == hashlib.sha256(payload).hexdigest()

    monkeypatch.setitem(importer.MEDIA_TYPES, ".wav", ("audio/wav", 16))
    oversized = UploadFile(
        file=io.BytesIO(payload),
        filename="synthetic-silence.wav",
        headers=Headers({"content-type": "audio/wav"}),
    )
    with pytest.raises(UploadTooLarge, match="размер"):
        await store_upload(
            oversized,
            root=tmp_path,
            display_name="synthetic-silence.wav",
            declared_media_type="audio/wav",
        )
