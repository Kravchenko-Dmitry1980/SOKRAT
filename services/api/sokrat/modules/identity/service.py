"""Identity operations with persistent session, token, and rate-limit state."""

from __future__ import annotations

import base64
import hashlib
import hmac
import secrets
import time
from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

from argon2 import PasswordHasher, Type
from argon2.exceptions import InvalidHashError, VerificationError, VerifyMismatchError
from sqlalchemy import case, delete, or_, select, text, update
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.orm import Session as DatabaseSession

from ...config import Settings
from .models import (
    Invitation,
    LoginSession,
    LoginThrottle,
    Membership,
    Organization,
    ResetToken,
    RoleAssignment,
    Subject,
)

SESSION_COOKIE = "sokrat_session"
PRE_SESSION_COOKIE = "sokrat_pre_session"
SESSION_IDLE_LIMIT = timedelta(hours=12)
SESSION_ABSOLUTE_LIMIT = timedelta(days=7)
INVITATION_MAX_AGE = timedelta(days=7)
RESET_MAX_AGE = timedelta(minutes=30)
LOGIN_WINDOW = timedelta(minutes=15)
LOGIN_FAILURE_LIMIT = 5
LOGIN_IP_FAILURE_LIMIT = 100
PASSWORD_HASHER = PasswordHasher(type=Type.ID)
_DUMMY_PASSWORD_HASH = PASSWORD_HASHER.hash(secrets.token_urlsafe(32))


class IdentityConfigurationError(RuntimeError):
    """Raised when auth cannot run without configured project secrets."""


class IdentityTokenInvalid(ValueError):
    """Raised for expired, consumed, or unknown one-time identity tokens."""


class IdentityConflict(ValueError):
    """Raised when an identity record cannot be created in its current state."""


class AdministratorAlreadyExists(IdentityConflict):
    """Raised when first-admin setup encounters an existing admin role."""


class LoginRateLimited(RuntimeError):
    """Raised after the persistent account-and-IP login threshold is reached."""


def utc_now() -> datetime:
    return datetime.now(UTC)


def normalize_login(value: str) -> str:
    return value.strip().casefold()


def hash_password(password: str) -> str:
    return PASSWORD_HASHER.hash(password)


def verify_password(encoded: str, password: str) -> bool:
    try:
        return PASSWORD_HASHER.verify(encoded, password)
    except (InvalidHashError, VerificationError, VerifyMismatchError):
        return False


def _secret(settings: Settings, field: str) -> bytes:
    configured = getattr(settings, field)
    value = configured.get_secret_value().strip() if configured else ""
    if len(value) < 32:
        raise IdentityConfigurationError("Identity security configuration is unavailable")
    return value.encode("utf-8")


def _digest(settings: Settings, purpose: str, value: str) -> str:
    return hmac.new(
        _secret(settings, "token_pepper"),
        f"{purpose}:{value}".encode(),
        hashlib.sha256,
    ).hexdigest()


def _mac(secret: bytes, purpose: str, value: str) -> str:
    return hmac.new(secret, f"{purpose}:{value}".encode(), hashlib.sha256).hexdigest()


def _b64(value: bytes) -> str:
    return base64.urlsafe_b64encode(value).rstrip(b"=").decode("ascii")


def create_pre_session(settings: Settings) -> tuple[str, str]:
    secret = _secret(settings, "session_secret")
    issued = str(int(time.time()))
    nonce = secrets.token_urlsafe(32)
    signed_value = f"{issued}.{nonce}"
    cookie = (
        f"{signed_value}.{_b64(hmac.new(secret, signed_value.encode(), hashlib.sha256).digest())}"
    )
    csrf = _mac(secret, "pre-csrf", signed_value)
    return cookie, csrf


def session_csrf(settings: Settings, raw_session_token: str) -> str:
    return _mac(_secret(settings, "session_secret"), "session-csrf", raw_session_token)


