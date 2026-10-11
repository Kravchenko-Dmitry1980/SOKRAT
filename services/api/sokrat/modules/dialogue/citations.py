"""Server-side context resolution and strict citation verification."""

from __future__ import annotations

import hmac
import unicodedata
from collections.abc import Mapping, Sequence
from typing import Any
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import cast, select
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Session

from ..access.service import ResourceNotFound, authorize_course
from ..content.integrity import FragmentIntegrityError, verified_fragment_locator
from ..content.models import SourceFragment
from ..content.service import current_published_revision
from ..identity.models import Subject
from ..learning.models import Lesson, LessonMedia, MediaAsset, TranscriptSegment
from .retrieval import RetrievalPacket, retrieve_context_hit
from .schemas import Citation, ContextSelection

MAX_CITATIONS = 5
MAX_MEDIA_CONTEXT_MS = 60_000


class InvalidMediaTimeRange(ValueError):
    """The requested media interval is outside its published transcript or duration."""


class CitationProposal(BaseModel):
    """Provider-facing source key and exact quote; source IDs remain server-side."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    source_key: str = Field(pattern=r"^S[1-5]$")
    quote: str = Field(min_length=1, max_length=600)


class CitationIntegrityError(ValueError):
    """A citation does not match a verified source packet exactly."""


def resolve_context_selection(
    db: Session,
    subject: Subject,
    course_id: UUID,
    edition_id: UUID,
    selection: ContextSelection,
) -> ContextSelection:
    """Map a client locator to one authorized, current published fragment."""
    if selection.edition_id != edition_id:
        raise ResourceNotFound("Resource not found.")
    if selection.locator.kind == "media":
        return _resolve_media_context(db, subject, course_id, edition_id, selection)
    course, scope = authorize_course(db, subject, course_id, "corpus.read")
    if course.edition_id != edition_id:
        raise ResourceNotFound("Resource not found.")
    revision = current_published_revision(db, course)
    if revision is None:
        raise ResourceNotFound("Resource not found.")

    locator = selection.locator.model_dump(mode="json", exclude_none=True)
    selected_id = selection.fragment_id
    locator_fragment_id = locator.get("fragment_id")
    if locator_fragment_id is not None:
        try:
            parsed_locator_id = UUID(str(locator_fragment_id))
        except ValueError as error:
            raise ResourceNotFound("Resource not found.") from error
        if selected_id is not None and selected_id != parsed_locator_id:
            raise ResourceNotFound("Resource not found.")
        selected_id = parsed_locator_id

    criteria = {key: value for key, value in locator.items() if key != "fragment_id"}
    statement = select(SourceFragment).where(
        SourceFragment.org_id == scope.org_id,
        SourceFragment.course_id == course_id,
        SourceFragment.edition_id == edition_id,
        SourceFragment.publication_revision == revision,
        SourceFragment.is_published.is_(True),
        SourceFragment.quality_state.in_(("approved", "published")),
    )
    if selected_id is not None:
        statement = statement.where(SourceFragment.id == selected_id)
    else:
        statement = statement.where(cast(SourceFragment.locator, JSONB).contains(criteria)).limit(6)
    candidates = list(db.scalars(statement).all())

    requested_text = selection.selected_text
    if requested_text is not None:
        requested_text = unicodedata.normalize("NFC", requested_text)
        if not requested_text.strip():
            raise ResourceNotFound("Resource not found.")

    matches: list[tuple[SourceFragment, dict[str, object]]] = []
    for candidate in candidates:
        try:
            canonical_locator = verified_fragment_locator(candidate)
        except FragmentIntegrityError:
            continue
        if any(canonical_locator.get(key) != value for key, value in criteria.items()):
            continue
        if requested_text is not None and requested_text not in candidate.text:
            continue
        matches.append((candidate, canonical_locator))
    if len(matches) != 1:
        raise ResourceNotFound("Resource not found.")

    fragment, canonical_locator = matches[0]
    return ContextSelection(
        edition_id=edition_id,
        fragment_id=fragment.id,
        locator=canonical_locator,
        selected_text=requested_text,
        time_ms=None,
    )


def _resolve_media_context(
    db: Session,
    subject: Subject,
    course_id: UUID,
    edition_id: UUID,
    selection: ContextSelection,
) -> ContextSelection:
    locator = selection.locator
    if locator.kind != "media" or selection.time_ms is None:
        raise InvalidMediaTimeRange("A media context needs an exact timecode.")
    try:
        course, scope = authorize_course(db, subject, course_id, "media.read")
        authorize_course(db, subject, course_id, "corpus.read")
    except ResourceNotFound:
        raise
    if course.edition_id != edition_id:
        raise ResourceNotFound("Resource not found.")
    media = db.scalar(
        select(MediaAsset).where(
            MediaAsset.id == locator.media_id,
            MediaAsset.org_id == scope.org_id,
            MediaAsset.course_id == course_id,
            MediaAsset.is_published.is_(True),
        )
    )
    if media is None:
        raise ResourceNotFound("Resource not found.")
    if (
        locator.end_ms > media.duration_ms
        or locator.end_ms - locator.start_ms > MAX_MEDIA_CONTEXT_MS
        or not locator.start_ms <= selection.time_ms < locator.end_ms
    ):
        raise InvalidMediaTimeRange("The requested media interval is outside its bounds.")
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
            LessonMedia.course_id == course_id,
            Lesson.is_published.is_(True),
        )
        .limit(1)
    )
    if published_lesson is None:
        raise ResourceNotFound("Resource not found.")

    segment = db.scalar(
        select(TranscriptSegment).where(
            TranscriptSegment.org_id == media.org_id,
            TranscriptSegment.course_id == course_id,
            TranscriptSegment.media_asset_id == media.id,
            TranscriptSegment.start_ms == locator.start_ms,
            TranscriptSegment.end_ms == locator.end_ms,
        )
    )
    if segment is None or not segment.text.strip():
        raise InvalidMediaTimeRange("The requested timecode has no transcript segment.")

    revision = current_published_revision(db, course)
    if revision is None:
        raise ResourceNotFound("Resource not found.")
    criteria = locator.model_dump(mode="json")
    statement = select(SourceFragment).where(
        SourceFragment.org_id == course.org_id,
        SourceFragment.course_id == course_id,
        SourceFragment.edition_id == edition_id,
        SourceFragment.publication_revision == revision,
        SourceFragment.is_published.is_(True),
        SourceFragment.quality_state.in_(("approved", "published")),
        cast(SourceFragment.locator, JSONB).contains(criteria),
    )
    if selection.fragment_id is not None:
        statement = statement.where(SourceFragment.id == selection.fragment_id)
    candidates = list(db.scalars(statement.limit(2)).all())
    if len(candidates) != 1:
        raise ResourceNotFound("Resource not found.")
    fragment = candidates[0]
    try:
        canonical_locator = verified_fragment_locator(fragment)
    except FragmentIntegrityError as error:
        raise ResourceNotFound("Resource not found.") from error
    requested_text = selection.selected_text
    if requested_text is not None:
        requested_text = unicodedata.normalize("NFC", requested_text)
        if not requested_text.strip() or requested_text not in segment.text:
            raise ResourceNotFound("Resource not found.")
    if fragment.text != segment.text:
        raise ResourceNotFound("Resource not found.")
    return ContextSelection(
        edition_id=edition_id,
        fragment_id=fragment.id,
        locator=canonical_locator,
        selected_text=requested_text,
        time_ms=selection.time_ms,
    )


def citations_from_proposals(
    packet: RetrievalPacket,
    proposals: Sequence[CitationProposal | Mapping[str, Any]],
) -> list[Citation]:
    """Resolve bounded source aliases and build public citation DTOs from server data."""
    if not proposals or len(proposals) > MAX_CITATIONS:
        raise CitationIntegrityError("Citation count is outside the allowed range.")
    result: list[Citation] = []
    used: set[UUID] = set()
    for value in proposals:
        try:
            proposal = (
                value
                if isinstance(value, CitationProposal)
                else CitationProposal.model_validate(value)
            )
            index = int(proposal.source_key[1:]) - 1
            hit = packet.hits[index]
        except (ValueError, IndexError, TypeError) as error:
            raise CitationIntegrityError(
                "Citation source is outside the retrieval packet."
            ) from error
        if hit.fragment_id in used or proposal.quote not in hit.text:
            raise CitationIntegrityError("Citation quote is not an exact source substring.")
        used.add(hit.fragment_id)
        result.append(
            Citation(
                fragment_id=hit.fragment_id,
                edition_id=hit.edition_id,
                source_version=hit.source_version,
                content_hash=hit.content_hash,
                locator=hit.locator,
                quote=proposal.quote,
                source_url=f"/api/v1/fragments/{hit.fragment_id}",
            )
        )
    return validate_citations(packet, result)


def validate_citations(
    packet: RetrievalPacket,
    citations: Sequence[Citation | Mapping[str, Any]],
) -> list[Citation]:
    """Reject ID/hash/quote/locator changes and any source absent from the exact packet."""
    if len(citations) > MAX_CITATIONS:
        raise CitationIntegrityError("Citation count exceeds the allowed range.")
    hits = {hit.fragment_id: hit for hit in packet.hits}
    verified: list[Citation] = []
    seen: set[UUID] = set()
    for value in citations:
        try:
            citation = value if isinstance(value, Citation) else Citation.model_validate(value)
        except (ValueError, TypeError) as error:
            raise CitationIntegrityError("Citation fields are invalid.") from error
        hit = hits.get(citation.fragment_id)
        if hit is None or citation.fragment_id in seen:
            raise CitationIntegrityError("Citation source is outside the retrieval packet.")
        if (
            citation.edition_id != hit.edition_id
            or citation.source_version != hit.source_version
            or not hmac.compare_digest(citation.content_hash, hit.content_hash)
            or citation.locator.model_dump(mode="json") != hit.locator
            or citation.quote not in hit.text
            or citation.source_url != f"/api/v1/fragments/{hit.fragment_id}"
        ):
            raise CitationIntegrityError("Citation does not match the verified source.")
        seen.add(citation.fragment_id)
        verified.append(citation)
    return verified


def context_hit(
    db: Session,
    subject: Subject,
    course_id: UUID,
    edition_id: UUID,
    selection: ContextSelection | None,
):
    if selection is None or selection.fragment_id is None:
        return None
    resolved = resolve_context_selection(db, subject, course_id, edition_id, selection)
    return retrieve_context_hit(db, subject, course_id, edition_id, resolved.fragment_id)
