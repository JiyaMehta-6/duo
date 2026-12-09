"""FastAPI application factory for DUO."""

from __future__ import annotations

import logging

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app import __version__
from app.api.v1 import api_router
from app.core.config import settings

logging.basicConfig(
    level=logging.DEBUG if settings.debug else logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s: %(message)s",
)
logger = logging.getLogger("duo")


def create_app() -> FastAPI:
    """Build the FastAPI application."""
    app = FastAPI(
        title=settings.app_name,
        version=__version__,
        description="DUO - Unified Business, Product & Decision Intelligence Platform API.",
        docs_url="/api/docs" if not settings.is_production else None,
        redoc_url="/api/redoc" if not settings.is_production else None,
        openapi_url="/api/openapi.json" if not settings.is_production else None,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    app.include_router(api_router, prefix="/api/v1")

    @app.get("/", tags=["meta"])
    def root() -> dict[str, str]:
        """Service root: confirms the API is reachable."""
        return {
            "service": settings.app_name,
            "version": __version__,
            "docs": "/api/docs" if not settings.is_production else "disabled",
        }

    register_error_handlers(app)
    return app


def register_error_handlers(app: FastAPI) -> None:
    """Attach safe, non-leaky error responses.

    Production responses never expose stack traces or internal details.
    """

    @app.exception_handler(Exception)
    def unhandled_exception(request: Request, exc: Exception) -> JSONResponse:
        logger.exception("Unhandled error on %s %s", request.method, request.url.path)
        detail = "Internal server error" if settings.is_production else str(exc)
        return JSONResponse(status_code=500, content={"detail": detail})


app: FastAPI = create_app()
