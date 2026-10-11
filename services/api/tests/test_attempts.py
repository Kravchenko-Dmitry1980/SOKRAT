"""PostgreSQL HTTP tests for private exercise rubrics and immutable attempts."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import NamedTuple
from uuid import UUID, uuid4

import pytest
from sqlalchemy import inspect, select
from sqlalchemy.orm import Session
from test_retrieval import RetrievalTestEnv, authenticated_client

import sokrat.modules.learning.attempts as attempts_module
from sokrat.modules.access.models import Entitlement
from sokrat.modules.content.models import Course
from sokrat.modules.identity.models import Membership, Subject
from sokrat.modules.learning.models import (
    Attempt,
    AttemptFeedback,
    Exercise,
    ExerciseRevision,
    Lesson,
)
from sokrat.modules.learning.schemas import AttemptInput

pytest_plugins = ("test_retrieval",)


class SeededExercise(NamedTuple):
    exercise_id: UUID
    lesson_id: UUID
    author: Subject
    reader: Subject


def _seed_exercise(env: RetrievalTestEnv, kind: str = "self_check") -> SeededExercise:
    course_id = env.course_ids["00000000-0000-4000-8000-000000000101"]
    reader = env.readers["alpha_reader"]
    exercise_id = uuid4()
    lesson_id = uuid4()
    now = datetime.now(UTC)
    with Session(env.engine) as db:
        course = db.get(Course, course_id)
        assert course is not None
        author = db.scalar(
            select(Subject)
            .join(Membership, Membership.subject_id == Subject.id)
            .where(Membership.org_id == course.org_id, Membership.role == "author")
            .limit(1)
        )
        assert author is not None
        author_id = author.id
        author_login = author.login
        author_display_name = author.display_name
        db.add(
            Entitlement(
                org_id=course.org_id,
                subject_id=reader.id,
                resource_type="course",
                resource_id=course_id,
                edition_id=course.edition_id,
                capabilities=["lesson.read"],
                offer_snapshot={"synthetic": True, "fixture_id": "t10-attempts"},
                version_policy="current",
                version=1,
            )
        )
        db.add(
            Lesson(
                id=lesson_id,
                org_id=course.org_id,
                course_id=course.id,
                revision=1,
                title="Synthetic exercise lesson",
                body_markdown="Техническая фикстура; не учебный материал.",
                order_index=0,
                is_published=True,
                is_synthetic=True,
            )
        )
        db.flush()
        db.add(
            Exercise(
                id=exercise_id,
                org_id=course.org_id,
                course_id=course.id,
                lesson_id=lesson_id,
                current_revision=1,
                is_published=True,
                is_synthetic=True,
            )
        )
        db.add(
            ExerciseRevision(
                exercise_id=exercise_id,
                revision=1,
                org_id=course.org_id,
                course_id=course.id,
                kind=kind,
                prompt="Какой вариант соответствует синтетическому условию?",
                options=[
                    {"id": "correct", "text": "Синтетический вариант A"},
                    {"id": "other", "text": "Синтетический вариант B"},
                ],
                sample=(
                    "Синтетический пример с намеренной ошибкой." if kind == "find_error" else None
                ),
                rubric={
                    "required_concepts": ["private rubric sentinel"],
                    "common_errors": ["private grading note sentinel"],
                },
                answer_key={
                    "expected_option_id": "correct",
                    "acceptable_answer": "private answer key sentinel",
                },
                state="published",
                created_by=author.id,
                approved_by=author.id,
                approval_label="Synthetic fixture reviewer",
                approved_at=now,
                published_at=now,
            )
        )
        db.commit()
    author_stub = Subject(
        id=author_id,
        login=author_login,
        display_name=author_display_name,
        is_active=True,
    )
    return SeededExercise(exercise_id, lesson_id, author_stub, reader)


def test_exercise_and_attempt_tables_exist_after_migrations(
    retrieval_schema: RetrievalTestEnv,
) -> None:
    tables = set(inspect(retrieval_schema.engine).get_table_names())
    assert {
        "learning_exercises",
        "learning_exercise_revisions",
        "learning_attempts",
        "learning_attempt_feedback",
    } <= tables


@pytest.mark.anyio
async def test_public_exercise_json_never_contains_answer_key_or_rubric(
    retrieval_schema: RetrievalTestEnv,
) -> None:
    env = retrieval_schema
    seeded = _seed_exercise(env)
    async with authenticated_client(env, seeded.reader) as client:
        response = await client.get(f"/api/v1/exercises/{seeded.exercise_id}")

    assert response.status_code == 200
    payload = response.json()
    serialized = response.text
    assert payload["id"] == str(seeded.exercise_id)
    assert payload["revision"] == 1
    assert payload["kind"] == "self_check"
    assert payload["synthetic"] is True
    assert {"answer_key", "expected_answer", "rubric", "correct_option"}.isdisjoint(payload)
    assert "private rubric sentinel" not in serialized
    assert "private grading note sentinel" not in serialized
    assert "private answer key sentinel" not in serialized


@pytest.mark.anyio
async def test_self_check_attempt_is_durable_immutable_and_idempotent(
    retrieval_schema: RetrievalTestEnv,
) -> None:
    env = retrieval_schema
    seeded = _seed_exercise(env)
    idempotency_key = str(uuid4())
    payload = {"exercise_revision": 1, "answer": "correct", "share_with_author": False}
    async with authenticated_client(env, seeded.reader) as client:
        csrf = (await client.get("/api/v1/auth/csrf")).json()["token"]
        headers = {
            "Origin": "http://sokrat.test",
            "X-CSRF-Token": csrf,
            "Idempotency-Key": idempotency_key,
        }
        first = await client.post(
            f"/api/v1/exercises/{seeded.exercise_id}/attempts", headers=headers, json=payload
        )
        replay = await client.post(
            f"/api/v1/exercises/{seeded.exercise_id}/attempts", headers=headers, json=payload
        )
        conflict = await client.post(
            f"/api/v1/exercises/{seeded.exercise_id}/attempts",
            headers=headers,
            json={**payload, "answer": "other"},
        )

    assert first.status_code == 201
    assert replay.status_code == 201
    assert replay.json() == first.json()
    assert conflict.status_code == 409
    result = first.json()
    assert result["status"] == "evaluated"
    assert result["submitted_answer"] == "correct"
    assert result["feedback"]["reviewer_type"] == "deterministic"
    with Session(env.engine) as db:
        attempt = db.get(Attempt, UUID(result["id"]))
        assert attempt is not None
        assert attempt.answer == "correct"
        assert db.query(AttemptFeedback).filter_by(attempt_id=attempt.id).count() == 1


@pytest.mark.anyio
async def test_latest_attempt_is_owner_scoped_and_restores_the_saved_response(
    retrieval_schema: RetrievalTestEnv,
) -> None:
    env = retrieval_schema
    seeded = _seed_exercise(env)
    with Session(env.engine) as db:
        course = db.get(Course, env.course_ids["00000000-0000-4000-8000-000000000101"])
        assert course is not None
        db.add(
            Entitlement(
                org_id=course.org_id,
                subject_id=seeded.author.id,
                resource_type="course",
                resource_id=course.id,
                edition_id=course.edition_id,
                capabilities=["lesson.read"],
                offer_snapshot={"synthetic": True, "fixture_id": "t10-latest-attempt"},
                version_policy="current",
                version=1,
            )
        )
        db.commit()

    async with authenticated_client(env, seeded.reader) as learner:
        empty = await learner.get(f"/api/v1/exercises/{seeded.exercise_id}/attempts/latest")
        csrf = (await learner.get("/api/v1/auth/csrf")).json()["token"]
        submitted = await learner.post(
            f"/api/v1/exercises/{seeded.exercise_id}/attempts",
            headers={
                "Origin": "http://sokrat.test",
                "X-CSRF-Token": csrf,
                "Idempotency-Key": str(uuid4()),
            },
            json={"exercise_revision": 1, "answer": "correct", "share_with_author": True},
        )
        restored = await learner.get(f"/api/v1/exercises/{seeded.exercise_id}/attempts/latest")

    async with authenticated_client(env, seeded.author) as other_owner:
        not_owned = await other_owner.get(f"/api/v1/exercises/{seeded.exercise_id}/attempts/latest")

    assert empty.status_code == 200 and empty.json() is None
    assert submitted.status_code == 201
    assert restored.status_code == 200
    assert restored.json()["id"] == submitted.json()["id"]
    assert restored.json()["submitted_answer"] == "correct"
    assert restored.json()["shared_with_author"] is True
    assert not_owned.status_code == 200 and not_owned.json() is None


def test_attempt_evaluation_resumes_after_durable_commit_failure(
    retrieval_schema: RetrievalTestEnv, monkeypatch: pytest.MonkeyPatch
) -> None:
    env = retrieval_schema
    seeded = _seed_exercise(env)
    idempotency_key = uuid4()
    dto = AttemptInput(exercise_revision=1, answer="correct")
    evaluate = attempts_module._evaluate_self_check

    def fail_after_submission_commit(
        db: Session, attempt: Attempt, revision: ExerciseRevision
    ) -> None:
        raise RuntimeError("synthetic evaluator interruption")

    monkeypatch.setattr(attempts_module, "_evaluate_self_check", fail_after_submission_commit)
    with Session(env.engine) as db, pytest.raises(RuntimeError, match="synthetic evaluator"):
        attempts_module.submit_attempt(db, seeded.reader, seeded.exercise_id, dto, idempotency_key)

    with Session(env.engine) as db:
        durable = db.scalar(select(Attempt).where(Attempt.idempotency_key == idempotency_key))
        assert durable is not None
        assert durable.status == "submitted"
        assert db.query(AttemptFeedback).filter_by(attempt_id=durable.id).count() == 0

    monkeypatch.setattr(attempts_module, "_evaluate_self_check", evaluate)
    with Session(env.engine) as db:
        resumed = attempts_module.submit_attempt(
            db, seeded.reader, seeded.exercise_id, dto, idempotency_key
        )

    assert resumed.status == "evaluated"
    assert resumed.feedback is not None
    assert resumed.feedback.reviewer_type == "deterministic"


@pytest.mark.anyio
async def test_teach_back_is_awaiting_review_when_no_qualified_evaluator_is_available(
    retrieval_schema: RetrievalTestEnv,
) -> None:
    env = retrieval_schema
    seeded = _seed_exercise(env, kind="teach_back")
    async with authenticated_client(env, seeded.reader) as client:
        csrf = (await client.get("/api/v1/auth/csrf")).json()["token"]
        response = await client.post(
            f"/api/v1/exercises/{seeded.exercise_id}/attempts",
            headers={
                "Origin": "http://sokrat.test",
                "X-CSRF-Token": csrf,
                "Idempotency-Key": str(uuid4()),
            },
            json={"exercise_revision": 1, "answer": "Synthetic explanation."},
        )

    assert response.status_code == 201
    assert response.json()["status"] == "awaiting_review"
    assert response.json()["feedback"] is None
    assert response.json()["submitted_answer"] == "Synthetic explanation."


@pytest.mark.anyio
async def test_find_error_public_exercise_contains_an_explicit_sample(
    retrieval_schema: RetrievalTestEnv,
) -> None:
    env = retrieval_schema
    seeded = _seed_exercise(env, kind="find_error")
    async with authenticated_client(env, seeded.reader) as client:
        response = await client.get(f"/api/v1/exercises/{seeded.exercise_id}")

    assert response.status_code == 200
    assert response.json()["sample"] == "Синтетический пример с намеренной ошибкой."


@pytest.mark.anyio
async def test_author_feedback_is_append_only_and_requires_explicit_sharing(
    retrieval_schema: RetrievalTestEnv,
) -> None:
    env = retrieval_schema
    seeded = _seed_exercise(env)
    async with authenticated_client(env, seeded.reader) as learner:
        csrf = (await learner.get("/api/v1/auth/csrf")).json()["token"]
        accepted = await learner.post(
            f"/api/v1/exercises/{seeded.exercise_id}/attempts",
            headers={
                "Origin": "http://sokrat.test",
                "X-CSRF-Token": csrf,
                "Idempotency-Key": str(uuid4()),
            },
            json={"exercise_revision": 1, "answer": "correct", "share_with_author": True},
        )
    assert accepted.status_code == 201
    attempt_id = accepted.json()["id"]

    async with authenticated_client(env, seeded.author) as author:
        visible = await author.get("/api/v1/author/attempts")
        assert visible.status_code == 200
        assert [item["id"] for item in visible.json()["items"]] == [attempt_id]
        csrf = (await author.get("/api/v1/auth/csrf")).json()["token"]
        first = await author.post(
            f"/api/v1/author/attempts/{attempt_id}/reviews",
            headers={"Origin": "http://sokrat.test", "X-CSRF-Token": csrf},
            json={"assessment": "Synthetic human note one.", "expected_version": 0},
        )
        second = await author.post(
            f"/api/v1/author/attempts/{attempt_id}/reviews",
            headers={"Origin": "http://sokrat.test", "X-CSRF-Token": csrf},
            json={"assessment": "Synthetic human correction two.", "expected_version": 1},
        )

    assert first.status_code == 201
    assert second.status_code == 201
    assert second.json()["text"] == "Synthetic human correction two."
    with Session(env.engine) as db:
        attempt = db.get(Attempt, UUID(attempt_id))
        assert attempt is not None and attempt.review_version == 2
        history = db.scalars(
            select(AttemptFeedback)
            .where(AttemptFeedback.attempt_id == attempt.id)
            .order_by(AttemptFeedback.created_at, AttemptFeedback.id)
        ).all()
        assert [item.text for item in history] == [
            "Ответ принят и совпал с целевым вариантом.",
            "Synthetic human note one.",
            "Synthetic human correction two.",
        ]


@pytest.mark.anyio
async def test_unshared_attempt_is_hidden_from_author(
    retrieval_schema: RetrievalTestEnv,
) -> None:
    env = retrieval_schema
    seeded = _seed_exercise(env)
    async with authenticated_client(env, seeded.reader) as learner:
        csrf = (await learner.get("/api/v1/auth/csrf")).json()["token"]
        accepted = await learner.post(
            f"/api/v1/exercises/{seeded.exercise_id}/attempts",
            headers={
                "Origin": "http://sokrat.test",
                "X-CSRF-Token": csrf,
                "Idempotency-Key": str(uuid4()),
            },
            json={"exercise_revision": 1, "answer": "correct"},
        )
    assert accepted.status_code == 201

    async with authenticated_client(env, seeded.author) as author:
        visible = await author.get("/api/v1/author/attempts")
        csrf = (await author.get("/api/v1/auth/csrf")).json()["token"]
        denied = await author.post(
            f"/api/v1/author/attempts/{accepted.json()['id']}/reviews",
            headers={"Origin": "http://sokrat.test", "X-CSRF-Token": csrf},
            json={"assessment": "Must stay private.", "expected_version": 0},
        )

    assert visible.status_code == 200 and visible.json()["items"] == []
    assert denied.status_code == 404


@pytest.mark.anyio
async def test_draft_exercise_revision_keeps_published_attempts_current(
    retrieval_schema: RetrievalTestEnv,
) -> None:
    env = retrieval_schema
    seeded = _seed_exercise(env)
    async with authenticated_client(env, seeded.author) as author:
        csrf = (await author.get("/api/v1/auth/csrf")).json()["token"]
        updated = await author.patch(
            f"/api/v1/author/exercises/{seeded.exercise_id}",
            headers={"Origin": "http://sokrat.test", "X-CSRF-Token": csrf},
            json={
                "lesson_id": str(seeded.lesson_id),
                "kind": "self_check",
                "prompt": "Synthetic revised prompt.",
                "options": [
                    {"id": "correct", "text": "Synthetic option A"},
                    {"id": "other", "text": "Synthetic option B"},
                ],
                "sample": None,
                "rubric": {
                    "expected_option_id": "correct",
                    "required_concepts": ["synthetic"],
                    "common_errors": [],
                },
                "expected_version": 1,
            },
        )
    assert updated.status_code == 200
    assert updated.json()["revision"] == 2
    assert updated.json()["state"] == "draft"
    assert updated.json()["approved_by"] is None
    assert updated.json()["approval_label"] is None
    assert updated.json()["approved_at"] is None
    assert updated.json()["published_at"] is None
    assert "rubric" not in updated.json()

    async with authenticated_client(env, seeded.reader) as learner:
        csrf = (await learner.get("/api/v1/auth/csrf")).json()["token"]
        draft_revision = await learner.post(
            f"/api/v1/exercises/{seeded.exercise_id}/attempts",
            headers={
                "Origin": "http://sokrat.test",
                "X-CSRF-Token": csrf,
                "Idempotency-Key": str(uuid4()),
            },
            json={"exercise_revision": 2, "answer": "correct"},
        )
        published_revision = await learner.post(
            f"/api/v1/exercises/{seeded.exercise_id}/attempts",
            headers={
                "Origin": "http://sokrat.test",
                "X-CSRF-Token": csrf,
                "Idempotency-Key": str(uuid4()),
            },
            json={"exercise_revision": 1, "answer": "correct"},
        )
    assert draft_revision.status_code == 409
    assert published_revision.status_code == 201
