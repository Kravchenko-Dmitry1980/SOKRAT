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
from .modules.access.router import router as access_router
from .modules.content.router import router as content_router
from .modules.content.upload_limits import UploadBodyLimitMiddleware
from .modules.dialogue.retrieval import router as dialogue_router
from .modules.identity.router import router as identity_router
from .modules.identity.service import IdentityConfigurationError, expected_csrf
from .modules.operations.router import router as operations_router

PROJECT_ROOT = Path(__file__).resolve().parents[3]
CONTRACT_PATH = PROJECT_ROOT / "contracts" / "openapi.yaml"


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
    headers = {"X-Request-ID": str(request_id)}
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
    application.include_router(content_router)
    application.include_router(dialogue_router)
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
        return _error_response(
            request,
            error.status_code,
            codes.get(error.status_code, "REQUEST_FAILED"),
            message,
            retryable=error.status_code in {429, 503},
        )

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

    def contract_openapi() -> dict:
        if application.openapi_schema is None:
            application.openapi_schema = json.loads(CONTRACT_PATH.read_text(encoding="utf-8"))
        return application.openapi_schema

    application.openapi = contract_openapi  # type: ignore[method-assign]
    return application


app = create_app()
