"""Authorized PostgreSQL full-text retrieval with a private ID-only cache."""

from __future__ import annotations

import hashlib
import re
import unicodedata
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from sqlalchemy import case, delete, desc, func, literal_column, or_, select, text
from sqlalchemy.dialects.postgresql import insert as postgresql_insert
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from ..access.service import AccessScope, ResourceNotFound, authorize_course
from ..content.integrity import (
    FragmentIntegrityError,
    verified_fragment_locator,
)
from ..content.models import Course, SourceFragment
from ..content.service import current_published_revision
from ..identity.models import Subject
from ..identity.router import get_db, get_subject
from .models import RetrievalCache
from .schemas import SearchHit, SearchHitList

RETRIEVAL_VERSION = "fts-ru-sufficient-v2"
MAX_SEARCH_HITS = 5
MAX_SNIPPET_CHARS = 600
CACHE_TTL = timedelta(minutes=15)
MAX_CACHE_ENTRIES_PER_SUBJECT = 100


@dataclass(frozen=True)
class RetrievalHit:
    """Verified source material for server-side answer grounding."""

    fragment_id: UUID
    edition_id: UUID
    source_version: int
    content_hash: str
    title: str
    text: str
    locator: dict[str, object]
    snippet: str


@dataclass(frozen=True)
class RetrievalPacket:
    """Bounded retrieval result carrying the authority and version context."""

    subject_id: UUID
    entitlement_version: int
    course_id: UUID
    edition_id: UUID
    publication_revision: int
    query_hash: str
    retrieval_version: str
    hits: tuple[RetrievalHit, ...]
    cache_hit: bool


class RetrievalQueryInvalid(ValueError):
    """The bounded search query is empty or contains invalid control data."""


def _normalize_query(value: str) -> str:
    normalized = " ".join(unicodedata.normalize("NFC", value).split())
    if not normalized or len(normalized) > 1000:
        raise RetrievalQueryInvalid("Search query is outside its allowed length.")
    if any(unicodedata.category(character) == "Cc" for character in normalized):
        raise RetrievalQueryInvalid("Search query contains a control character.")
    terms = {term.casefold() for term in re.findall(r"[^\W_]+", normalized, flags=re.UNICODE)}
    if not terms or len(terms) > 64:
        raise RetrievalQueryInvalid("Search query has no terms or too many terms.")
    return normalized


def _query_hash(normalized_query: str, *, require_sufficient: bool) -> str:
    retrieval_mode = "dialogue-sufficiency-v1" if require_sufficient else "search-v1"
    payload = f"{retrieval_mode}\0{normalized_query.casefold()}"
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def _query_term_expressions(normalized_query: str) -> list[tuple[str, str, object]]:
    terms = list(dict.fromkeys(re.findall(r"[^\W_]+", normalized_query, flags=re.UNICODE)))
    result: list[tuple[str, str, object]] = []
    for term in terms:
        configuration = "russian" if re.search(r"[А-Яа-яЁё]", term) else "simple"
        query = func.plainto_tsquery(literal_column(f"'{configuration}'::regconfig"), term)
        result.append((term, configuration, query))
    return result


def _query_expression(normalized_query: str):
    expressions = [
        query for _term, _configuration, query in _query_term_expressions(normalized_query)
    ]
    while len(expressions) > 1:
        expressions = [
            expressions[index].op("||")(expressions[index + 1])
            for index in range(0, len(expressions) - 1, 2)
        ] + (expressions[-1:] if len(expressions) % 2 else [])
    return expressions[0]


def _has_sufficient_source_support(normalized_query: str):
    term_queries = _query_term_expressions(normalized_query)
    if not term_queries:
        return False

    body_matches = [
        SourceFragment.search_vector.op("@@")(query)
        for _term, _configuration, query in term_queries
    ]
    body_match_count = sum(case((matches, 1), else_=0) for matches in body_matches)
    title_matches = [
        func.to_tsvector(literal_column(f"'{configuration}'::regconfig"), SourceFragment.title).op(
            "@@"
        )(query)
        for _term, configuration, query in term_queries
    ]
    return or_(body_match_count >= 2, or_(*title_matches))


def _snippet(text: str, query: str) -> str:
    if len(text) <= MAX_SNIPPET_CHARS:
        return text
    searchable_text = text.casefold()
    terms = [term for term in re.findall(r"[^\W_]+", query, flags=re.UNICODE) if len(term) > 2]
    positions = [searchable_text.find(term.casefold()) for term in terms]
    positions = [position for position in positions if position >= 0]
    start = max(0, (min(positions) if positions else 0) - 180)
    if start + MAX_SNIPPET_CHARS > len(text):
        start = len(text) - MAX_SNIPPET_CHARS
    return text[start : start + MAX_SNIPPET_CHARS]