def expected_csrf(
    settings: Settings, pre_cookie: str | None, session_token: str | None
) -> str | None:
    secret = _secret(settings, "session_secret")
    if session_token:
        return _mac(secret, "session-csrf", session_token)
    if not pre_cookie:
        return None
    try:
        issued, nonce, supplied_mac = pre_cookie.split(".", maxsplit=2)
        timestamp = int(issued)
    except (ValueError, TypeError):
        return None
    now = int(time.time())
    if timestamp > now or now - timestamp > 15 * 60:
        return None
    signed_value = f"{issued}.{nonce}"
    expected_mac = _b64(hmac.new(secret, signed_value.encode(), hashlib.sha256).digest())
    if not hmac.compare_digest(supplied_mac, expected_mac):
        return None
    return _mac(secret, "pre-csrf", signed_value)


def user_roles(subject: Subject) -> list[str]:
    return sorted(assignment.role for assignment in subject.assignments)


def _claim_login_bucket(
    db: DatabaseSession,
    key_hash: str,
    now: datetime,
    cutoff: datetime,
    failure_limit: int,
) -> int | None:
    insert = pg_insert(LoginThrottle).values(
        key_hash=key_hash,
        window_started_at=now,
        failed_count=1,
    )
    throttle = insert.on_conflict_do_update(
        index_elements=[LoginThrottle.key_hash],
        set_={
            "window_started_at": case(
                (LoginThrottle.window_started_at <= cutoff, now),
                else_=LoginThrottle.window_started_at,
            ),
            "failed_count": case(
                (LoginThrottle.window_started_at <= cutoff, 1),
                (LoginThrottle.failed_count < failure_limit, LoginThrottle.failed_count + 1),
                else_=LoginThrottle.failed_count,
            ),
        },
        where=or_(
            LoginThrottle.window_started_at <= cutoff,
            LoginThrottle.failed_count < failure_limit,
        ),
    ).returning(LoginThrottle.failed_count)
    return db.scalar(throttle)


def authenticate(
    db: DatabaseSession,
    settings: Settings,
    login: str,
    password: str,
    remote_address: str,
    existing_session_token: str | None,
) -> tuple[Subject, str] | None:
    normalized = normalize_login(login)
    now = utc_now()
    cutoff = now - LOGIN_WINDOW
    db.execute(delete(LoginThrottle).where(LoginThrottle.window_started_at <= cutoff))
    address_key = _digest(settings, "login-throttle-address", remote_address)
    throttle_key = _digest(settings, "login-throttle", f"{normalized}:{remote_address}")
    address_attempt = _claim_login_bucket(db, address_key, now, cutoff, LOGIN_IP_FAILURE_LIMIT)
    account_address_attempt = _claim_login_bucket(
        db, throttle_key, now, cutoff, LOGIN_FAILURE_LIMIT
    )
    if address_attempt is None or account_address_attempt is None:
        db.rollback()
        raise LoginRateLimited

    subject = db.scalar(select(Subject).where(Subject.login == normalized).with_for_update())
    encoded = subject.password_hash if subject and subject.password_hash else _DUMMY_PASSWORD_HASH
    valid_password = verify_password(encoded, password)
    if not subject or not subject.is_active or not subject.password_hash or not valid_password:
        db.commit()
        return None

    db.execute(
        update(LoginThrottle)
        .where(LoginThrottle.key_hash.in_((address_key, throttle_key)))
        .values(window_started_at=now, failed_count=0)
    )
    if existing_session_token:
        existing_hash = _digest(settings, "session", existing_session_token)
        previous_session = db.scalar(
            select(LoginSession).where(LoginSession.token_hash == existing_hash).with_for_update()
        )
        if previous_session and previous_session.revoked_at is None:
            previous_session.revoked_at = now

    raw_token = secrets.token_urlsafe(32)
    db.add(
        LoginSession(
            subject_id=subject.id,
            token_hash=_digest(settings, "session", raw_token),
            created_at=now,
            last_seen_at=now,
            expires_at=now + SESSION_ABSOLUTE_LIMIT,
        )
    )
    db.commit()
    return subject, raw_token


