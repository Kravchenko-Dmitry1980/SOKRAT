"""FastAPI application entry point."""

import json
from pathlib import Path
from typing import Literal
from uuid import uuid4

from fastapi import APIRouter, FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import BaseModel
from sqlalchemy import Engine
from starlette.exceptions import HTTPException as StarletteHTTPException

from .config import Settings
from .modules.access.admin import router as admin_router
from .modules.access.router import router as access_router
from .modules.content.publication import router as publication_router
from .modules.content.router import router as content_router
from .modules.content.upload_limits import UploadBodyLimitMiddleware
from .modules.dialogue.retrieval import router as dialogue_retrieval_router
from .modules.dialogue.router import router as dialogue_router
from .modules.identity.router import router as identity_router
from .modules.identity.service import IdentityConfigurationError, expected_csrf
from .modules.learning.attempts import router as attempts_router
from .modules.learning.dashboard import router as learning_dashboard_router
from .modules.learning.exercises import router as exercises_router
from .modules.learning.feedback import router as feedback_router
from .modules.learning.notes import router as learning_notes_router
from .modules.learning.progress import router as learning_progress_router
from .modules.learning.router import router as learning_router
from .modules.learning.teacher_questions import router as teacher_questions_router
from .modules.operations.router import router as operations_router

PROJECT_ROOT = Path(__file__).resolve().parents[3]
CONTRACT_PATH = PROJECT_ROOT / "contracts" / "openapi.yaml"
API_SECURITY_HEADERS = {
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "SAMEORIGIN",
    "Referrer-Policy": "strict-origin-when-cross-origin",
    "Permissions-Policy": "camera=(), microphone=(), geolocation=()",
    "Cross-Origin-Opener-Policy": "same-origin",
    "Cross-Origin-Resource-Policy": "same-origin",
}


class HealthView(BaseModel):
    status: Literal["ok"] = "ok"


def _error_response(
    request: Request,
    status_code: int,
    code: str,
    message: str,
    *,
    retryable: bool = False,
) -> JSONResponse:
    request_id = getattr(request.state, "request_id", uuid4())
    headers = {**API_SECURITY_HEADERS, "X-Request-ID": str(request_id)}
    headers["Cache-Control"] = "private, no-store"
    if status_code == 429:
        headers["Retry-After"] = "900"
    return JSONResponse(
        status_code=status_code,
        headers=headers,
        content={
            "error": {
                "code": code,
                "message": message,
                "request_id": str(request_id),
                "retryable": retryable,
            }
        },
    )


