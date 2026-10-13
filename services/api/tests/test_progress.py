"""Owner-scoped learning progress and notes over the synthetic PostgreSQL fixture."""

from __future__ import annotations

import asyncio
from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest
from sqlalchemy.orm import Session
from test_retrieval import RetrievalTestEnv, authenticated_client

from sokrat.modules.access.models import Entitlement
from sokrat.modules.content.models import Book, BookEdition, Course
from sokrat.modules.identity.models import Subject
from sokrat.modules.learning.models import LearningNote, LearningProgress

pytest_plugins = ("test_retrieval",)


def _grant_learning_access(
    env: RetrievalTestEnv, subject: Subject, course_id, *, book_access: bool = True
) -> None:
    with Session(env.engine) as db:
        course = db.get(Course, course_id)
        assert course is not None and course.edition_id is not None
        edition = db.get(BookEdition, course.edition_id)
        assert edition is not None
        db.add(
            Entitlement(
                org_id=course.org_id,
                subject_id=subject.id,
                resource_type="course",
                resource_id=course.id,
                edition_id=edition.id,
                capabilities=["lesson.read", "media.read"],
                offer_snapshot={"synthetic": True, "fixture_id": "t11-progress"},
                version_policy="current",
                version=1,
            )
        )
        if book_access:
            book = db.get(Book, edition.book_id)
            assert book is not None
            db.add(
                Entitlement(
                    org_id=book.org_id,
                    subject_id=subject.id,
                    resource_type="book",
                    resource_id=book.id,
                    edition_id=edition.id,
                    capabilities=["book.read"],
                    offer_snapshot={"synthetic": True, "fixture_id": "t11-progress"},
                    version_policy="current",
                    version=1,
                )
            )
        db.commit()


def _pdf_locator(page: int) -> dict[str, object]:
    return {
        "kind": "pdf",
        "pdf_page_index": page,
        "printed_page_label": None,
        "fragment_id": None,
    }


def _request_headers(csrf: str) -> dict[str, str]:
    return {"Origin": "http://sokrat.test", "X-CSRF-Token": csrf}


@pytest.mark.anyio
async def test_first_progress_write_is_durable_and_restores_the_course_locator(
    retrieval_schema: RetrievalTestEnv,
) -> None:
    env = retrieval_schema
    course_id = env.course_ids["00000000-0000-4000-8000-000000000101"]
    edition_id = env.edition_ids[str(course_id)]
    reader = env.readers["alpha_reader"]
    second_reader = env.readers["alpha_reader_second"]
    _grant_learning_access(env, reader, course_id)
    _grant_learning_access(env, second_reader, course_id)

    async with authenticated_client(env, reader) as client:
        csrf = (await client.get("/api/v1/auth/csrf")).json()["token"]
        saved = await client.put(
            f"/api/v1/me/progress/{course_id}",
            headers=_request_headers(csrf),
            json={"locator": _pdf_locator(0), "expected_version": 0},
        )

    async with authenticated_client(env, reader) as client:
        overview = await client.get("/api/v1/me/learning")
        stale = await client.put(
            f"/api/v1/me/progress/{course_id}",
            headers=_request_headers((await client.get("/api/v1/auth/csrf")).json()["token"]),
            json={"locator": _pdf_locator(0), "expected_version": 0},
        )

    assert saved.status_code == 200
    assert saved.json()["version"] == 1
    assert saved.json()["resource_id"] == str(course_id)
    assert overview.status_code == 200
    course = next(row for row in overview.json()["courses"] if row["course_id"] == str(course_id))
    assert course["edition_id"] == str(edition_id)
    assert course["last_locator"] == _pdf_locator(0)
    assert course["progress_version"] == 1
    assert course["pending_attempts"] == 0
    assert stale.status_code == 409

    async with authenticated_client(env, second_reader) as other_owner:
        other_overview = await other_owner.get("/api/v1/me/learning")
    other_course = next(
        row for row in other_overview.json()["courses"] if row["course_id"] == str(course_id)
    )
    assert other_course["last_locator"] is None
    assert other_course["progress_version"] is None


