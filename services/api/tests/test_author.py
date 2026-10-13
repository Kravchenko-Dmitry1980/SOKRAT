"""PostgreSQL HTTP tests for author publishing, teacher handoff, and admin scope."""

from __future__ import annotations

import json
from typing import NamedTuple
from uuid import UUID, uuid4

import pytest
from pydantic import ValidationError
from sqlalchemy import func, select
from sqlalchemy.orm import Session
from test_retrieval import (
    SYNTHETIC_PASSWORD,
    RetrievalTestEnv,
    authenticated_client,
)

from sokrat.modules.access.models import AccessOffer, AuditEvent, Entitlement
from sokrat.modules.content.models import Course, Publication
from sokrat.modules.identity.models import Membership, Organization, RoleAssignment, Subject
from sokrat.modules.identity.service import hash_password
from sokrat.modules.learning.models import ExerciseRevision, Lesson
from sokrat.modules.learning.schemas import ExerciseRubric

pytest_plugins = ("test_retrieval",)

ORIGIN = "http://sokrat.test"


def test_rubric_aggregate_text_is_bounded() -> None:
    with pytest.raises(ValidationError):
        ExerciseRubric(
            expected_option_id=None,
            acceptable_answer=None,
            required_concepts=["a" * 1000 for _ in range(11)],
            common_errors=["b" * 1000 for _ in range(10)],
        )


class SeededAccounts(NamedTuple):
    author: Subject
    reviewer: Subject
    admin: Subject


def _seed_subjects(env: RetrievalTestEnv, course_id: UUID) -> SeededAccounts:
    with Session(env.engine) as db:
        course = db.get(Course, course_id)
        assert course is not None
        owner = db.scalar(
            select(Subject)
            .join(Membership, Membership.subject_id == Subject.id)
            .where(Membership.org_id == course.org_id, Membership.role == "author")
            .order_by(Subject.id)
            .limit(1)
        )
        assert owner is not None

        def add_account(role: str, suffix: str) -> Subject:
            account = Subject(
                login=f"t12-{suffix}-{uuid4().hex[:8]}@example.test",
                display_name=f"Synthetic {suffix}",
                password_hash=hash_password(SYNTHETIC_PASSWORD),
                is_active=True,
                assignments=[RoleAssignment(role=role)],
            )
            db.add(account)
            db.flush()
            db.add(Membership(org_id=course.org_id, subject_id=account.id, role=role))
            return account

        reviewer = add_account("author", "reviewer")
        admin = add_account("admin", "admin")
        db.commit()
        db.refresh(owner)
        db.refresh(reviewer)
        db.refresh(admin)
        return SeededAccounts(owner, reviewer, admin)


async def _write_headers(client) -> dict[str, str]:
    csrf = (await client.get("/api/v1/auth/csrf")).json()["token"]
    return {"Origin": ORIGIN, "X-CSRF-Token": csrf}


def _course_payload(env: RetrievalTestEnv, course_id: UUID) -> dict[str, object]:
    return {
        "title": "Synthetic draft course",
        "edition_id": str(env.edition_ids[str(course_id)]),
        "expected_version": 0,
    }


