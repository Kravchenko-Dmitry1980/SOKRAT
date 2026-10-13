"""HTTP routes for login, persistent sessions, invitations, and recovery."""

from __future__ import annotations

from collections.abc import Iterator
from datetime import datetime, timedelta
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from sqlalchemy import select
from sqlalchemy.orm import Session as DatabaseSession

from ...config import Settings
from ...db import create_database_engine
from .models import Invitation, LoginSession, Membership, ResetToken, Subject
from .schemas import (
    AcceptInviteInput,
    AdminTokenIssueView,
    CsrfView,
    InvitationInput,
    LoginInput,
    ResetPasswordInput,
    ResetTokenInput,
    UserView,
)
from .service import (
    PRE_SESSION_COOKIE,
    SESSION_ABSOLUTE_LIMIT,
    SESSION_COOKIE,
    IdentityConfigurationError,
    IdentityConflict,
    IdentityTokenInvalid,
    LoginRateLimited,
    _digest,
    accept_invitation,
    authenticate,
    create_invitation,
    create_pre_session,
    create_reset_token,
    load_session_subject,
    reset_password,
    session_csrf,
    user_roles,
    utc_now,
)
from .throttle import (
    SensitiveAttemptRateLimited,
    clear_sensitive_failures,
    record_sensitive_failure,
)

router = APIRouter(prefix="/api/v1")


def get_db(request: Request) -> Iterator[DatabaseSession]:
    engine = request.app.state.database_engine
    if engine is None:
        settings: Settings = request.app.state.settings
        if settings.database_url is None:
            raise HTTPException(status_code=503, detail="Identity storage is unavailable.")
        try:
            engine = create_database_engine(settings)
        except Exception as error:
            raise HTTPException(
                status_code=503, detail="Identity storage is unavailable."
            ) from error
        request.app.state.database_engine = engine
        request.app.state.owns_database_engine = True
    with DatabaseSession(engine) as db:
        yield db


def get_subject(
    request: Request,
    db: Annotated[DatabaseSession, Depends(get_db)],
) -> Subject:
    settings: Settings = request.app.state.settings
    try:
        subject = load_session_subject(
            db,
            settings,
            request.cookies.get(SESSION_COOKIE),
        )
    except IdentityConfigurationError as error:
        raise HTTPException(
            status_code=503, detail="Identity security configuration is unavailable."
        ) from error
    if subject is None:
        raise HTTPException(status_code=401, detail="Требуется вход.")
    return subject


def get_admin(subject: Annotated[Subject, Depends(get_subject)]) -> Subject:
    if "admin" not in user_roles(subject):
        raise HTTPException(status_code=403, detail="Действие доступно только администратору.")
    return subject


def _invitation_org(db: DatabaseSession, subject: Subject):
    org_ids = sorted(
        set(
            db.scalars(
                select(Membership.org_id).where(
                    Membership.subject_id == subject.id,
                    Membership.role == "admin",
                )
            ).all()
        ),
        key=str,
    )
    if not org_ids:
        raise HTTPException(status_code=403, detail="Нет административных прав в организации.")
    if len(org_ids) != 1:
        raise HTTPException(status_code=409, detail="Выберите единственную рабочую организацию.")
    return org_ids[0]


def view_subject(subject: Subject) -> UserView:
    return UserView(
        id=subject.id,
        display_name=subject.display_name,
        active_org_id=None,
        roles=user_roles(subject),
    )


def configure_cookie(
    response: Response, settings: Settings, name: str, value: str, max_age: int
) -> None:
    response.set_cookie(
        key=name,
        value=value,
        max_age=max_age,
        path="/",
        secure=settings.app_env in {"staging", "production"},
        httponly=True,
        samesite="lax",
    )


def clear_cookie(response: Response, settings: Settings, name: str) -> None:
    response.delete_cookie(
        key=name,
        path="/",
        secure=settings.app_env in {"staging", "production"},
        httponly=True,
        samesite="lax",
    )


def require_expiry(value: datetime, maximum: timedelta) -> None:
    now = utc_now()
    if value.tzinfo is None or not now < value <= now + maximum:
        raise HTTPException(status_code=422, detail="Срок действия выходит за допустимый интервал.")


