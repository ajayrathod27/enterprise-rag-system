from __future__ import annotations

import uuid
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.config import Settings, get_settings
from app.dependencies import build_container
from app.routes import documents, health, questions
from app.utils.logging_utils import configure_logging, get_logger, request_id_var

logger = get_logger(__name__)


def create_app(settings: Settings | None = None) -> FastAPI:
    active_settings = settings or get_settings()
    configure_logging(active_settings.log_level)

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        app.state.container = build_container(active_settings)
        logger.info(
            "Started %s | embedding=%s | llm=%s",
            active_settings.app_name,
            active_settings.resolved_embedding_provider,
            active_settings.resolved_llm_provider,
        )
        yield
        logger.info("Shutting down %s", active_settings.app_name)

    app = FastAPI(
        title=active_settings.app_name,
        version="1.0.0",
        description=(
            "AI-Powered Enterprise Document Question Answering System (RAG). "
            "Upload PDF, DOCX, or TXT documents and ask grounded natural-language questions."
        ),
        lifespan=lifespan,
    )

    # Pre-initialize container for test clients or environments that access app directly.
    app.state.container = build_container(active_settings)

    app.add_middleware(
        CORSMiddleware,
        allow_origins=active_settings.cors_origin_list or ["*"],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @app.middleware("http")
    async def request_id_middleware(request: Request, call_next):
        req_id = request.headers.get("X-Request-ID") or uuid.uuid4().hex[:12]
        token = request_id_var.set(req_id)
        try:
            response = await call_next(request)
            response.headers["X-Request-ID"] = req_id
            return response
        finally:
            request_id_var.reset(token)

    @app.exception_handler(HTTPException)
    async def http_exception_handler(request: Request, exc: HTTPException):
        return JSONResponse(
            status_code=exc.status_code,
            content={
                "error": f"http_{exc.status_code}",
                "detail": str(exc.detail),
                "request_id": request_id_var.get(),
            },
        )

    @app.exception_handler(RequestValidationError)
    async def validation_exception_handler(request: Request, exc: RequestValidationError):
        first_err = exc.errors()[0] if exc.errors() else {}
        msg = first_err.get("msg", "Invalid request payload.")
        return JSONResponse(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            content={
                "error": "validation_error",
                "detail": msg,
                "request_id": request_id_var.get(),
            },
        )

    @app.exception_handler(Exception)
    async def unhandled_exception_handler(request: Request, exc: Exception):
        logger.exception("Unhandled error: %s", type(exc).__name__)
        return JSONResponse(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            content={
                "error": "internal_error",
                "detail": "An internal server error occurred. Please try again later.",
                "request_id": request_id_var.get(),
            },
        )

    app.include_router(health.router)
    app.include_router(documents.router)
    app.include_router(questions.router)

    return app


app = create_app()
