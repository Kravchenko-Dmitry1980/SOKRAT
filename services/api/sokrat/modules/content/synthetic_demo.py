"""Explicit, local-only synthetic reader demo data; never issues access or credentials."""

from __future__ import annotations

import hashlib
import json
import os
import stat
from dataclasses import dataclass
from io import BytesIO
from pathlib import Path
from typing import Any
from uuid import NAMESPACE_URL, UUID, uuid4, uuid5

from PIL import Image, ImageDraw, ImageFont
from sqlalchemy import select, text
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session

from ...config import PROJECT_ROOT
from ..identity.models import Membership, Organization, RoleAssignment, Subject
from ..identity.service import normalize_login
from ..learning.models import Exercise, ExerciseRevision, Lesson
from .integrity import fragment_content_hash
from .models import Book, BookEdition, Chapter, Course, Publication, SourceFragment

FIXTURE_ID = "sokrat-local-reader-demo-v1"
_FIXTURE_PATH = PROJECT_ROOT / "contracts" / "fixtures" / "synthetic_reader_demo.json"
_SEED_LOCK = 0x534F4B524154
_PAGE_SIZE = (1275, 1800)


class SyntheticDemoConflict(RuntimeError):
    """The owner identity, deterministic fixture rows, or private file conflict."""


@dataclass(frozen=True)
class SyntheticDemoResult:
    book_id: UUID
    edition_id: UUID
    storage_key: UUID
    course_id: UUID
    lesson_id: UUID
    exercise_id: UUID
    slug: str
    content_hash: str
    synthetic: bool
    medical_content: bool
    created: bool