@pytest.mark.anyio
async def test_course_draft_requires_a_human_review_before_publication(
    retrieval_schema: RetrievalTestEnv,
) -> None:
    env = retrieval_schema
    course_id = env.course_ids["00000000-0000-4000-8000-000000000101"]
    subjects = _seed_subjects(env, course_id)

    async with authenticated_client(env, subjects.author) as author:
        headers = await _write_headers(author)
        created = await author.post(
            "/api/v1/author/courses", headers=headers, json=_course_payload(env, course_id)
        )
        assert created.status_code == 201
        draft = created.json()
        assert draft["state"] == "draft"
        assert draft["revision"] == 1
        with Session(env.engine) as db:
            stored = db.get(Course, UUID(draft["id"]))
            assert stored is not None and stored.is_published is False

        approve_headers = await _write_headers(author)
        self_approval = await author.post(
            f"/api/v1/author/publications/{draft['publication_id']}/approve",
            headers=approve_headers,
            json={
                "reviewer_attestation": "Проверил синтетический черновик лично.",
                "expected_version": 1,
            },
        )
        assert self_approval.status_code == 403

    async with authenticated_client(env, subjects.reviewer) as reviewer:
        headers = await _write_headers(reviewer)
        approved = await reviewer.post(
            f"/api/v1/author/publications/{draft['publication_id']}/approve",
            headers=headers,
            json={
                "reviewer_attestation": "Проверил синтетический черновик лично.",
                "expected_version": 1,
            },
        )
        assert approved.status_code == 200
        assert approved.json()["state"] == "approved"
    async with authenticated_client(env, subjects.author) as author:
        headers = await _write_headers(author)
        published = await author.post(
            f"/api/v1/author/publications/{draft['publication_id']}/publish",
            headers=headers,
            json={"expected_version": 1},
        )
        assert published.status_code == 200
        assert published.json()["state"] == "published"

    with Session(env.engine) as db:
        stored = db.get(Course, UUID(draft["id"]))
        assert stored is not None and stored.is_published is True
        publication = db.get(Publication, UUID(draft["publication_id"]))
        assert publication is not None
        assert publication.approved_by == subjects.reviewer.id
        assert publication.approved_at is not None
        assert publication.published_at is not None


@pytest.mark.anyio
async def test_second_author_cannot_edit_another_authors_course(
    retrieval_schema: RetrievalTestEnv,
) -> None:
    env = retrieval_schema
    course_id = env.course_ids["00000000-0000-4000-8000-000000000101"]
    subjects = _seed_subjects(env, course_id)
    async with authenticated_client(env, subjects.author) as author:
        created = await author.post(
            "/api/v1/author/courses",
            headers=await _write_headers(author),
            json=_course_payload(env, course_id),
        )
        assert created.status_code == 201
    payload = _course_payload(env, course_id)
    payload["expected_version"] = 1
    async with authenticated_client(env, subjects.reviewer) as reviewer:
        response = await reviewer.patch(
            f"/api/v1/author/courses/{created.json()['id']}",
            headers=await _write_headers(reviewer),
            json=payload,
        )
    assert response.status_code == 404