def load_session_subject(
    db: DatabaseSession,
    settings: Settings,
    raw_token: str | None,
    *,
    now: datetime | None = None,
) -> Subject | None:
    if not raw_token:
        return None
    current = now or utc_now()
    token_hash = _digest(settings, "session", raw_token)
    stored = db.scalar(
        select(LoginSession).where(
            LoginSession.token_hash == token_hash, LoginSession.revoked_at.is_(None)
        )
    )
    if (
        stored is None
        or stored.expires_at <= current
        or stored.last_seen_at + SESSION_IDLE_LIMIT <= current
    ):
        return None
    subject = db.scalar(
        select(Subject).where(Subject.id == stored.subject_id, Subject.is_active.is_(True))
    )
    if subject is None:
        return None
    if stored.last_seen_at + timedelta(minutes=5) <= current:
        stored.last_seen_at = current
        db.commit()
    return subject


def issue_session(
    db: DatabaseSession,
    settings: Settings,
    subject: Subject,
    existing_session_token: str | None = None,
) -> str:
    now = utc_now()
    if existing_session_token:
        previous_hash = _digest(settings, "session", existing_session_token)
        previous = db.scalar(
            select(LoginSession).where(LoginSession.token_hash == previous_hash).with_for_update()
        )
        if previous and previous.revoked_at is None:
            previous.revoked_at = now
    raw_token = secrets.token_urlsafe(32)
    db.add(
        LoginSession(
            subject_id=subject.id,
            token_hash=_digest(settings, "session", raw_token),
            created_at=now,
            last_seen_at=now,
            expires_at=now + SESSION_ABSOLUTE_LIMIT,
        )
    )
    return raw_token


def create_invitation(
    db: DatabaseSession,
    settings: Settings,
    subject_id: UUID,
    role: str,
    expires_at: datetime,
    actor_id: UUID,
    org_id: UUID,
) -> tuple[Invitation, str]:
    now = utc_now()
    if expires_at.tzinfo is None or not now < expires_at <= now + INVITATION_MAX_AGE:
        raise IdentityConflict("Invitation expiry is outside the allowed window")
    subject = db.scalar(select(Subject).where(Subject.id == subject_id).with_for_update())
    if subject is None:
        subject = Subject(
            id=subject_id,
            login=None,
            display_name="Новый пользователь",
            password_hash=None,
            is_active=False,
        )
        db.add(subject)
        db.flush()
    elif subject.is_active or subject.login is not None:
        raise IdentityConflict("Invitation subject is not a pending account")

    active_invitation = db.scalar(
        select(Invitation)
        .where(
            Invitation.subject_id == subject_id,
            Invitation.used_at.is_(None),
            Invitation.revoked_at.is_(None),
            Invitation.expires_at > now,
        )
        .order_by(Invitation.created_at.desc())
        .limit(1)
        .with_for_update()
    )
    if active_invitation is not None and active_invitation.org_id != org_id:
        raise IdentityConflict("An active invitation already belongs to another organization")

    db.execute(
        update(Invitation)
        .where(
            Invitation.subject_id == subject_id,
            Invitation.org_id == org_id,
            Invitation.used_at.is_(None),
            Invitation.revoked_at.is_(None),
        )
        .values(revoked_at=now)
    )

    raw_token = secrets.token_urlsafe(32)
    invitation = Invitation(
        org_id=org_id,
        subject_id=subject_id,
        role=role,
        token_hash=_digest(settings, "invitation", raw_token),
        created_at=now,
        expires_at=expires_at,
        created_by=actor_id,
    )
    db.add(invitation)
    db.commit()
    db.refresh(invitation)
    return invitation, raw_token