def _load_fixture() -> dict[str, Any]:
    try:
        fixture = json.loads(_FIXTURE_PATH.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as error:
        raise SyntheticDemoConflict("The local synthetic reader fixture is unavailable.") from error
    if (
        not isinstance(fixture, dict)
        or fixture.get("fixture_id") != FIXTURE_ID
        or fixture.get("synthetic") is not True
        or fixture.get("medical_content") is not False
        or not isinstance(fixture.get("book"), dict)
        or not isinstance(fixture.get("course"), dict)
        or not isinstance(fixture.get("chapter"), dict)
        or not isinstance(fixture.get("fragments"), list)
        or len(fixture["fragments"]) != 3
        or not isinstance(fixture.get("lesson"), dict)
        or not isinstance(fixture.get("exercise"), dict)
    ):
        raise SyntheticDemoConflict("The reader fixture does not match its synthetic contract.")
    return fixture


def _fixture_uuid(org_id: UUID, name: str) -> UUID:
    return uuid5(NAMESPACE_URL, f"{FIXTURE_ID}:{org_id.hex}:{name}")


def _font_path() -> Path:
    candidates = [
        Path(os.environ.get("WINDIR", "C:/Windows")) / "Fonts" / "arial.ttf",
        Path("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"),
        Path("/usr/share/fonts/truetype/liberation2/LiberationSans-Regular.ttf"),
    ]
    for candidate in candidates:
        if candidate.is_file():
            return candidate
    raise SyntheticDemoConflict("A local Cyrillic font is required to render the synthetic PDF.")


def _wrapped_lines(
    draw: ImageDraw.ImageDraw, value: str, font: ImageFont.FreeTypeFont, width: int
) -> list[str]:
    words = value.split()
    lines: list[str] = []
    current = ""
    for word in words:
        candidate = word if not current else f"{current} {word}"
        if draw.textbbox((0, 0), candidate, font=font)[2] <= width:
            current = candidate
        else:
            if current:
                lines.append(current)
            current = word
    if current:
        lines.append(current)
    return lines


def _render_pdf_image(fixture: dict[str, Any]) -> tuple[bytes, int, int]:
    width, height = _PAGE_SIZE
    image = Image.new("RGB", _PAGE_SIZE, "white")
    draw = ImageDraw.Draw(image)
    font_path = _font_path()
    title_font = ImageFont.truetype(str(font_path), 48)
    heading_font = ImageFont.truetype(str(font_path), 31)
    body_font = ImageFont.truetype(str(font_path), 24)
    notice_font = ImageFont.truetype(str(font_path), 22)
    margin = 100
    available_width = width - margin * 2
    y = 80
    draw.text(
        (margin, y), "SYNTHETIC TEST ONLY — NOT A REAL BOOK", font=notice_font, fill="#7a4b00"
    )
    y += 70
    for line in _wrapped_lines(draw, fixture["book"]["title"], title_font, available_width):
        draw.text((margin, y), line, font=title_font, fill="#17263a")
        y += 62
    y += 28
    draw.line((margin, y, width - margin, y), fill="#d6bd73", width=4)
    y += 42
    chapter = fixture["chapter"]["title"]
    for line in _wrapped_lines(draw, chapter, heading_font, available_width):
        draw.text((margin, y), line, font=heading_font, fill="#234b63")
        y += 42
    y += 18
    for fragment in fixture["fragments"]:
        for line in _wrapped_lines(draw, fragment["title"], heading_font, available_width):
            draw.text((margin, y), line, font=heading_font, fill="#234b63")
            y += 42
        for line in _wrapped_lines(draw, fragment["text"], body_font, available_width):
            draw.text((margin, y), line, font=body_font, fill="#243447")
            y += 35
        y += 24
    footer = fixture["notice"]
    for line in _wrapped_lines(draw, footer, notice_font, available_width):
        draw.text((margin, y), line, font=notice_font, fill="#7a4b00")
        y += 30
    if y >= height - margin:
        raise SyntheticDemoConflict("The fixed reader fixture does not fit on its PDF page.")

    jpeg = BytesIO()
    image.save(jpeg, format="JPEG", quality=92, optimize=False, progressive=False, subsampling=0)
    return jpeg.getvalue(), width, height


def build_synthetic_demo_pdf(fixture: dict[str, Any] | None = None) -> bytes:
    """Render one clearly labelled, image-only page for the honest page-context fallback."""
    fixture = fixture or _load_fixture()
    jpeg, width, height = _render_pdf_image(fixture)
    page_stream = b"q\n595 0 0 842 0 0 cm\n/Im0 Do\nQ\n"
    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        (
            b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] "
            b"/Resources << /XObject << /Im0 4 0 R >> >> /Contents 5 0 R >>"
        ),
        (
            b"<< /Type /XObject /Subtype /Image /Width "
            + str(width).encode("ascii")
            + b" /Height "
            + str(height).encode("ascii")
            + b" /ColorSpace /DeviceRGB /BitsPerComponent 8 /Filter /DCTDecode /Length "
            + str(len(jpeg)).encode("ascii")
            + b" >>\nstream\n"
            + jpeg
            + b"\nendstream"
        ),
        (
            b"<< /Length "
            + str(len(page_stream)).encode("ascii")
            + b" >>\nstream\n"
            + page_stream
            + b"endstream"
        ),
    ]
    output = bytearray(b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n")
    offsets = [0]
    for object_id, body in enumerate(objects, start=1):
        offsets.append(len(output))
        output.extend(f"{object_id} 0 obj\n".encode("ascii"))
        output.extend(body)
        output.extend(b"\nendobj\n")
    xref_offset = len(output)
    output.extend(f"xref\n0 {len(objects) + 1}\n0000000000 65535 f \n".encode("ascii"))
    for offset in offsets[1:]:
        output.extend(f"{offset:010d} 00000 n \n".encode("ascii"))
    output.extend(
        (
            f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\n"
            f"startxref\n{xref_offset}\n%%EOF\n"
        ).encode("ascii")
    )
    return bytes(output)


def _existing_admin_org(db: Session, login: str) -> tuple[Subject, Organization]:
    subject = db.scalar(
        select(Subject)
        .join(RoleAssignment, RoleAssignment.subject_id == Subject.id)
        .where(
            Subject.login == normalize_login(login),
            Subject.is_active.is_(True),
            RoleAssignment.role == "admin",
        )
    )
    if subject is None:
        raise SyntheticDemoConflict("One active local administrator is required for this fixture.")
    memberships = db.scalars(select(Membership).where(Membership.subject_id == subject.id)).all()
    admin_memberships = [item for item in memberships if item.role == "admin"]
    org_ids = {item.org_id for item in memberships}
    if len(admin_memberships) != 1 or len(org_ids) != 1:
        raise SyntheticDemoConflict(
            "The administrator must have one unambiguous local organization."
        )
    org = db.get(Organization, admin_memberships[0].org_id)
    if org is None:
        raise SyntheticDemoConflict("The administrator organization is unavailable.")
    return subject, org


def _ensure_row(
    db: Session,
    model: Any,
    identity: Any,
    values: dict[str, Any],
    *,
    kind: str,
    mutable: dict[str, set[Any]] | None = None,
    preserve_existing: frozenset[str] = frozenset(),
) -> bool:
    current = db.get(model, identity)
    if current is None:
        db.add(model(**values))
        return True
    mutable = mutable or {}
    for name, expected in values.items():
        actual = getattr(current, name)
        if name in preserve_existing:
            continue
        if name in mutable and actual in mutable[name]:
            continue
        if actual != expected:
            raise SyntheticDemoConflict(
                f"The deterministic synthetic {kind} conflicts with local data."
            )
    return False


def _ensure_publication(
    db: Session,
    *,
    org_id: UUID,
    resource_type: str,
    resource_id: UUID,
    created_by: UUID,
    snapshot: dict[str, Any],
) -> bool:
    current = db.scalar(
        select(Publication).where(
            Publication.org_id == org_id,
            Publication.resource_type == resource_type,
            Publication.resource_id == resource_id,
            Publication.revision == 1,
        )
    )
    values = {
        "id": _fixture_uuid(org_id, f"publication:{resource_type}"),
        "org_id": org_id,
        "resource_type": resource_type,
        "resource_id": resource_id,
        "revision": 1,
        "state": "draft",
        "created_by": created_by,
        "content_snapshot": snapshot,
    }
    if current is None:
        if db.get(Publication, values["id"]) is not None:
            raise SyntheticDemoConflict(
                "The deterministic synthetic publication id is already used."
            )
        db.add(Publication(**values))
        return True
    if current.id != values["id"]:
        raise SyntheticDemoConflict("The synthetic publication identity conflicts with local data.")
    for name, expected in values.items():
        if name == "state":
            if current.state not in {"draft", "approved", "published", "archived"}:
                raise SyntheticDemoConflict(
                    "The synthetic publication has an invalid workflow state."
                )
        elif getattr(current, name) != expected:
            raise SyntheticDemoConflict(
                "The synthetic publication content conflicts with local data."
            )
    return False


def _pdf_path(storage_root: Path, storage_key: UUID) -> Path:
    root = storage_root.resolve()
    root.mkdir(parents=True, exist_ok=True)
    return root / f"{storage_key.hex}.pdf"


def _is_reparse_point(path: Path) -> bool:
    try:
        item = path.lstat()
    except FileNotFoundError:
        return False
    if stat.S_ISLNK(item.st_mode):
        return True
    attributes = getattr(item, "st_file_attributes", 0)
    reparse_attribute = getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0x400)
    return bool(attributes & reparse_attribute)