@pytest.mark.anyio
async def test_exercise_edit_creates_unpublished_revision_without_hiding_published_one(
    retrieval_schema: RetrievalTestEnv,
) -> None:
    env = retrieval_schema
    course_id = env.course_ids["00000000-0000-4000-8000-000000000101"]
    subjects = _seed_subjects(env, course_id)
    reader = env.readers["alpha_reader"]
    lesson_id = uuid4()
    with Session(env.engine) as db:
        course = db.get(Course, course_id)
        assert course is not None
        db.add(
            Lesson(
                id=lesson_id,
                org_id=course.org_id,
                course_id=course.id,
                revision=1,
                title="Synthetic published lesson",
                body_markdown="Synthetic authoring fixture only.",
                order_index=0,
                is_published=True,
                is_synthetic=True,
            )
        )
        db.add(
            Entitlement(
                org_id=course.org_id,
                subject_id=reader.id,
                resource_type="course",
                resource_id=course.id,
                edition_id=None,
                capabilities=["lesson.read"],
                offer_snapshot={"synthetic": True, "fixture_id": "t12-exercise-publish"},
                version_policy="current",
                version=1,
            )
        )
        db.commit()

    original_prompt = "Исходная публичная версия задания?"
    async with authenticated_client(env, subjects.author) as author:
        draft_response = await author.post(
            "/api/v1/author/exercises",
            headers=await _write_headers(author),
            json={
                "lesson_id": str(lesson_id),
                "kind": "self_check",
                "prompt": original_prompt,
                "options": [
                    {"id": "yes", "text": "Синтетический вариант A"},
                    {"id": "no", "text": "Синтетический вариант B"},
                ],
                "sample": None,
                "rubric": {
                    "expected_option_id": "yes",
                    "acceptable_answer": None,
                    "required_concepts": ["synthetic required concept"],
                    "common_errors": [],
                },
                "expected_version": 0,
            },
        )
        assert draft_response.status_code == 201
        draft = draft_response.json()
        unpublished = await author.get(f"/api/v1/exercises/{draft['id']}")
        assert unpublished.status_code == 404

    async with authenticated_client(env, subjects.reviewer) as reviewer:
        approved = await reviewer.post(
            f"/api/v1/author/publications/{draft['publication_id']}/approve",
            headers=await _write_headers(reviewer),
            json={
                "reviewer_attestation": "Проверил эту синтетическую редакцию.",
                "expected_version": 1,
            },
        )
        assert approved.status_code == 200

    async with authenticated_client(env, subjects.author) as author:
        published = await author.post(
            f"/api/v1/author/publications/{draft['publication_id']}/publish",
            headers=await _write_headers(author),
            json={"expected_version": 1},
        )
        assert published.status_code == 200
        changed = await author.patch(
            f"/api/v1/author/exercises/{draft['id']}",
            headers=await _write_headers(author),
            json={
                "lesson_id": str(lesson_id),
                "kind": "self_check",
                "prompt": "ЧЕРНОВИК_НЕ_ПОКАЗЫВАТЬ_ЧИТАТЕЛЮ",
                "options": [
                    {"id": "yes", "text": "Синтетический вариант A"},
                    {"id": "no", "text": "Синтетический вариант B"},
                ],
                "sample": None,
                "rubric": {
                    "expected_option_id": "yes",
                    "acceptable_answer": None,
                    "required_concepts": ["private new revision"],
                    "common_errors": [],
                },
                "expected_version": 1,
            },
        )
        assert changed.status_code == 200
        assert changed.json()["revision"] == 2
        assert changed.json()["state"] == "draft"
        unpublished_revision = await author.post(
            f"/api/v1/author/publications/{changed.json()['publication_id']}/publish",
            headers=await _write_headers(author),
            json={"expected_version": 2},
        )
        assert unpublished_revision.status_code == 409

    async with authenticated_client(env, subjects.reviewer) as reviewer:
        approved_revision = await reviewer.post(
            f"/api/v1/author/publications/{changed.json()['publication_id']}/approve",
            headers=await _write_headers(reviewer),
            json={
                "reviewer_attestation": "Проверил новую синтетическую редакцию отдельно.",
                "expected_version": 2,
            },
        )
        assert approved_revision.status_code == 200

    async with authenticated_client(env, subjects.author) as author:
        published_revision = await author.post(
            f"/api/v1/author/publications/{changed.json()['publication_id']}/publish",
            headers=await _write_headers(author),
            json={"expected_version": 2},
        )
        assert published_revision.status_code == 200

    async with authenticated_client(env, reader) as learner:
        visible = await learner.get(f"/api/v1/exercises/{draft['id']}")
        csrf = (await learner.get("/api/v1/auth/csrf")).json()["token"]
        stale_attempt = await learner.post(
            f"/api/v1/exercises/{draft['id']}/attempts",
            headers={
                "Origin": "http://sokrat.test",
                "X-CSRF-Token": csrf,
                "Idempotency-Key": str(uuid4()),
            },
            json={"exercise_revision": 1, "answer": "yes"},
        )
        current_attempt = await learner.post(
            f"/api/v1/exercises/{draft['id']}/attempts",
            headers={
                "Origin": "http://sokrat.test",
                "X-CSRF-Token": csrf,
                "Idempotency-Key": str(uuid4()),
            },
            json={"exercise_revision": 2, "answer": "yes"},
        )

    assert visible.status_code == 200
    assert visible.json()["revision"] == 2
    assert visible.json()["prompt"] == "ЧЕРНОВИК_НЕ_ПОКАЗЫВАТЬ_ЧИТАТЕЛЮ"
    assert stale_attempt.status_code == 409
    assert current_attempt.status_code == 201
    with Session(env.engine) as db:
        course = db.get(Course, course_id)
        assert course is not None
        assert (
            db.scalar(
                select(ExerciseRevision.prompt).where(
                    ExerciseRevision.exercise_id == UUID(draft["id"]),
                    ExerciseRevision.revision == 1,
                )
            )
            == original_prompt
        )