def accept_invitation(
    db: DatabaseSession,
    settings: Settings,
    raw_token: str,
    login: str,
    password: str,
    existing_session_token: str | None = None,
    *,
    commit: bool = True,
) -> tuple[Subject, str]:
    now = utc_now()
    digest = _digest(settings, "invitation", raw_token)
    invitation_identity = db.execute(
        select(Invitation.id, Invitation.subject_id).where(Invitation.token_hash == digest)
    ).first()
    if invitation_identity is None:
        raise IdentityTokenInvalid
    subject = db.scalar(
        select(Subject).where(Subject.id == invitation_identity.subject_id).with_for_update()
    )
    invitation = db.scalar(
        select(Invitation)
        .where(
            Invitation.id == invitation_identity.id,
            Invitation.used_at.is_(None),
            Invitation.revoked_at.is_(None),
            Invitation.expires_at > now,
        )
        .with_for_update()
    )
    normalized = normalize_login(login)
    existing_login = db.scalar(select(Subject.id).where(Subject.login == normalized))
    if invitation is None or subject is None or subject.is_active or subject.login is not None:
        raise IdentityTokenInvalid
    if existing_login is not None:
        raise IdentityConflict("Login is already assigned")

    subject.login = normalized
    subject.display_name = normalized
    subject.password_hash = hash_password(password)
    subject.is_active = True
    subject.assignments.append(RoleAssignment(role=invitation.role))
    if invitation.org_id is not None:
        db.add(
            Membership(
                org_id=invitation.org_id,
                subject_id=subject.id,
                role=invitation.role,
            )
        )
    invitation.used_at = now
    db.execute(
        update(Invitation)
        .where(
            Invitation.subject_id == subject.id,
            Invitation.id != invitation.id,
            Invitation.used_at.is_(None),
            Invitation.revoked_at.is_(None),
        )
        .values(revoked_at=now)
    )
    raw_session = issue_session(db, settings, subject, existing_session_token)
    if commit:
        db.commit()
    return subject, raw_session


def create_reset_token(
    db: DatabaseSession,
    settings: Settings,
    subject_id: UUID,
    expires_at: datetime,
    actor_id: UUID,
) -> tuple[ResetToken, str]:
    now = utc_now()
    if expires_at.tzinfo is None or not now < expires_at <= now + RESET_MAX_AGE:
        raise IdentityConflict("Reset expiry is outside the allowed window")
    subject = db.scalar(select(Subject).where(Subject.id == subject_id).with_for_update())
    if subject is None or not subject.is_active:
        raise IdentityTokenInvalid
    db.execute(
        update(ResetToken)
        .where(
            ResetToken.subject_id == subject_id,
            ResetToken.used_at.is_(None),
            ResetToken.revoked_at.is_(None),
        )
        .values(revoked_at=now)
    )
    raw_token = secrets.token_urlsafe(32)
    reset_token = ResetToken(
        subject_id=subject_id,
        token_hash=_digest(settings, "password-reset", raw_token),
        created_at=now,
        expires_at=expires_at,
        created_by=actor_id,
    )
    db.add(reset_token)
    db.commit()
    db.refresh(reset_token)
    return reset_token, raw_token


def reset_password(
    db: DatabaseSession,
    settings: Settings,
    raw_token: str,
    password: str,
    *,
    commit: bool = True,
) -> None:
    now = utc_now()
    digest = _digest(settings, "password-reset", raw_token)
    subject_id = db.scalar(select(ResetToken.subject_id).where(ResetToken.token_hash == digest))
    if subject_id is None:
        raise IdentityTokenInvalid
    subject = db.scalar(select(Subject).where(Subject.id == subject_id).with_for_update())
    reset_token = db.scalar(
        select(ResetToken)
        .where(
            ResetToken.token_hash == digest,
            ResetToken.subject_id == subject_id,
            ResetToken.used_at.is_(None),
            ResetToken.revoked_at.is_(None),
            ResetToken.expires_at > now,
        )
        .with_for_update()
    )
    if reset_token is None or subject is None or not subject.is_active:
        raise IdentityTokenInvalid
    subject.password_hash = hash_password(password)
    reset_token.used_at = now
    db.execute(
        update(ResetToken)
        .where(
            ResetToken.subject_id == subject.id,
            ResetToken.id != reset_token.id,
            ResetToken.used_at.is_(None),
            ResetToken.revoked_at.is_(None),
        )
        .values(revoked_at=now)
    )
    db.execute(
        update(LoginSession)
        .where(LoginSession.subject_id == subject.id, LoginSession.revoked_at.is_(None))
        .values(revoked_at=now)
    )
    if commit:
        db.commit()