def _check_pdf_file(path: Path, expected_hash: str) -> bool:
    if _is_reparse_point(path):
        raise SyntheticDemoConflict(
            "The synthetic private PDF path is redirected; no file was changed."
        )
    if not path.exists():
        return False
    if not path.is_file() or hashlib.sha256(path.read_bytes()).hexdigest() != expected_hash:
        raise SyntheticDemoConflict(
            "The existing synthetic private PDF differs; it was left unchanged."
        )
    return True


def _install_pdf(path: Path, payload: bytes, expected_hash: str) -> bool:
    if _check_pdf_file(path, expected_hash):
        return False
    temporary = path.with_name(f".{uuid4().hex}.synthetic-demo.tmp")
    try:
        with temporary.open("xb") as handle:
            handle.write(payload)
            handle.flush()
            os.fsync(handle.fileno())
        try:
            os.link(temporary, path)
            return True
        except FileExistsError:
            _check_pdf_file(path, expected_hash)
            return False
    finally:
        temporary.unlink(missing_ok=True)


def _remove_created_pdf(path: Path, expected_hash: str) -> None:
    if _check_pdf_file(path, expected_hash):
        path.unlink()


def seed_synthetic_demo(
    engine: Engine,
    storage_root: Path,
    admin_login: str,
) -> SyntheticDemoResult:
    """Create the owner-visible local fixture while leaving all access decisions to admin UI."""
    if engine.dialect.name != "postgresql":
        raise SyntheticDemoConflict(
            "The synthetic reader demo requires the local PostgreSQL schema."
        )
    fixture = _load_fixture()
    pdf_bytes = build_synthetic_demo_pdf(fixture)
    content_hash = hashlib.sha256(pdf_bytes).hexdigest()
    created_any = False
    created_pdf = False
    file_path: Path | None = None
    book_id: UUID | None = None
    edition_id: UUID | None = None
    storage_key: UUID | None = None
    course_id: UUID | None = None
    lesson_id: UUID | None = None
    exercise_id: UUID | None = None
    slug = ""

    try:
        with Session(engine, expire_on_commit=False) as db:
            with db.begin():
                admin, org = _existing_admin_org(db, admin_login)
                lock_name = f"{FIXTURE_ID}:{org.id.hex}"
                db.execute(
                    text("SELECT pg_advisory_xact_lock(hashtextextended(:fixture, :seed))"),
                    {"fixture": lock_name, "seed": _SEED_LOCK},
                )
                book_id = _fixture_uuid(org.id, "book")
                edition_id = _fixture_uuid(org.id, "edition")
                storage_key = _fixture_uuid(org.id, "pdf")
                course_id = _fixture_uuid(org.id, "course")
                lesson_id = _fixture_uuid(org.id, "lesson")
                exercise_id = _fixture_uuid(org.id, "exercise")
                slug = f"synthetic-reader-demo-{org.id.hex[-12:]}"
                file_path = _pdf_path(storage_root, storage_key)
                _check_pdf_file(file_path, content_hash)

                book_values = {
                    "id": book_id,
                    "org_id": org.id,
                    "slug": slug,
                    "title": fixture["book"]["title"],
                    "description": fixture["book"]["description"],
                    "author_display_name": fixture["book"]["author_display_name"],
                    "is_published": True,
                }
                created_any |= _ensure_row(
                    db,
                    Book,
                    book_id,
                    book_values,
                    kind="book",
                    mutable={"is_published": {False, True}},
                )
                edition_values = {
                    "id": edition_id,
                    "org_id": org.id,
                    "book_id": book_id,
                    "version": 1,
                    "title": "Synthetic reader demo edition",
                    "storage_key": storage_key,
                    "content_hash": content_hash,
                    "page_count": 1,
                    "is_published": True,
                }
                created_any |= _ensure_row(
                    db,
                    BookEdition,
                    edition_id,
                    edition_values,
                    kind="edition",
                    mutable={"is_published": {False, True}},
                )
                chapter_id = _fixture_uuid(org.id, "chapter")
                chapter_values = {
                    "id": chapter_id,
                    "edition_id": edition_id,
                    "title": fixture["chapter"]["title"],
                    "first_page_index": fixture["chapter"]["first_page_index"],
                }
                created_any |= _ensure_row(db, Chapter, chapter_id, chapter_values, kind="chapter")
                course_values = {
                    "id": course_id,
                    "org_id": org.id,
                    "title": fixture["course"]["title"],
                    "edition_id": edition_id,
                    "is_published": False,
                }
                created_any |= _ensure_row(
                    db,
                    Course,
                    course_id,
                    course_values,
                    kind="course",
                    mutable={"is_published": {False, True}},
                )
                db.flush()

                course_snapshot = {
                    "fixture_id": FIXTURE_ID,
                    "synthetic": True,
                    "medical_content": False,
                    "human_review": "pending",
                    "title": fixture["course"]["title"],
                    "edition_id": str(edition_id),
                    "source_fragment_count": len(fixture["fragments"]),
                }
                created_any |= _ensure_publication(
                    db,
                    org_id=org.id,
                    resource_type="course",
                    resource_id=course_id,
                    created_by=admin.id,
                    snapshot=course_snapshot,
                )

                for index, fragment_data in enumerate(fixture["fragments"]):
                    locator = {
                        "kind": "text",
                        "chapter_id": str(chapter_id),
                        "paragraph_index": index,
                    }
                    normalized_text = fragment_data["text"]
                    fragment_id = _fixture_uuid(org.id, f"fragment:{index}")
                    fragment_values = {
                        "id": fragment_id,
                        "org_id": org.id,
                        "course_id": course_id,
                        "edition_id": edition_id,
                        "source_id": None,
                        "source_version": 1,
                        "title": fragment_data["title"],
                        "locator": locator,
                        "text": normalized_text,
                        "content_hash": fragment_content_hash(locator, normalized_text),
                        "publication_revision": 1,
                        "quality_state": "published",
                        "is_published": True,
                    }
                    created_any |= _ensure_row(
                        db,
                        SourceFragment,
                        fragment_id,
                        fragment_values,
                        kind="source fragment",
                    )

                lesson_values = {
                    "id": lesson_id,
                    "org_id": org.id,
                    "course_id": course_id,
                    "revision": 1,
                    "title": fixture["lesson"]["title"],
                    "body_markdown": fixture["lesson"]["body_markdown"],
                    "order_index": 0,
                    "is_published": False,
                    "is_synthetic": True,
                }
                created_any |= _ensure_row(
                    db,
                    Lesson,
                    lesson_id,
                    lesson_values,
                    kind="lesson",
                    mutable={"is_published": {False, True}},
                )
                lesson_snapshot = {
                    "fixture_id": FIXTURE_ID,
                    "synthetic": True,
                    "title": fixture["lesson"]["title"],
                    "body_markdown": fixture["lesson"]["body_markdown"],
                }
                created_any |= _ensure_publication(
                    db,
                    org_id=org.id,
                    resource_type="lesson",
                    resource_id=lesson_id,
                    created_by=admin.id,
                    snapshot=lesson_snapshot,
                )

                exercise_values = {
                    "id": exercise_id,
                    "org_id": org.id,
                    "course_id": course_id,
                    "lesson_id": lesson_id,
                    "current_revision": 1,
                    "published_revision": None,
                    "is_published": False,
                    "is_synthetic": True,
                }
                created_any |= _ensure_row(
                    db,
                    Exercise,
                    exercise_id,
                    exercise_values,
                    kind="exercise",
                    mutable={
                        "published_revision": {None, 1},
                        "is_published": {False, True},
                    },
                )
                revision = fixture["exercise"]
                revision_values = {
                    "exercise_id": exercise_id,
                    "revision": 1,
                    "org_id": org.id,
                    "course_id": course_id,
                    "kind": revision["kind"],
                    "prompt": revision["prompt"],
                    "options": revision["options"],
                    "sample": None,
                    "rubric": revision["rubric"],
                    "answer_key": revision["answer_key"],
                    "state": "draft",
                    "created_by": admin.id,
                    "approved_by": None,
                    "approval_label": None,
                    "approved_at": None,
                    "published_at": None,
                }
                created_any |= _ensure_row(
                    db,
                    ExerciseRevision,
                    (exercise_id, 1),
                    revision_values,
                    kind="exercise revision",
                    preserve_existing=frozenset(
                        {"state", "approved_by", "approval_label", "approved_at", "published_at"}
                    ),
                )
                exercise_snapshot = {
                    "fixture_id": FIXTURE_ID,
                    "synthetic": True,
                    "kind": revision["kind"],
                    "prompt": revision["prompt"],
                }
                created_any |= _ensure_publication(
                    db,
                    org_id=org.id,
                    resource_type="exercise",
                    resource_id=exercise_id,
                    created_by=admin.id,
                    snapshot=exercise_snapshot,
                )
                db.flush()
                created_pdf = _install_pdf(file_path, pdf_bytes, content_hash)
                created_any |= created_pdf
    except Exception:
        if created_pdf and file_path is not None:
            _remove_created_pdf(file_path, content_hash)
        raise

    assert book_id is not None and edition_id is not None and storage_key is not None
    assert course_id is not None and lesson_id is not None and exercise_id is not None
    return SyntheticDemoResult(
        book_id=book_id,
        edition_id=edition_id,
        storage_key=storage_key,
        course_id=course_id,
        lesson_id=lesson_id,
        exercise_id=exercise_id,
        slug=slug,
        content_hash=content_hash,
        synthetic=True,
        medical_content=False,
        created=created_any,
    )