@pytest.mark.anyio
async def test_author_rubric_item_limits_reject_before_revision_write(
    retrieval_schema: RetrievalTestEnv,
) -> None:
    env = retrieval_schema
    course_id = env.course_ids["00000000-0000-4000-8000-000000000101"]
    subjects = _seed_subjects(env, course_id)
    lesson_id = uuid4()
    with Session(env.engine) as db:
        course = db.get(Course, course_id)
        assert course is not None
        db.add(
            Lesson(
                id=lesson_id,
                org_id=course.org_id,
                course_id=course.id,
                revision=1,
                title="Synthetic T12 lesson",
                body_markdown="Synthetic test fixture only.",
                order_index=0,
                is_published=False,
                is_synthetic=True,
            )
        )
        db.commit()

    with Session(env.engine) as db:
        before = db.scalar(select(func.count()).select_from(ExerciseRevision))
    async with authenticated_client(env, subjects.author) as author:
        response = await author.post(
            "/api/v1/author/exercises",
            headers=await _write_headers(author),
            json={
                "lesson_id": str(lesson_id),
                "kind": "teach_back",
                "prompt": "Synthetic prompt",
                "options": [],
                "sample": None,
                "rubric": {
                    "expected_option_id": None,
                    "acceptable_answer": None,
                    "required_concepts": ["x" * 2001],
                    "common_errors": [],
                },
                "expected_version": 0,
            },
        )
    assert response.status_code == 422
    with Session(env.engine) as db:
        after = db.scalar(select(func.count()).select_from(ExerciseRevision))
    assert after == before


@pytest.mark.anyio
async def test_author_json_body_limit_rejects_oversize_before_course_write(
    retrieval_schema: RetrievalTestEnv,
) -> None:
    env = retrieval_schema
    course_id = env.course_ids["00000000-0000-4000-8000-000000000101"]
    subjects = _seed_subjects(env, course_id)
    with Session(env.engine) as db:
        before = db.scalar(select(func.count()).select_from(Course))
    payload = _course_payload(env, course_id)
    payload["title"] = "x" * (256 * 1024)
    body = json.dumps(payload).encode("utf-8")
    async with authenticated_client(env, subjects.author) as author:
        headers = await _write_headers(author)
        headers["Content-Type"] = "application/json"
        response = await author.post("/api/v1/author/courses", headers=headers, content=body)
    assert response.status_code == 413
    with Session(env.engine) as db:
        after = db.scalar(select(func.count()).select_from(Course))
    assert after == before


