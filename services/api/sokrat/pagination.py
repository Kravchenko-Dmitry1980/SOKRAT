"""Opaque keyset cursors for bounded collection reads."""

from __future__ import annotations

import base64
import binascii
import json
from dataclasses import dataclass
from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy import and_, or_
from sqlalchemy.orm import Session
from sqlalchemy.sql import ColumnElement, Select

_MAX_CURSOR_LENGTH = 200


@dataclass(frozen=True)
class CursorPosition:
    timestamp: datetime
    item_id: UUID


def encode_cursor(timestamp: datetime, item_id: UUID) -> str:
    if timestamp.tzinfo is None or timestamp.utcoffset() is None:
        raise ValueError("Cursor timestamp must include a timezone.")
    payload = json.dumps(
        {
            "at": timestamp.astimezone(UTC).isoformat().replace("+00:00", "Z"),
            "id": str(item_id),
            "v": 1,
        },
        separators=(",", ":"),
        sort_keys=True,
    ).encode("ascii")
    cursor = base64.urlsafe_b64encode(payload).decode("ascii").rstrip("=")
    if len(cursor) > _MAX_CURSOR_LENGTH:
        raise ValueError("Generated cursor exceeds its length limit.")
    return cursor


def decode_cursor(value: str | None) -> CursorPosition | None:
    if value is None:
        return None
    if not value or len(value) > _MAX_CURSOR_LENGTH:
        raise ValueError("Invalid cursor.")
    try:
        raw = base64.b64decode(value + "=" * (-len(value) % 4), altchars=b"-_", validate=True)
        if len(raw) > 512:
            raise ValueError("Invalid cursor.")
        payload = json.loads(raw)
        if not isinstance(payload, dict) or set(payload) != {"at", "id", "v"}:
            raise ValueError("Invalid cursor.")
        if payload["v"] != 1 or not isinstance(payload["at"], str):
            raise ValueError("Invalid cursor.")
        if not isinstance(payload["id"], str):
            raise ValueError("Invalid cursor.")
        timestamp_text = payload["at"]
        if timestamp_text.endswith("Z"):
            timestamp_text = timestamp_text[:-1] + "+00:00"
        timestamp = datetime.fromisoformat(timestamp_text)
        if timestamp.tzinfo is None or timestamp.utcoffset() is None:
            raise ValueError("Invalid cursor.")
        return CursorPosition(timestamp=timestamp.astimezone(UTC), item_id=UUID(payload["id"]))
    except (binascii.Error, json.JSONDecodeError, TypeError, KeyError, OverflowError) as error:
        raise ValueError("Invalid cursor.") from error


def _cursor_predicate(
    timestamp_column: ColumnElement[datetime],
    id_column: ColumnElement[UUID],
    position: CursorPosition,
    *,
    descending: bool,
) -> ColumnElement[bool]:
    operator = "<" if descending else ">"
    timestamp_comparison = (
        timestamp_column < position.timestamp
        if operator == "<"
        else timestamp_column > position.timestamp
    )
    id_comparison = id_column < position.item_id if descending else id_column > position.item_id
    return or_(
        timestamp_comparison,
        and_(timestamp_column == position.timestamp, id_comparison),
    )


def read_cursor_page[T](
    db: Session,
    statement: Select[tuple[T]],
    *,
    timestamp_column: ColumnElement[datetime],
    id_column: ColumnElement[UUID],
    timestamp_attribute: str,
    cursor: CursorPosition | None,
    limit: int,
    descending: bool = True,
) -> tuple[list[T], str | None]:
    if cursor is not None:
        statement = statement.where(
            _cursor_predicate(
                timestamp_column,
                id_column,
                cursor,
                descending=descending,
            )
        )
    timestamp_order = timestamp_column.desc() if descending else timestamp_column.asc()
    id_order = id_column.desc() if descending else id_column.asc()
    rows = list(db.scalars(statement.order_by(timestamp_order, id_order).limit(limit + 1)).all())
    has_more = len(rows) > limit
    page = rows[:limit]
    next_cursor = None
    if has_more and page:
        last = page[-1]
        next_cursor = encode_cursor(getattr(last, timestamp_attribute), last.id)
    return page, next_cursor