def create_app(
    *, settings: Settings | None = None, database_engine: Engine | None = None
) -> FastAPI:
    application_settings = settings or Settings()
    application = FastAPI(
        title="SOKRAT API",
        openapi_url="/api/v1/openapi.json",
        docs_url=None,
        redoc_url=None,
    )
    application.state.settings = application_settings
    application.state.database_engine = database_engine
    application.state.owns_database_engine = database_engine is None
    router = APIRouter(prefix="/api/v1")

    @router.get("/health", response_model=HealthView, tags=["health"])
    def health() -> HealthView:
        return HealthView()

    application.include_router(router)
    application.include_router(identity_router)
    application.include_router(access_router)
    application.include_router(admin_router)
    application.include_router(content_router)
    application.include_router(publication_router)
    application.include_router(dialogue_retrieval_router)
    application.include_router(dialogue_router)
    application.include_router(exercises_router)
    application.include_router(attempts_router)
    application.include_router(feedback_router)
    application.include_router(learning_dashboard_router)
    application.include_router(learning_progress_router)
    application.include_router(learning_notes_router)
    application.include_router(learning_router)
    application.include_router(teacher_questions_router)
    application.include_router(operations_router)

    @application.exception_handler(StarletteHTTPException)
    async def handle_http_error(request: Request, error: StarletteHTTPException) -> JSONResponse:
        codes = {
            400: "CODE_INVALID",
            413: "PAYLOAD_TOO_LARGE",
            401: "AUTH_REQUIRED",
            403: "ACCESS_DENIED",
            404: "NOT_FOUND",
            415: "UNSUPPORTED_MEDIA_TYPE",
            409: "VERSION_CONFLICT",
            422: "VALIDATION_ERROR",
            429: "RATE_LIMITED",
            503: "SERVICE_UNAVAILABLE",
        }
        message = (
            error.detail if isinstance(error.detail, str) else "Запрос не может быть выполнен."
        )
        if isinstance(error.detail, dict):
            candidate_code = error.detail.get("code")
            candidate_message = error.detail.get("message")
            if candidate_code in {
                "IDEMPOTENCY_CONFLICT",
                "VERSION_CONFLICT",
                "DISCUSSION_LIMIT_REACHED",
                "DIALOGUE_QUEUE_LIMIT",
                "PERSONAL_MEDICAL_ADVICE_BLOCKED",
            }:
                codes[error.status_code] = candidate_code
            if isinstance(candidate_message, str):
                message = candidate_message
        response = _error_response(
            request,
            error.status_code,
            codes.get(error.status_code, "REQUEST_FAILED"),
            message,
            retryable=error.status_code in {429, 503},
        )
        if error.headers:
            response.headers.update(error.headers)
        return response

    @application.exception_handler(RequestValidationError)
    async def handle_validation_error(
        request: Request, _error: RequestValidationError
    ) -> JSONResponse:
        return _error_response(
            request,
            422,
            "VALIDATION_ERROR",
            "Проверьте поля формы и повторите запрос.",
        )

    @application.exception_handler(Exception)
    async def handle_unexpected_error(request: Request, _error: Exception) -> JSONResponse:
        return _error_response(
            request,
            500,
            "INTERNAL_ERROR",
            "Внутренняя ошибка сервера.",
        )

    @application.middleware("http")
    async def enforce_origin_and_csrf(request: Request, call_next):
        request_id = uuid4()
        request.state.request_id = request_id
        if request.url.path.startswith("/api/v1/") and request.method in {
            "POST",
            "PUT",
            "PATCH",
            "DELETE",
        }:
            allowed_origins = {str(application_settings.local_origin).rstrip("/")}
            if application_settings.public_base_url:
                allowed_origins.add(str(application_settings.public_base_url).rstrip("/"))
            origin = request.headers.get("origin", "").rstrip("/")
            if not origin or origin not in allowed_origins:
                return _error_response(
                    request,
                    403,
                    "ACCESS_DENIED",
                    "Источник запроса не разрешён.",
                )
            try:
                expected = expected_csrf(
                    application_settings,
                    request.cookies.get("sokrat_pre_session"),
                    request.cookies.get("sokrat_session"),
                )
            except IdentityConfigurationError:
                return _error_response(
                    request,
                    503,
                    "SERVICE_UNAVAILABLE",
                    "Identity security configuration is unavailable.",
                    retryable=True,
                )
            supplied = request.headers.get("x-csrf-token", "")
            import hmac

            if not expected or not hmac.compare_digest(expected, supplied):
                return _error_response(
                    request,
                    403,
                    "ACCESS_DENIED",
                    "Проверка запроса не пройдена.",
                )

        response = await call_next(request)
        response.headers["X-Request-ID"] = str(request_id)
        return response

    application.add_middleware(UploadBodyLimitMiddleware)

    @application.middleware("http")
    async def apply_security_headers(request: Request, call_next):
        response = await call_next(request)
        for name, value in API_SECURITY_HEADERS.items():
            response.headers[name] = value
        path = request.url.path
        if (
            path.startswith("/api/v1/auth/")
            or path == "/api/v1/me"
            or path in {"/api/v1/admin/invitations", "/api/v1/admin/reset-tokens"}
        ):
            response.headers["Cache-Control"] = "private, no-store"
        return response

    def contract_openapi() -> dict:
        if application.openapi_schema is None:
            application.openapi_schema = json.loads(CONTRACT_PATH.read_text(encoding="utf-8"))
        return application.openapi_schema

    application.openapi = contract_openapi  # type: ignore[method-assign]
    return application


app = create_app()
