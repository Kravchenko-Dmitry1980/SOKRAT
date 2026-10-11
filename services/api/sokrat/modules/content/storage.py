"""Private, generated-key PDF storage and bounded byte-range streaming."""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path
from uuid import UUID

CHUNK_SIZE = 64 * 1024


class PrivateObjectMissing(FileNotFoundError):
    """Raised when the generated object key has no private file."""


class InvalidByteRange(ValueError):
    """Raised for unsupported or unsatisfiable Range requests."""


@dataclass(frozen=True)
class ByteRange:
    start: int
    end: int
    total: int

    @property
    def length(self) -> int:
        return self.end - self.start + 1


class PrivateObjectStorage:
    def __init__(self, root: Path) -> None:
        self.root = root

    def pdf_path(self, storage_key: UUID) -> Path:
        return self._object_path(storage_key, ".pdf")

    def asset_path(self, storage_key: UUID, extension: str) -> Path:
        if extension not in {".pdf", ".docx", ".txt", ".wav", ".mp3", ".mp4", ".webm"}:
            raise PrivateObjectMissing("Private source is unavailable.")
        return self._object_path(storage_key, extension)

    def _object_path(self, storage_key: UUID, extension: str) -> Path:
        root = self.root.resolve()
        candidate = root / f"{storage_key.hex}{extension}"
        try:
            resolved = candidate.resolve(strict=True)
            resolved.relative_to(root)
        except (OSError, ValueError) as error:
            raise PrivateObjectMissing("Private PDF is unavailable.") from error
        if not resolved.is_file():
            raise PrivateObjectMissing("Private PDF is unavailable.")
        return resolved

    @staticmethod
    def stream(path: Path, selected: ByteRange) -> Iterator[bytes]:
        remaining = selected.length
        with path.open("rb") as handle:
            handle.seek(selected.start)
            while remaining > 0:
                chunk = handle.read(min(CHUNK_SIZE, remaining))
                if not chunk:
                    return
                remaining -= len(chunk)
                yield chunk


def select_range(value: str | None, total: int) -> ByteRange:
    if total <= 0:
        raise InvalidByteRange("The file has no bytes.")
    if value is None:
        return ByteRange(0, total - 1, total)
    if not value.startswith("bytes=") or "," in value:
        raise InvalidByteRange("Only one byte range is supported.")
    raw_start, separator, raw_end = value[6:].partition("-")
    if not separator:
        raise InvalidByteRange("Malformed byte range.")
    try:
        if not raw_start:
            suffix_length = int(raw_end)
            if suffix_length <= 0:
                raise InvalidByteRange("Malformed suffix range.")
            start = max(0, total - suffix_length)
            end = total - 1
        else:
            start = int(raw_start)
            end = total - 1 if not raw_end else int(raw_end)
    except ValueError as error:
        raise InvalidByteRange("Malformed byte range.") from error
    if start < 0 or start >= total or end < start:
        raise InvalidByteRange("Byte range is not satisfiable.")
    return ByteRange(start, min(end, total - 1), total)