@pytest.mark.anyio
async def test_only_one_concurrent_first_progress_write_succeeds(
    retrieval_schema: RetrievalTestEnv,
) -> None:
    env = retrieval_schema
    course_id = env.course_ids["00000000-0000-4000-8000-000000000101"]
    reader = env.readers["alpha_reader"]
    _grant_learning_access(env, reader, course_id)

    async with authenticated_client(env, reader) as client:
        csrf = (await client.get("/api/v1/auth/csrf")).json()["token"]
        headers = _request_headers(csrf)
        first, second = await asyncio.gather(
            client.put(
                f"/api/v1/me/progress/{course_id}",
                headers=headers,
                json={"locator": _pdf_locator(0), "expected_version": 0},
            ),
            client.put(
                f"/api/v1/me/progress/{course_id}",
                headers=headers,
                json={"locator": _pdf_locator(0), "expected_version": 0},
            ),
        )

    assert sorted([first.status_code, second.status_code]) == [200, 409]
    successful = first if first.status_code == 200 else second
    assert successful.json()["version"] == 1


@pytest.mark.anyio
async def test_progress_rejects_pdf_locator_outside_the_authorized_edition(
    retrieval_schema: RetrievalTestEnv,
) -> None:
    env = retrieval_schema
    course_id = env.course_ids["00000000-0000-4000-8000-000000000101"]
    reader = env.readers["alpha_reader"]
    _grant_learning_access(env, reader, course_id)
    with Session(env.engine) as db:
        course = db.get(Course, course_id)
        assert course is not None and course.edition_id is not None
        edition = db.get(BookEdition, course.edition_id)
        assert edition is not None
        invalid_page = edition.page_count

    async with authenticated_client(env, reader) as client:
        csrf = (await client.get("/api/v1/auth/csrf")).json()["token"]
        response = await client.put(
            f"/api/v1/me/progress/{course_id}",
            headers=_request_headers(csrf),
            json={"locator": _pdf_locator(invalid_page), "expected_version": 0},
        )

    assert response.status_code == 404
    with Session(env.engine) as db:
        assert db.get(LearningProgress, (reader.id, course_id)) is None


@pytest.mark.anyio
async def test_media_progress_restores_the_published_lesson_for_resume(
    retrieval_schema: RetrievalTestEnv,
) -> None:
    from test_media import _seed_media

    env = retrieval_schema
    course_id = env.course_ids["00000000-0000-4000-8000-000000000101"]
    reader = env.readers["alpha_reader"]
    seeded = _seed_media(env, course_id)

    async with authenticated_client(env, reader) as client:
        csrf = (await client.get("/api/v1/auth/csrf")).json()["token"]
        saved = await client.put(
            f"/api/v1/me/progress/{course_id}",
            headers=_request_headers(csrf),
            json={
                "locator": {
                    "kind": "media",
                    "media_id": str(seeded.media_id),
                    "start_ms": 1000,
                    "end_ms": 2000,
                },
                "expected_version": 0,
            },
        )
    async with authenticated_client(env, reader) as client:
        overview = await client.get("/api/v1/me/learning")

    assert saved.status_code == 200
    course = next(row for row in overview.json()["courses"] if row["course_id"] == str(course_id))
    assert course["last_locator"]["media_id"] == str(seeded.media_id)
    assert course["resume_lesson_id"] == str(seeded.lesson_id)