def record_sensitive_http_failure(
    request: Request,
    db: DatabaseSession,
    settings: Settings,
    purpose: str,
    principal_id: str | None,
) -> None:
    remote_address = request.client.host if request.client else "unknown"
    try:
        record_sensitive_failure(db, settings, purpose, principal_id, remote_address)
    except SensitiveAttemptRateLimited as error:
        raise HTTPException(
            status_code=429, detail="Слишком много попыток. Попробуйте позже."
        ) from error
    except IdentityConfigurationError as error:
        raise HTTPException(
            status_code=503, detail="Identity security configuration is unavailable."
        ) from error


@router.get("/auth/csrf", response_model=CsrfView, tags=["auth"])
def issue_csrf(request: Request, response: Response) -> CsrfView:
    settings: Settings = request.app.state.settings
    session_token = request.cookies.get(SESSION_COOKIE)
    try:
        if session_token:
            token = session_csrf(settings, session_token)
        else:
            pre_cookie, token = create_pre_session(settings)
            configure_cookie(response, settings, PRE_SESSION_COOKIE, pre_cookie, 15 * 60)
    except IdentityConfigurationError as error:
        raise HTTPException(
            status_code=503, detail="Identity security configuration is unavailable."
        ) from error
    return CsrfView(token=token)


@router.post("/auth/login", response_model=UserView, tags=["auth"])
def login(
    payload: LoginInput,
    request: Request,
    response: Response,
    db: Annotated[DatabaseSession, Depends(get_db)],
) -> UserView:
    settings: Settings = request.app.state.settings
    remote_address = request.client.host if request.client else "unknown"
    try:
        result = authenticate(
            db,
            settings,
            payload.login,
            payload.password,
            remote_address,
            request.cookies.get(SESSION_COOKIE),
        )
    except LoginRateLimited as error:
        raise HTTPException(
            status_code=429, detail="Слишком много попыток входа. Попробуйте позже."
        ) from error
    except IdentityConfigurationError as error:
        raise HTTPException(
            status_code=503, detail="Identity security configuration is unavailable."
        ) from error
    if result is None:
        raise HTTPException(status_code=401, detail="Неверный логин или пароль.")
    subject, raw_token = result
    configure_cookie(
        response,
        settings,
        SESSION_COOKIE,
        raw_token,
        int(SESSION_ABSOLUTE_LIMIT.total_seconds()),
    )
    clear_cookie(response, settings, PRE_SESSION_COOKIE)
    return view_subject(subject)


@router.post("/auth/logout", status_code=204, tags=["auth"])
def logout(
    request: Request,
    response: Response,
    subject: Annotated[Subject, Depends(get_subject)],
    db: Annotated[DatabaseSession, Depends(get_db)],
) -> Response:
    settings: Settings = request.app.state.settings
    raw_token = request.cookies.get(SESSION_COOKIE)
    if raw_token:
        token_hash = _digest(settings, "session", raw_token)
        stored = db.scalar(
            select(LoginSession).where(LoginSession.token_hash == token_hash).with_for_update()
        )
        if stored and stored.subject_id == subject.id and stored.revoked_at is None:
            stored.revoked_at = utc_now()
            db.commit()
    clear_cookie(response, settings, SESSION_COOKIE)
    return Response(status_code=204, headers=dict(response.headers))


@router.get("/me", response_model=UserView, tags=["auth"])
def me(subject: Annotated[Subject, Depends(get_subject)]) -> UserView:
    return view_subject(subject)


@router.post("/auth/accept-invite", response_model=UserView, status_code=201, tags=["auth"])
def accept_invite(
    payload: AcceptInviteInput,
    request: Request,
    response: Response,
    db: Annotated[DatabaseSession, Depends(get_db)],
) -> UserView:
    settings: Settings = request.app.state.settings
    try:
        token_hash = _digest(settings, "invitation", payload.token)
        invitation_subject_id = db.scalar(
            select(Invitation.subject_id).where(Invitation.token_hash == token_hash)
        )
    except IdentityConfigurationError as error:
        raise HTTPException(
            status_code=503, detail="Identity security configuration is unavailable."
        ) from error
    principal_id = str(invitation_subject_id) if invitation_subject_id else None
    remote_address = request.client.host if request.client else "unknown"
    try:
        subject, raw_session = accept_invitation(
            db,
            settings,
            payload.token,
            payload.login,
            payload.password,
            request.cookies.get(SESSION_COOKIE),
            commit=False,
        )
    except IdentityTokenInvalid as error:
        record_sensitive_http_failure(request, db, settings, "invitation", principal_id)
        raise HTTPException(
            status_code=400, detail="Приглашение недействительно или истекло."
        ) from error
    except IdentityConflict as error:
        record_sensitive_http_failure(request, db, settings, "invitation", principal_id)
        raise HTTPException(
            status_code=409, detail="Не удалось активировать эту учётную запись."
        ) from error
    except IdentityConfigurationError as error:
        raise HTTPException(
            status_code=503, detail="Identity security configuration is unavailable."
        ) from error
    clear_sensitive_failures(db, settings, "invitation", principal_id, remote_address)
    db.commit()
    configure_cookie(
        response,
        settings,
        SESSION_COOKIE,
        raw_session,
        int(SESSION_ABSOLUTE_LIMIT.total_seconds()),
    )
    clear_cookie(response, settings, PRE_SESSION_COOKIE)
    return view_subject(subject)


