"""FastAPI application entry point."""

import json
from pathlib import Path
from typing import Literal

from fastapi import APIRouter, FastAPI
from pydantic import BaseModel

PROJECT_ROOT = Path(__file__).resolve().parents[3]
CONTRACT_PATH = PROJECT_ROOT / "contracts" / "openapi.yaml"


class HealthView(BaseModel):
    status: Literal["ok"] = "ok"


def create_app() -> FastAPI:
    application = FastAPI(
        title="SOKRAT API",
        openapi_url="/api/v1/openapi.json",
        docs_url=None,
        redoc_url=None,
    )
    router = APIRouter(prefix="/api/v1")

    @router.get("/health", response_model=HealthView, tags=["health"])
    def health() -> HealthView:
        return HealthView()

    application.include_router(router)

    def contract_openapi() -> dict:
        if application.openapi_schema is None:
            application.openapi_schema = json.loads(CONTRACT_PATH.read_text(encoding="utf-8"))
        return application.openapi_schema

    application.openapi = contract_openapi  # type: ignore[method-assign]
    return application


app = create_app()