@pytest.mark.anyio
async def test_note_updates_use_compare_and_swap_and_remain_owner_private(
    retrieval_schema: RetrievalTestEnv,
) -> None:
    env = retrieval_schema
    course_id = env.course_ids["00000000-0000-4000-8000-000000000101"]
    edition_id = env.edition_ids[str(course_id)]
    reader = env.readers["alpha_reader"]
    second_reader = env.readers["alpha_reader_second"]
    _grant_learning_access(env, reader, course_id)
    _grant_learning_access(env, second_reader, course_id)
    note_id = None

    async with authenticated_client(env, reader) as client:
        csrf = (await client.get("/api/v1/auth/csrf")).json()["token"]
        headers = _request_headers(csrf)
        created = await client.post(
            "/api/v1/me/notes",
            headers=headers,
            json={
                "body": "Synthetic private note v1.",
                "locator": _pdf_locator(0),
                "edition_id": str(edition_id),
                "expected_version": 0,
            },
        )
        note_id = created.json().get("id")
        updated = await client.patch(
            f"/api/v1/me/notes/{note_id}",
            headers=headers,
            json={
                "body": "Synthetic private note v2.",
                "locator": _pdf_locator(0),
                "edition_id": str(edition_id),
                "expected_version": 1,
            },
        )
        stale = await client.patch(
            f"/api/v1/me/notes/{note_id}",
            headers=headers,
            json={
                "body": "Must not replace the current note.",
                "locator": _pdf_locator(0),
                "edition_id": str(edition_id),
                "expected_version": 1,
            },
        )
        mine = await client.get("/api/v1/me/notes")

    assert created.status_code == 201
    assert updated.status_code == 200
    assert updated.json()["version"] == 2
    assert stale.status_code == 409
    assert mine.status_code == 200
    assert [note["body"] for note in mine.json()["items"]] == ["Synthetic private note v2."]

    async with authenticated_client(env, second_reader) as other_owner:
        others = await other_owner.get("/api/v1/me/notes")
        csrf = (await other_owner.get("/api/v1/auth/csrf")).json()["token"]
        denied = await other_owner.patch(
            f"/api/v1/me/notes/{note_id}",
            headers=_request_headers(csrf),
            json={
                "body": "Cross-owner update is forbidden.",
                "locator": _pdf_locator(0),
                "edition_id": str(edition_id),
                "expected_version": 2,
            },
        )

    assert others.status_code == 200 and others.json()["items"] == []
    assert denied.status_code == 404


@pytest.mark.anyio
async def test_notes_use_bounded_cursor_pages_with_stable_order(
    retrieval_schema: RetrievalTestEnv,
) -> None:
    env = retrieval_schema
    course_id = env.course_ids["00000000-0000-4000-8000-000000000101"]
    edition_id = env.edition_ids[str(course_id)]
    reader = env.readers["alpha_reader"]
    _grant_learning_access(env, reader, course_id)
    with Session(env.engine) as db:
        course = db.get(Course, course_id)
        assert course is not None
        base = datetime.now(UTC)
        for index in range(5):
            db.add(
                LearningNote(
                    id=uuid4(),
                    owner_id=reader.id,
                    org_id=course.org_id,
                    edition_id=edition_id,
                    body=f"Synthetic pagination note {index}.",
                    locator=_pdf_locator(0),
                    version=1,
                    created_at=base + timedelta(seconds=index),
                    updated_at=base + timedelta(seconds=index),
                )
            )
        db.commit()

    async with authenticated_client(env, reader) as client:
        first = await client.get("/api/v1/me/notes?limit=2")
        cursor = first.json().get("next_cursor")
        second = await client.get(f"/api/v1/me/notes?limit=2&cursor={cursor}")
        third_cursor = second.json().get("next_cursor")
        third = await client.get(f"/api/v1/me/notes?limit=2&cursor={third_cursor}")
        invalid_cursor = await client.get("/api/v1/me/notes?cursor=not-a-cursor")
        oversized_page = await client.get("/api/v1/me/notes?limit=101")

    assert first.status_code == second.status_code == third.status_code == 200
    assert [note["body"] for note in first.json()["items"]] == [
        "Synthetic pagination note 4.",
        "Synthetic pagination note 3.",
    ]
    assert [note["body"] for note in second.json()["items"]] == [
        "Synthetic pagination note 2.",
        "Synthetic pagination note 1.",
    ]
    assert [note["body"] for note in third.json()["items"]] == ["Synthetic pagination note 0."]
    all_ids = [
        note["id"] for response in (first, second, third) for note in response.json()["items"]
    ]
    assert len(all_ids) == len(set(all_ids)) == 5
    assert first.json()["next_cursor"]
    assert second.json()["next_cursor"]
    assert third.json()["next_cursor"] is None
    assert invalid_cursor.status_code == 422
    assert oversized_page.status_code == 422