def _make_hit(fragment: SourceFragment, query: str) -> RetrievalHit:
    if fragment.edition_id is None:
        raise FragmentIntegrityError("A searchable fragment has no edition.")
    if not fragment.title.strip() or len(fragment.title) > 300 or not fragment.text:
        raise FragmentIntegrityError("Stored source metadata is invalid.")
    locator = verified_fragment_locator(fragment)
    return RetrievalHit(
        fragment_id=fragment.id,
        edition_id=fragment.edition_id,
        source_version=fragment.source_version,
        content_hash=fragment.content_hash,
        title=fragment.title,
        text=fragment.text,
        locator=locator,
        snippet=_snippet(fragment.text, query),
    )


def _scope_predicates(
    course: Course,
    scope: AccessScope,
    publication_revision: int,
) -> tuple[object, ...]:
    if course.edition_id is None:
        raise ResourceNotFound("Resource not found.")
    return (
        SourceFragment.org_id == scope.org_id,
        SourceFragment.course_id == course.id,
        SourceFragment.edition_id == course.edition_id,
        SourceFragment.publication_revision == publication_revision,
        SourceFragment.is_published.is_(True),
        SourceFragment.quality_state.in_(("approved", "published")),
    )


def _cached_fragments(
    db: Session,
    cache: RetrievalCache,
    course: Course,
    scope: AccessScope,
    publication_revision: int,
) -> list[SourceFragment] | None:
    try:
        fragment_ids = [UUID(value) for value in cache.fragment_ids]
    except (TypeError, ValueError, AttributeError):
        return None
    if len(fragment_ids) > MAX_SEARCH_HITS or len(set(fragment_ids)) != len(fragment_ids):
        return None
    if not fragment_ids:
        return []
    rows = db.scalars(
        select(SourceFragment).where(
            SourceFragment.id.in_(fragment_ids),
            *_scope_predicates(course, scope, publication_revision),
        )
    ).all()
    if len(rows) != len(fragment_ids):
        return None
    row_by_id = {row.id: row for row in rows}
    return [row_by_id[fragment_id] for fragment_id in fragment_ids]


def _ranked_fragments(
    db: Session,
    course: Course,
    scope: AccessScope,
    publication_revision: int,
    normalized_query: str,
    *,
    require_sufficient: bool,
) -> list[SourceFragment]:
    query_expression = _query_expression(normalized_query)
    rank = func.ts_rank_cd(SourceFragment.search_vector, query_expression)
    statement = (
        select(SourceFragment)
        .where(
            *_scope_predicates(course, scope, publication_revision),
            SourceFragment.search_vector.op("@@")(query_expression),
            *((_has_sufficient_source_support(normalized_query),) if require_sufficient else ()),
        )
        .order_by(desc(rank), SourceFragment.id.asc())
        .limit(MAX_SEARCH_HITS)
    )
    return list(db.scalars(statement).all())


def _prune_subject_cache(db: Session, subject_id: UUID) -> None:
    newest_entries = (
        select(RetrievalCache.id)
        .where(RetrievalCache.subject_id == subject_id)
        .order_by(desc(RetrievalCache.created_at), desc(RetrievalCache.id))
        .limit(MAX_CACHE_ENTRIES_PER_SUBJECT)
    )
    db.execute(
        delete(RetrievalCache).where(
            RetrievalCache.subject_id == subject_id,
            ~RetrievalCache.id.in_(newest_entries),
        )
    )


def _maintain_cache(db: Session, subject_id: UUID, now: datetime) -> None:
    lock_key = int.from_bytes(
        hashlib.sha256(b"sokrat-retrieval-cache-v1:" + subject_id.bytes).digest()[:8],
        byteorder="big",
        signed=True,
    )
    db.execute(text("SELECT pg_advisory_xact_lock(:lock_key)"), {"lock_key": lock_key})
    db.execute(delete(RetrievalCache).where(RetrievalCache.expires_at <= now))
    _prune_subject_cache(db, subject_id)


def _store_cache(
    db: Session,
    *,
    scope: AccessScope,
    course: Course,
    publication_revision: int,
    query_hash: str,
    fragment_ids: list[str],
    now: datetime,
) -> None:
    statement = postgresql_insert(RetrievalCache).values(
        subject_id=scope.subject_id,
        entitlement_version=scope.entitlement_version,
        course_id=course.id,
        edition_id=course.edition_id,
        publication_revision=publication_revision,
        query_hash=query_hash,
        retrieval_version=RETRIEVAL_VERSION,
        fragment_ids=fragment_ids,
        created_at=now,
        expires_at=now + CACHE_TTL,
    )
    db.execute(
        statement.on_conflict_do_update(
            constraint="uq_content_retrieval_cache_scope",
            set_={
                "fragment_ids": fragment_ids,
                "created_at": now,
                "expires_at": now + CACHE_TTL,
            },
        )
    )


