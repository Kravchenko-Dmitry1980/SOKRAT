"""Persistent, privacy-preserving limits for sensitive identity and access attempts."""

from __future__ import annotations

from sqlalchemy import delete, update
from sqlalchemy.orm import Session

from ...config import Settings
from .models import LoginThrottle
from .service import LOGIN_FAILURE_LIMIT, LOGIN_WINDOW, _claim_login_bucket, _digest, utc_now


class SensitiveAttemptRateLimited(RuntimeError):
    """Raised when a sensitive action exceeds its shared attempt bucket."""


def _sensitive_attempt_key(
    settings: Settings,
    purpose: str,
    principal_id: str | None,
    remote_address: str,
) -> str:
    principal = principal_id or "unresolved"
    return _digest(
        settings,
        f"sensitive-attempt-{purpose}",
        f"{principal}:{remote_address}",
    )


def record_sensitive_failure(
    db: Session,
    settings: Settings,
    purpose: str,
    principal_id: str | None,
    remote_address: str,
) -> str:
    """Persist one failed attempt and return its HMAC bucket key."""
    now = utc_now()
    cutoff = now - LOGIN_WINDOW
    db.execute(delete(LoginThrottle).where(LoginThrottle.window_started_at <= cutoff))
    key_hash = _sensitive_attempt_key(settings, purpose, principal_id, remote_address)
    attempt = _claim_login_bucket(db, key_hash, now, cutoff, LOGIN_FAILURE_LIMIT)
    if attempt is None:
        db.rollback()
        raise SensitiveAttemptRateLimited
    db.commit()
    return key_hash


def clear_sensitive_failures(
    db: Session,
    settings: Settings,
    purpose: str,
    principal_id: str | None,
    remote_address: str,
) -> None:
    """Clear a principal's failure bucket after a successful action."""
    key_hash = _sensitive_attempt_key(settings, purpose, principal_id, remote_address)
    db.execute(
        update(LoginThrottle).where(LoginThrottle.key_hash == key_hash).values(failed_count=0)
    )
