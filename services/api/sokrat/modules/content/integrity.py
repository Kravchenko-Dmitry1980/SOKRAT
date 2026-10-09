"""Stable integrity hashing for imported source fragments."""

from __future__ import annotations

import hashlib
import hmac
from collections.abc import Mapping

from pydantic import TypeAdapter, ValidationError

from .models import SourceFragment
from .schemas import Locator

_LOCATOR_ADAPTER = TypeAdapter(Locator)


class FragmentIntegrityError(RuntimeError):
    """A stored fragment does not match its canonical source locator or hash."""


def fragment_content_hash(locator: Mapping[str, str | int | None], text: str) -> str:
    """Bind the stored UTF-8 text to its typed source locator."""
    encoded_locator = "&".join(f"{key}={locator[key]}" for key in sorted(locator))
    return hashlib.sha256(f"{encoded_locator}\x00{text}".encode()).hexdigest()


def verified_fragment_locator(fragment: SourceFragment) -> dict[str, object]:
    try:
        locator = _LOCATOR_ADAPTER.validate_python(fragment.locator)
    except ValidationError as error:
        raise FragmentIntegrityError("Stored source locator is invalid.") from error
    expected_hash = fragment_content_hash(fragment.locator, fragment.text)
    if not hmac.compare_digest(fragment.content_hash, expected_hash):
        raise FragmentIntegrityError("Stored source content hash is invalid.")
    return locator.model_dump(mode="json")
