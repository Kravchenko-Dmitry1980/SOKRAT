"""Idempotent seeding of the explicitly synthetic local retrieval corpus."""

from __future__ import annotations

import hashlib
import json
import secrets
import unicodedata
from dataclasses import dataclass
from uuid import NAMESPACE_URL, UUID, uuid4, uuid5

from argon2 import PasswordHasher, Type
from sqlalchemy import select, text
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session

from ...config import PROJECT_ROOT
from ..content.integrity import fragment_content_hash
from ..content.models import Book, BookEdition, Chapter, Course, Publication, SourceFragment
from ..identity.models import Membership, Organization, RoleAssignment, Subject

_SEED_LOCK_KEY = 0x534F4B524154
_FIXTURE_PATH = PROJECT_ROOT / "contracts" / "fixtures" / "synthetic_corpus.json"


class SyntheticSeedConflict(RuntimeError):
    """A fixed synthetic fixture identity already contains different data."""


@dataclass(frozen=True)
class SyntheticSeedResult:
    organizations_created: int = 0
    authors_created: int = 0
    books_created: int = 0
    editions_created: int = 0
    courses_created: int = 0
    chapters_created: int = 0
    fragments_created: int = 0
    publications_created: int = 0

    @property
    def created_total(self) -> int:
        return sum(
            (
                self.organizations_created,
                self.authors_created,
                self.books_created,
                self.editions_created,
                self.courses_created,
                self.chapters_created,
                self.fragments_created,
                self.publications_created,
            )
        )