@pytest.mark.anyio
async def test_admin_offer_version_does_not_rewrite_issued_entitlement_snapshot(
    retrieval_schema: RetrievalTestEnv,
) -> None:
    env = retrieval_schema
    course_id = env.course_ids["00000000-0000-4000-8000-000000000101"]
    subjects = _seed_subjects(env, course_id)
    reader = env.readers["alpha_reader"]
    with Session(env.engine) as db:
        course = db.get(Course, course_id)
        assert course is not None
        offer = AccessOffer(
            org_id=course.org_id,
            title="Synthetic reader offer v1",
            version=1,
            resource_type="course",
            resource_id=course.id,
            edition_id=None,
            capabilities=["lesson.read"],
            access_duration_days=30,
            terms_text="Synthetic terms v1",
            is_active=True,
        )
        db.add(offer)
        db.commit()
        offer_id = offer.id

    async with authenticated_client(env, subjects.admin) as admin:
        headers = await _write_headers(admin)
        headers["Idempotency-Key"] = str(uuid4())
        grant_payload = {"subject_id": str(reader.id), "offer_id": str(offer_id)}
        granted = await admin.post(
            "/api/v1/admin/entitlements",
            headers=headers,
            json=grant_payload,
        )
        assert granted.status_code == 201
        duplicate = await admin.post(
            "/api/v1/admin/entitlements", headers=headers, json=grant_payload
        )
        assert duplicate.status_code == 201
        assert duplicate.json()["id"] == granted.json()["id"]
        updated = await admin.patch(
            f"/api/v1/admin/offers/{offer_id}",
            headers=headers,
            json={
                "title": "Synthetic reader offer v2",
                "capabilities": ["lesson.read"],
                "access_duration_days": 60,
                "terms_text": "Synthetic terms v2",
                "is_active": True,
                "expected_version": 1,
            },
        )
        assert updated.status_code == 200
        assert updated.json()["version"] == 2

    with Session(env.engine) as db:
        entitlement = db.get(Entitlement, UUID(granted.json()["id"]))
        assert entitlement is not None
        assert entitlement.offer_snapshot["offer_version"] == 1
        assert entitlement.offer_snapshot["terms_text"] == "Synthetic terms v1"


@pytest.mark.anyio
async def test_admin_can_list_only_published_resources_in_its_organization(
    retrieval_schema: RetrievalTestEnv,
) -> None:
    env = retrieval_schema
    course_id = env.course_ids["00000000-0000-4000-8000-000000000101"]
    foreign_course_id = env.course_ids["00000000-0000-4000-8000-000000000102"]
    subjects = _seed_subjects(env, course_id)

    async with authenticated_client(env, subjects.admin) as admin:
        response = await admin.get("/api/v1/admin/resources")

    assert response.status_code == 200
    items = response.json()["items"]
    assert any(
        item["resource_type"] == "course" and item["resource_id"] == str(course_id)
        for item in items
    )
    assert not any(item["resource_id"] == str(foreign_course_id) for item in items)


@pytest.mark.anyio
async def test_non_admin_cannot_list_offer_resources(retrieval_schema: RetrievalTestEnv) -> None:
    env = retrieval_schema
    course_id = env.course_ids["00000000-0000-4000-8000-000000000101"]
    subjects = _seed_subjects(env, course_id)

    async with authenticated_client(env, subjects.reviewer) as reviewer:
        response = await reviewer.get("/api/v1/admin/resources")

    assert response.status_code == 403


@pytest.mark.anyio
async def test_admin_creates_an_inactive_offer_with_idempotent_retry(
    retrieval_schema: RetrievalTestEnv,
) -> None:
    env = retrieval_schema
    course_id = env.course_ids["00000000-0000-4000-8000-000000000101"]
    subjects = _seed_subjects(env, course_id)
    payload = {
        "title": "Synthetic lesson offer",
        "resource_type": "course",
        "resource_id": str(course_id),
        "edition_id": None,
        "capabilities": ["lesson.read"],
        "access_duration_days": 30,
        "terms_text": "Synthetic test terms only.",
    }

    async with authenticated_client(env, subjects.admin) as admin:
        headers = await _write_headers(admin)
        headers["Idempotency-Key"] = str(uuid4())
        first = await admin.post("/api/v1/admin/offers", headers=headers, json=payload)
        retry = await admin.post("/api/v1/admin/offers", headers=headers, json=payload)
        changed = await admin.post(
            "/api/v1/admin/offers",
            headers=headers,
            json={**payload, "title": "Different offer"},
        )

    assert first.status_code == 201
    assert retry.status_code == 201
    assert retry.json()["id"] == first.json()["id"]
    assert changed.status_code == 409
    assert first.json()["version"] == 1
    assert first.json()["is_active"] is False
    assert first.json()["resource_type"] == "course"
    assert first.json()["resource_id"] == str(course_id)
    with Session(env.engine) as db:
        audit_rows = db.scalars(
            select(AuditEvent).where(
                AuditEvent.event_type == "AccessOfferCreated",
                AuditEvent.resource_id == UUID(first.json()["id"]),
            )
        ).all()
    assert len(audit_rows) == 1