def has_administrator(db: DatabaseSession) -> bool:
    return (
        db.scalar(select(RoleAssignment.subject_id).where(RoleAssignment.role == "admin").limit(1))
        is not None
    )


def create_first_admin(engine, login: str, display_name: str, password: str) -> UUID:
    normalized = normalize_login(login)
    if not 3 <= len(normalized) <= 120 or not 8 <= len(password) <= 128:
        raise IdentityConflict("Login or password is outside the allowed length")
    with DatabaseSession(engine) as db, db.begin():
        db.execute(text("SELECT pg_advisory_xact_lock(1397704274)"))
        if has_administrator(db):
            raise AdministratorAlreadyExists("An administrator already exists")
        subject = Subject(
            login=normalized,
            display_name=display_name.strip()[:200] or normalized,
            password_hash=hash_password(password),
            is_active=True,
        )
        subject.assignments.append(RoleAssignment(role="admin"))
        db.add(subject)
        db.flush()
        _create_owner_workspace(db, subject)
        subject_id = subject.id
    return subject_id


def _create_owner_workspace(db: DatabaseSession, subject: Subject) -> Organization:
    organization = Organization(
        slug=f"local-owner-{uuid4().hex}",
        name="Локальная рабочая область",
    )
    db.add(organization)
    db.flush()
    db.add(Membership(org_id=organization.id, subject_id=subject.id, role="admin"))
    return organization


def bootstrap_admin_organization(engine, login: str) -> UUID:
    """Give the sole unscoped first admin a separate, empty local organization."""
    normalized = normalize_login(login)
    if not 3 <= len(normalized) <= 120:
        raise IdentityConflict("Login is outside the allowed length")

    with DatabaseSession(engine) as db, db.begin():
        db.execute(text("SELECT pg_advisory_xact_lock(1397704274)"))
        subject = db.scalar(
            select(Subject)
            .join(RoleAssignment, RoleAssignment.subject_id == Subject.id)
            .where(
                Subject.login == normalized,
                Subject.is_active.is_(True),
                RoleAssignment.role == "admin",
            )
        )
        admin_ids = db.scalars(
            select(RoleAssignment.subject_id).where(RoleAssignment.role == "admin")
        ).all()
        if subject is None or len(admin_ids) != 1 or admin_ids[0] != subject.id:
            raise IdentityConflict("Only the sole active first administrator can be bootstrapped")
        existing_memberships = db.scalars(
            select(Membership).where(Membership.subject_id == subject.id)
        ).all()
        if existing_memberships:
            raise IdentityConflict("The administrator already has an organization membership")
        organization = _create_owner_workspace(db, subject)
        organization_id = organization.id
    return organization_id


def reset_admin_password(engine, login: str, password: str) -> UUID:
    """Reset one active admin's password and invalidate its existing credentials."""
    normalized = normalize_login(login)
    if not 3 <= len(normalized) <= 120 or not 8 <= len(password) <= 128:
        raise IdentityConflict("Login or password is outside the allowed length")

    now = utc_now()
    admin_subject_ids = select(RoleAssignment.subject_id).where(RoleAssignment.role == "admin")
    with DatabaseSession(engine) as db, db.begin():
        subject = db.scalar(
            select(Subject)
            .where(
                Subject.login == normalized,
                Subject.is_active.is_(True),
                Subject.id.in_(admin_subject_ids),
            )
            .with_for_update()
        )
        if subject is None:
            raise IdentityConflict("No active administrator matches this login")

        subject.password_hash = hash_password(password)
        db.execute(
            update(LoginSession)
            .where(LoginSession.subject_id == subject.id, LoginSession.revoked_at.is_(None))
            .values(revoked_at=now)
        )
        db.execute(
            update(ResetToken)
            .where(
                ResetToken.subject_id == subject.id,
                ResetToken.used_at.is_(None),
                ResetToken.revoked_at.is_(None),
            )
            .values(revoked_at=now)
        )
        subject_id = subject.id
    return subject_id