@router.post("/auth/reset-password", status_code=204, tags=["auth"])
def reset_password_route(
    payload: ResetPasswordInput,
    request: Request,
    response: Response,
    db: Annotated[DatabaseSession, Depends(get_db)],
) -> Response:
    settings: Settings = request.app.state.settings
    try:
        token_hash = _digest(settings, "password-reset", payload.token)
        reset_subject_id = db.scalar(
            select(ResetToken.subject_id).where(ResetToken.token_hash == token_hash)
        )
    except IdentityConfigurationError as error:
        raise HTTPException(
            status_code=503, detail="Identity security configuration is unavailable."
        ) from error
    principal_id = str(reset_subject_id) if reset_subject_id else None
    remote_address = request.client.host if request.client else "unknown"
    try:
        reset_password(db, settings, payload.token, payload.new_password, commit=False)
    except IdentityTokenInvalid as error:
        record_sensitive_http_failure(request, db, settings, "password-reset", principal_id)
        raise HTTPException(
            status_code=400, detail="Токен восстановления недействителен или истёк."
        ) from error
    except IdentityConfigurationError as error:
        raise HTTPException(
            status_code=503, detail="Identity security configuration is unavailable."
        ) from error
    clear_sensitive_failures(db, settings, "password-reset", principal_id, remote_address)
    db.commit()
    clear_cookie(response, settings, SESSION_COOKIE)
    return Response(status_code=204, headers=dict(response.headers))


@router.post(
    "/admin/invitations", response_model=AdminTokenIssueView, status_code=201, tags=["admin"]
)
def invite(
    payload: InvitationInput,
    request: Request,
    subject: Annotated[Subject, Depends(get_admin)],
    db: Annotated[DatabaseSession, Depends(get_db)],
) -> AdminTokenIssueView:
    org_id = _invitation_org(db, subject)
    require_expiry(payload.expires_at, timedelta(days=7))
    settings: Settings = request.app.state.settings
    try:
        record, raw_token = create_invitation(
            db,
            settings,
            payload.subject_id,
            payload.role,
            payload.expires_at,
            subject.id,
            org_id,
        )
    except IdentityConflict as error:
        raise HTTPException(
            status_code=409, detail="Приглашение для этой учётной записи создать нельзя."
        ) from error
    except IdentityConfigurationError as error:
        raise HTTPException(
            status_code=503, detail="Identity security configuration is unavailable."
        ) from error
    return AdminTokenIssueView(id=record.id, token=raw_token, expires_at=record.expires_at)


@router.post(
    "/admin/reset-tokens", response_model=AdminTokenIssueView, status_code=201, tags=["admin"]
)
def issue_reset_token(
    payload: ResetTokenInput,
    request: Request,
    subject: Annotated[Subject, Depends(get_admin)],
    db: Annotated[DatabaseSession, Depends(get_db)],
) -> AdminTokenIssueView:
    require_expiry(payload.expires_at, timedelta(minutes=30))
    org_id = _invitation_org(db, subject)
    target_membership = db.scalar(
        select(Membership.subject_id).where(
            Membership.org_id == org_id,
            Membership.subject_id == payload.subject_id,
        )
    )
    if target_membership is None:
        raise HTTPException(status_code=404, detail="Учётная запись недоступна.")
    settings: Settings = request.app.state.settings
    try:
        record, raw_token = create_reset_token(
            db,
            settings,
            payload.subject_id,
            payload.expires_at,
            subject.id,
        )
    except IdentityTokenInvalid as error:
        raise HTTPException(status_code=404, detail="Учётная запись недоступна.") from error
    except IdentityConfigurationError as error:
        raise HTTPException(
            status_code=503, detail="Identity security configuration is unavailable."
        ) from error
    return AdminTokenIssueView(id=record.id, token=raw_token, expires_at=record.expires_at)