@pytest.mark.anyio
async def test_revoked_course_and_edition_hide_saved_learning_state(
    retrieval_schema: RetrievalTestEnv,
) -> None:
    env = retrieval_schema
    course_id = env.course_ids["00000000-0000-4000-8000-000000000101"]
    edition_id = env.edition_ids[str(course_id)]
    reader = env.readers["alpha_reader"]
    _grant_learning_access(env, reader, course_id)

    async with authenticated_client(env, reader) as client:
        csrf = (await client.get("/api/v1/auth/csrf")).json()["token"]
        headers = _request_headers(csrf)
        await client.put(
            f"/api/v1/me/progress/{course_id}",
            headers=headers,
            json={"locator": _pdf_locator(0), "expected_version": 0},
        )
        note = await client.post(
            "/api/v1/me/notes",
            headers=headers,
            json={
                "body": "Synthetic note hidden after revocation.",
                "locator": _pdf_locator(0),
                "edition_id": str(edition_id),
                "expected_version": 0,
            },
        )

    assert note.status_code == 201
    with Session(env.engine) as db:
        db.query(Entitlement).filter(
            Entitlement.subject_id == reader.id,
            Entitlement.resource_type == "course",
            Entitlement.resource_id == course_id,
        ).update({Entitlement.revoked_at: datetime.now(UTC)}, synchronize_session=False)
        db.query(Entitlement).filter(
            Entitlement.subject_id == reader.id,
            Entitlement.resource_type == "book",
            Entitlement.edition_id == edition_id,
        ).update({Entitlement.revoked_at: datetime.now(UTC)}, synchronize_session=False)
        db.commit()

    async with authenticated_client(env, reader) as client:
        overview = await client.get("/api/v1/me/learning")
        notes = await client.get("/api/v1/me/notes")
        csrf = (await client.get("/api/v1/auth/csrf")).json()["token"]
        denied = await client.put(
            f"/api/v1/me/progress/{course_id}",
            headers=_request_headers(csrf),
            json={"locator": _pdf_locator(0), "expected_version": 1},
        )

    assert overview.status_code == 200 and overview.json()["courses"] == []
    assert notes.status_code == 200 and notes.json()["items"] == []
    assert denied.status_code == 404


@pytest.mark.anyio
async def test_completed_attempt_is_activity_not_a_mastery_claim(
    retrieval_schema: RetrievalTestEnv,
) -> None:
    from test_attempts import _seed_exercise

    env = retrieval_schema
    seeded = _seed_exercise(env)
    async with authenticated_client(env, seeded.reader) as client:
        csrf = (await client.get("/api/v1/auth/csrf")).json()["token"]
        submitted = await client.post(
            f"/api/v1/exercises/{seeded.exercise_id}/attempts",
            headers={
                **_request_headers(csrf),
                "Idempotency-Key": str(uuid4()),
            },
            json={"exercise_revision": 1, "answer": "correct"},
        )
        overview = await client.get("/api/v1/me/learning")

    assert submitted.status_code == 201
    assert submitted.json()["status"] == "evaluated"
    assert overview.status_code == 200
    course = next(
        row
        for row in overview.json()["courses"]
        if row["course_id"] == str(env.course_ids["00000000-0000-4000-8000-000000000101"])
    )
    assert course["pending_attempts"] == 0
    assert not {"mastery", "competence", "proficiency"} & course.keys()