def _load_fixture() -> dict[str, object]:
    try:
        fixture = json.loads(_FIXTURE_PATH.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as error:
        raise SyntheticSeedConflict("The synthetic retrieval fixture is unavailable.") from error
    if (
        not isinstance(fixture, dict)
        or fixture.get("synthetic") is not True
        or fixture.get("medical_content") is not False
        or not isinstance(fixture.get("courses"), list)
        or not isinstance(fixture.get("fragments"), list)
    ):
        raise SyntheticSeedConflict("The retrieval fixture is not explicitly synthetic.")
    return fixture


def _require_values(record: object, expected: dict[str, object], *, kind: str, id: UUID) -> None:
    if any(getattr(record, field) != value for field, value in expected.items()):
        raise SyntheticSeedConflict(f"Synthetic {kind} identity conflicts with fixture id {id}.")


def seed_synthetic_corpus(engine: Engine) -> SyntheticSeedResult:
    """Insert or verify the two-course public fixture without creating credentials."""
    fixture = _load_fixture()
    courses_data = fixture["courses"]
    fragments_data = fixture["fragments"]
    assert isinstance(courses_data, list)
    assert isinstance(fragments_data, list)
    counts = {
        "organizations_created": 0,
        "authors_created": 0,
        "books_created": 0,
        "editions_created": 0,
        "courses_created": 0,
        "chapters_created": 0,
        "fragments_created": 0,
        "publications_created": 0,
    }
    edition_by_course: dict[UUID, UUID] = {}
    organization_by_course: dict[UUID, UUID] = {}
    author_by_course: dict[UUID, UUID] = {}
    book_by_course: dict[UUID, UUID] = {}

    for row in courses_data:
        course_id = UUID(row["id"])
        org_id = UUID(row["organization_id"])
        author_id = UUID(row["author_id"])
        organization_by_course[course_id] = org_id
        author_by_course[course_id] = author_id
        book_by_course[course_id] = uuid5(NAMESPACE_URL, f"sokrat-synthetic-book-{course_id}")

    for row in fragments_data:
        if row.get("adversarial") is True:
            continue
        course_id = UUID(row["course_id"])
        edition_id = UUID(row["edition_id"])
        previous = edition_by_course.setdefault(course_id, edition_id)
        if previous != edition_id or course_id not in organization_by_course:
            raise SyntheticSeedConflict("Synthetic fragment scope is inconsistent.")

    with Session(engine, expire_on_commit=False) as db:
        db.execute(text("SELECT pg_advisory_xact_lock(:lock_key)"), {"lock_key": _SEED_LOCK_KEY})

        organizations: dict[UUID, Organization] = {}
        for course_id, org_id in organization_by_course.items():
            expected = {
                "slug": f"synthetic-org-{org_id.hex[-8:]}",
                "name": "Synthetic retrieval organization",
            }
            organization = db.get(Organization, org_id)
            if organization is None:
                organization = Organization(id=org_id, **expected)
                db.add(organization)
                counts["organizations_created"] += 1
            else:
                _require_values(organization, expected, kind="organization", id=org_id)
            organizations[course_id] = organization

        authors: dict[UUID, Subject] = {}
        password_hasher = PasswordHasher(type=Type.ID)
        for course_id, author_id in author_by_course.items():
            expected = {
                "login": f"synthetic-author-{author_id.hex[-8:]}@example.test",
                "display_name": "Synthetic course author",
            }
            author = db.get(Subject, author_id)
            if author is None:
                author = Subject(
                    id=author_id,
                    **expected,
                    password_hash=password_hasher.hash(secrets.token_urlsafe(64)),
                    is_active=False,
                    assignments=[RoleAssignment(role="author")],
                )
                db.add(author)
                counts["authors_created"] += 1
            else:
                _require_values(author, expected, kind="author", id=author_id)
                if (
                    db.scalar(
                        select(RoleAssignment.subject_id).where(
                            RoleAssignment.subject_id == author_id,
                            RoleAssignment.role == "author",
                        )
                    )
                    is None
                ):
                    db.add(RoleAssignment(subject_id=author_id, role="author"))
            org_id = organization_by_course[course_id]
            if (
                db.scalar(
                    select(Membership.org_id).where(
                        Membership.org_id == org_id,
                        Membership.subject_id == author_id,
                        Membership.role == "author",
                    )
                )
                is None
            ):
                db.add(Membership(org_id=org_id, subject_id=author_id, role="author"))
            authors[course_id] = author

        db.flush()
        books: dict[UUID, Book] = {}
        editions: dict[UUID, BookEdition] = {}
        course_records: dict[UUID, Course] = {}
        course_rows = {UUID(row["id"]): row for row in courses_data}
        for course_id, row in course_rows.items():
            org_id = organization_by_course[course_id]
            edition_id = edition_by_course[course_id]
            book_id = book_by_course[course_id]
            book_values = {
                "org_id": org_id,
                "slug": f"synthetic-retrieval-{course_id.hex[-8:]}",
                "title": "Synthetic retrieval book",
                "description": "Synthetic fixture only; not source material.",
                "author_display_name": "Synthetic author",
                "is_published": True,
            }
            book = db.get(Book, book_id)
            if book is None:
                book = Book(id=book_id, **book_values)
                db.add(book)
                counts["books_created"] += 1
            else:
                _require_values(book, book_values, kind="book", id=book_id)
            books[course_id] = book

            edition_values = {
                "org_id": org_id,
                "book_id": book_id,
                "version": 1,
                "title": "Synthetic retrieval edition",
                "content_hash": hashlib.sha256(b"Synthetic retrieval placeholder only").hexdigest(),
                "page_count": 1,
                "is_published": True,
            }
            edition = db.get(BookEdition, edition_id)
            if edition is None:
                edition = BookEdition(
                    id=edition_id,
                    storage_key=uuid4(),
                    **edition_values,
                )
                db.add(edition)
                counts["editions_created"] += 1
            else:
                _require_values(edition, edition_values, kind="edition", id=edition_id)
            editions[course_id] = edition

            course_values = {
                "org_id": org_id,
                "title": row["title"],
                "edition_id": edition_id,
                "is_published": True,
            }
            course = db.get(Course, course_id)
            if course is None:
                course = Course(id=course_id, **course_values)
                db.add(course)
                counts["courses_created"] += 1
            else:
                _require_values(course, course_values, kind="course", id=course_id)
            course_records[course_id] = course

        db.flush()
        chapters: dict[UUID, UUID] = {}
        for fragment_row in fragments_data:
            if fragment_row.get("adversarial") is True:
                continue
            locator = fragment_row["locator"]
            if locator.get("kind") != "text" or not locator.get("chapter_id"):
                continue
            chapter_id = UUID(locator["chapter_id"])
            course_id = UUID(fragment_row["course_id"])
            edition_id = edition_by_course[course_id]
            expected = {
                "edition_id": edition_id,
                "title": "Synthetic fixture chapter",
                "first_page_index": 0,
            }
            chapter = db.get(Chapter, chapter_id)
            if chapter is None:
                db.add(Chapter(id=chapter_id, **expected))
                counts["chapters_created"] += 1
            else:
                _require_values(chapter, expected, kind="chapter", id=chapter_id)
            chapters[chapter_id] = edition_id

        db.flush()
        for course_id, course in course_records.items():
            author_id = author_by_course[course_id]
            publication = db.scalar(
                select(Publication).where(
                    Publication.resource_type == "course",
                    Publication.resource_id == course_id,
                    Publication.revision == 1,
                )
            )
            expected = {
                "org_id": course.org_id,
                "state": "published",
                "created_by": author_id,
            }
            if publication is None:
                db.add(
                    Publication(
                        org_id=course.org_id,
                        resource_type="course",
                        resource_id=course_id,
                        revision=1,
                        state="published",
                        created_by=author_id,
                    )
                )
                counts["publications_created"] += 1
            else:
                _require_values(publication, expected, kind="publication", id=publication.id)

        for row in fragments_data:
            if row.get("adversarial") is True:
                continue
            fragment_id = UUID(row["id"])
            course_id = UUID(row["course_id"])
            edition_id = edition_by_course[course_id]
            locator = row["locator"]
            text_value = unicodedata.normalize("NFC", row["text"])
            expected = {
                "org_id": organization_by_course[course_id],
                "course_id": course_id,
                "edition_id": edition_id,
                "source_id": None,
                "source_version": int(row["source_version"]),
                "title": row["title"],
                "locator": locator,
                "text": text_value,
                "content_hash": fragment_content_hash(locator, text_value),
                "publication_revision": 1,
                "quality_state": "published",
                "is_published": True,
            }
            fragment = db.get(SourceFragment, fragment_id)
            if fragment is None:
                db.add(SourceFragment(id=fragment_id, **expected))
                counts["fragments_created"] += 1
            else:
                _require_values(fragment, expected, kind="fragment", id=fragment_id)
        db.commit()

    return SyntheticSeedResult(**counts)