@pytest.mark.anyio
async def test_admin_cannot_create_an_offer_for_a_foreign_course(
    retrieval_schema: RetrievalTestEnv,
) -> None:
    env = retrieval_schema
    course_id = env.course_ids["00000000-0000-4000-8000-000000000101"]
    foreign_course_id = env.course_ids["00000000-0000-4000-8000-000000000102"]
    subjects = _seed_subjects(env, course_id)
    payload = {
        "title": "Synthetic foreign offer",
        "resource_type": "course",
        "resource_id": str(foreign_course_id),
        "edition_id": None,
        "capabilities": ["lesson.read"],
        "access_duration_days": 30,
        "terms_text": "Synthetic test terms only.",
    }

    async with authenticated_client(env, subjects.admin) as admin:
        headers = await _write_headers(admin)
        headers["Idempotency-Key"] = str(uuid4())
        response = await admin.post("/api/v1/admin/offers", headers=headers, json=payload)

    assert response.status_code == 404


@pytest.mark.anyio
async def test_admin_idempotent_replay_does_not_disclose_entitlement_after_org_move(
    retrieval_schema: RetrievalTestEnv,
) -> None:
    env = retrieval_schema
    course_id = env.course_ids["00000000-0000-4000-8000-000000000101"]
    subjects = _seed_subjects(env, course_id)
    reader = env.readers["alpha_reader"]
    with Session(env.engine) as db:
        course = db.get(Course, course_id)
        assert course is not None
        offer = AccessOffer(
            org_id=course.org_id,
            title="Synthetic organization-scoped offer",
            version=1,
            resource_type="course",
            resource_id=course.id,
            edition_id=None,
            capabilities=["lesson.read"],
            access_duration_days=30,
            terms_text="Synthetic organization-scoped terms",
            is_active=True,
        )
        db.add(offer)
        db.commit()
        offer_id = offer.id
        original_org_id = course.org_id

    idempotency_key = str(uuid4())
    grant_payload = {"subject_id": str(reader.id), "offer_id": str(offer_id)}
    async with authenticated_client(env, subjects.admin) as admin:
        headers = await _write_headers(admin)
        headers["Idempotency-Key"] = idempotency_key
        granted = await admin.post(
            "/api/v1/admin/entitlements", headers=headers, json=grant_payload
        )
        replay = await admin.post("/api/v1/admin/entitlements", headers=headers, json=grant_payload)
        assert granted.status_code == 201
        assert replay.status_code == 201
        assert replay.json()["id"] == granted.json()["id"]
        assert replay.json()["resource_id"] == granted.json()["resource_id"]

        with Session(env.engine) as db:
            old_membership = db.get(Membership, (original_org_id, subjects.admin.id, "admin"))
            assert old_membership is not None
            db.delete(old_membership)
            next_org = Organization(
                slug=f"synthetic-moved-{uuid4().hex}", name="Synthetic second organization"
            )
            db.add(next_org)
            db.flush()
            db.add(Membership(org_id=next_org.id, subject_id=subjects.admin.id, role="admin"))
            db.commit()

        moved_replay = await admin.post(
            "/api/v1/admin/entitlements", headers=headers, json=grant_payload
        )

    assert moved_replay.status_code in {404, 409}
    assert moved_replay.json().get("id") != granted.json()["id"]


@pytest.mark.anyio
async def test_author_cannot_read_or_change_admin_offers(
    retrieval_schema: RetrievalTestEnv,
) -> None:
    env = retrieval_schema
    course_id = env.course_ids["00000000-0000-4000-8000-000000000101"]
    subjects = _seed_subjects(env, course_id)
    async with authenticated_client(env, subjects.author) as author:
        response = await author.get("/api/v1/admin/offers")
    assert response.status_code == 403
