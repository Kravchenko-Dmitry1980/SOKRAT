"""Opt-in local demo fixture stays synthetic, tenant-scoped, and access-neutral."""

from __future__ import annotations

import hashlib
from datetime import UTC, datetime
from uuid import uuid4

from argon2 import PasswordHasher
from pypdf import PdfReader
from sqlalchemy import select
from sqlalchemy.orm import Session
from test_access import AccessTestEnv

from sokrat.modules.access.models import AccessOffer, ActivationCode, Entitlement
from sokrat.modules.content.models import (
    Book,
    BookEdition,
    Chapter,
    Course,
    Publication,
    SourceFragment,
)
from sokrat.modules.content.storage import PrivateObjectStorage
from sokrat.modules.content.synthetic_demo import seed_synthetic_demo
from sokrat.modules.identity.models import Membership, Organization, RoleAssignment, Subject
from sokrat.modules.learning.models import Exercise, ExerciseRevision, Lesson

pytest_plugins = ("test_access",)


def test_synthetic_demo_seed_is_admin_scoped_private_and_does_not_issue_access(
    access_schema: AccessTestEnv,
) -> None:
    seed = seed_synthetic_demo

    login = f"synthetic-demo-admin-{uuid4().hex[:8]}@example.test"
    org = Organization(slug=f"synthetic-demo-{uuid4().hex[:12]}", name="Synthetic demo org")
    admin = Subject(
        login=login,
        display_name="Synthetic demo administrator",
        password_hash=PasswordHasher().hash(uuid4().hex + uuid4().hex),
        is_active=True,
        assignments=[RoleAssignment(role="admin")],
    )
    with Session(access_schema.engine) as db:
        db.add_all([org, admin])
        db.flush()
        org_id = org.id
        admin_id = admin.id
        db.add(Membership(org_id=org_id, subject_id=admin_id, role="admin"))
        db.commit()

    result = seed(access_schema.engine, access_schema.storage_root, login)
    storage = PrivateObjectStorage(access_schema.storage_root)
    pdf_path = storage.pdf_path(result.storage_key)

    assert result.synthetic is True
    assert result.medical_content is False
    assert result.slug.startswith("synthetic-reader-demo-")
    assert pdf_path.is_file()
    assert hashlib.sha256(pdf_path.read_bytes()).hexdigest() == result.content_hash
    assert len(PdfReader(str(pdf_path)).pages) == 1

    with Session(access_schema.engine) as db:
        book = db.get(Book, result.book_id)
        edition = db.get(BookEdition, result.edition_id)
        course = db.get(Course, result.course_id)
        assert book is not None and "synthetic" in book.description.casefold()
        assert edition is not None and edition.is_published is True
        assert course is not None and course.is_published is False
        assert db.scalar(select(Chapter.id).where(Chapter.edition_id == edition.id)) is not None
        assert db.scalar(select(SourceFragment.id).where(SourceFragment.course_id == course.id))
        assert db.scalar(select(Lesson.id).where(Lesson.course_id == course.id)) is not None
        assert db.scalar(select(Exercise.id).where(Exercise.course_id == course.id)) is not None
        assert (
            db.scalar(select(Publication.id).where(Publication.resource_id == course.id))
            is not None
        )
        assert db.scalar(
            select(ExerciseRevision.exercise_id).where(ExerciseRevision.course_id == course.id)
        )
        assert db.scalar(select(AccessOffer.id).where(AccessOffer.org_id == org_id)) is None
        assert db.scalar(select(ActivationCode.id).where(ActivationCode.org_id == org_id)) is None
        assert db.scalar(select(Entitlement.id).where(Entitlement.org_id == org_id)) is None
        memberships = db.scalars(select(Membership).where(Membership.subject_id == admin_id)).all()
        assert [(item.org_id, item.role) for item in memberships] == [(org_id, "admin")]

    repeated = seed(access_schema.engine, access_schema.storage_root, login)
    assert repeated.book_id == result.book_id
    assert repeated.edition_id == result.edition_id
    assert repeated.created is False
    assert hashlib.sha256(pdf_path.read_bytes()).hexdigest() == result.content_hash

    published_at = datetime.now(UTC)
    with Session(access_schema.engine) as db:
        db.get(Course, result.course_id).is_published = True
        db.get(Lesson, result.lesson_id).is_published = True
        exercise = db.get(Exercise, result.exercise_id)
        exercise.is_published = True
        exercise.published_revision = 1
        revision = db.get(ExerciseRevision, (result.exercise_id, 1))
        revision.state = "published"
        revision.approved_by = admin_id
        revision.approval_label = "Synthetic fixture admin"
        revision.approved_at = published_at
        revision.published_at = published_at
        publications = db.scalars(
            select(Publication).where(
                Publication.resource_id.in_(
                    [result.course_id, result.lesson_id, result.exercise_id]
                )
            )
        ).all()
        for publication in publications:
            publication.state = "published"
            publication.approved_by = admin_id
            publication.approval_label = "Synthetic fixture admin"
            publication.reviewer_attestation = "SYNTHETIC TEST ONLY: isolated test state"
            publication.approved_at = published_at
            publication.published_by = admin_id
            publication.published_at = published_at
        db.commit()

    repeated_after_review = seed(access_schema.engine, access_schema.storage_root, login)
    assert repeated_after_review.created is False
    with Session(access_schema.engine) as db:
        assert db.get(Course, result.course_id).is_published is True
        assert db.get(Lesson, result.lesson_id).is_published is True
        assert db.get(Exercise, result.exercise_id).published_revision == 1
        reviewed = db.get(ExerciseRevision, (result.exercise_id, 1))
        assert reviewed.approval_label == "Synthetic fixture admin"
        assert reviewed.approved_at == published_at
        exercise_publication = db.scalar(
            select(Publication).where(
                Publication.resource_type == "exercise",
                Publication.resource_id == result.exercise_id,
            )
        )
        assert exercise_publication.state == "published"
        assert (
            exercise_publication.reviewer_attestation == "SYNTHETIC TEST ONLY: isolated test state"
        )