def retrieve(
    db: Session,
    subject: Subject,
    course_id: UUID,
    query: str,
    edition_id: UUID | None = None,
    *,
    require_sufficient: bool = False,
) -> RetrievalPacket:
    """Authorize first, then return at most five verified current-edition hits."""
    normalized_query = _normalize_query(query)
    try:
        course, scope = authorize_course(db, subject, course_id, "corpus.read")
    except ResourceNotFound:
        raise
    if course.edition_id is None or (edition_id is not None and edition_id != course.edition_id):
        raise ResourceNotFound("Resource not found.")
    publication_revision = current_published_revision(db, course)
    if publication_revision is None:
        raise ResourceNotFound("Resource not found.")

    query_hash = _query_hash(normalized_query, require_sufficient=require_sufficient)
    now = datetime.now(UTC)
    _maintain_cache(db, scope.subject_id, now)
    cache = db.scalar(
        select(RetrievalCache).where(
            RetrievalCache.subject_id == scope.subject_id,
            RetrievalCache.entitlement_version == scope.entitlement_version,
            RetrievalCache.course_id == course.id,
            RetrievalCache.edition_id == course.edition_id,
            RetrievalCache.publication_revision == publication_revision,
            RetrievalCache.query_hash == query_hash,
            RetrievalCache.retrieval_version == RETRIEVAL_VERSION,
            RetrievalCache.expires_at > now,
        )
    )
    if cache is not None:
        cached_fragments = _cached_fragments(db, cache, course, scope, publication_revision)
        if cached_fragments is not None:
            cached_hits = tuple(
                _make_hit(fragment, normalized_query) for fragment in cached_fragments
            )
            return RetrievalPacket(
                subject_id=scope.subject_id,
                entitlement_version=scope.entitlement_version,
                course_id=course.id,
                edition_id=course.edition_id,
                publication_revision=publication_revision,
                query_hash=query_hash,
                retrieval_version=RETRIEVAL_VERSION,
                hits=cached_hits,
                cache_hit=True,
            )

    ranked = _ranked_fragments(
        db,
        course,
        scope,
        publication_revision,
        normalized_query,
        require_sufficient=require_sufficient,
    )
    hits = tuple(_make_hit(fragment, normalized_query) for fragment in ranked)
    _store_cache(
        db,
        scope=scope,
        course=course,
        publication_revision=publication_revision,
        query_hash=query_hash,
        fragment_ids=[str(hit.fragment_id) for hit in hits],
        now=now,
    )
    _prune_subject_cache(db, scope.subject_id)
    return RetrievalPacket(
        subject_id=scope.subject_id,
        entitlement_version=scope.entitlement_version,
        course_id=course.id,
        edition_id=course.edition_id,
        publication_revision=publication_revision,
        query_hash=query_hash,
        retrieval_version=RETRIEVAL_VERSION,
        hits=hits,
        cache_hit=False,
    )


def retrieve_context_hit(
    db: Session,
    subject: Subject,
    course_id: UUID,
    edition_id: UUID,
    fragment_id: UUID,
) -> RetrievalHit:
    """Reauthorize and load one exact current fragment selected by the learner."""
    course, scope = authorize_course(db, subject, course_id, "corpus.read")
    if course.edition_id != edition_id:
        raise ResourceNotFound("Resource not found.")
    publication_revision = current_published_revision(db, course)
    if publication_revision is None:
        raise ResourceNotFound("Resource not found.")
    fragment = db.scalar(
        select(SourceFragment).where(
            SourceFragment.id == fragment_id,
            *_scope_predicates(course, scope, publication_revision),
        )
    )
    if fragment is None:
        raise ResourceNotFound("Resource not found.")
    return _make_hit(fragment, "")


router = APIRouter(prefix="/api/v1")


@router.get("/courses/{id}/search", response_model=SearchHitList, tags=["courses"])
def search_course(
    id: UUID,
    query: Annotated[str, Query(min_length=1, max_length=1000)],
    subject: Annotated[Subject, Depends(get_subject)],
    db: Annotated[Session, Depends(get_db)],
    response: Response,
    edition_id: UUID | None = None,
) -> SearchHitList:
    try:
        packet = retrieve(db, subject, id, query, edition_id)
        db.commit()
    except RetrievalQueryInvalid as error:
        db.rollback()
        raise HTTPException(status_code=422, detail="Поисковый запрос некорректен.") from error
    except ResourceNotFound as error:
        db.rollback()
        raise HTTPException(status_code=404, detail="Материал не найден.") from error
    except FragmentIntegrityError as error:
        db.rollback()
        raise HTTPException(status_code=503, detail="Материал временно недоступен.") from error
    except SQLAlchemyError as error:
        db.rollback()
        raise HTTPException(status_code=503, detail="Поиск временно недоступен.") from error
    response.headers["Cache-Control"] = "private, no-store"
    response.headers["Vary"] = "Cookie"
    response.headers["X-Content-Type-Options"] = "nosniff"
    return SearchHitList(
        hits=[
            SearchHit(
                fragment_id=hit.fragment_id,
                edition_id=hit.edition_id,
                title=hit.title,
                snippet=hit.snippet,
                locator=hit.locator,
            )
            for hit in packet.hits
        ]
    )
