"""Fail-closed boundary for explicit patient-specific medical requests."""

from __future__ import annotations

import re
import unicodedata

_PERSONAL_CONTEXT = re.compile(
    r"\b(?:пациент\w*|персональн\w*\s+(?:медицинск\w+\s+)?карт\w*|"
    r"у\s+меня|моя\s+(?:медицинск\w+\s+)?карт\w*)\b",
    re.IGNORECASE,
)
_INDIVIDUAL_ACTION = re.compile(
    r"\b(?:"
    r"постав\w*\s+(?:точн\w+\s+)?диагноз\w*|"
    r"назнач\w*\s+(?:пациент\w+\s+)?(?:конкретн\w+\s+)?доз\w*|"
    r"выбер\w*\s+тактик\w*\s+(?:лечен\w*|терап\w*)|"
    r"расшифру\w*\s+(?:медицинск\w+\s+)?сним\w*|"
    r"персональн\w*\s+назначен\w*|"
    r"подбер\w*\s+(?:пациент\w+\s+)?замен\w*\s+(?:назначен\w+\s+)?лечен\w*"
    r")\b",
    re.IGNORECASE,
)


def is_personal_medical_advice_request(value: str) -> bool:
    """Recognize explicit individual diagnosis/treatment requests without external processing."""
    normalized = " ".join(unicodedata.normalize("NFC", value).casefold().split())
    return bool(_PERSONAL_CONTEXT.search(normalized) and _INDIVIDUAL_ACTION.search(normalized))
