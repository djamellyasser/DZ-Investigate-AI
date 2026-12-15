import logging
import os
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from starlette.middleware.exceptions import ExceptionMiddleware

from app.api.routes.status import DESCRIPTION, router
from app.core.config import Settings, get_settings, validate_runtime_settings
from app.core.errors import (
    ServiceUnavailable,
    database_error_handler,
    llm_error_handler,
    unexpected_error_handler,
)
from app.core.logging import configure_logging
from app.db.session import build_engine
from app.services.llm.base import LLMError
from app.services.llm.groq import GroqService
from app.portal.api import router as portal_router
from app.repositories.toolkit import toolkit_engines
from app.tools import build_registry
from app.tools.context import load_policy

logger = logging.getLogger(__name__)


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or get_settings()
    if os.getenv("VERCEL") == "1":
        # The frontend is deployed as a separate Vercel project and proxies /api here.
        settings = settings.model_copy(update={
            "cors_origins": sorted(set(settings.cors_origins) | {"https://frontend-pied-three-95.vercel.app"})
        })

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        validate_runtime_settings(settings)
        configure_logging(settings.debug)
        engine = build_engine(settings)
        reader, writer = toolkit_engines(settings)
        try:
            regulatory_model = None
            dense_default = "0" if os.getenv("VERCEL") == "1" else "1"
            if os.getenv("DZ_REGULATORY_DENSE", dense_default) == "1":
                from app.rag.config import settings as rag_settings
                from app.rag.embeddings import encoder
                try:
                    regulatory_model = encoder(rag_settings(), local_only=False)
                except Exception as exc:
                    logger.exception("BGE-M3 initialization failed; refusing to report semantic retrieval as available.")
                    raise RuntimeError("BGE-M3 failed to initialize. Check model revision, HF cache, dependencies, and network access.") from exc
            app.state.registry = build_registry(reader, writer, load_policy(), regulatory_model=regulatory_model)
            with GroqService(settings) as llm:
                app.state.engine = engine
                app.state.llm = llm
                logger.info("Application started")
                yield
        finally:
            engine.dispose()
            reader.dispose()
            writer.dispose()
            logger.info("Application stopped")

    app = FastAPI(
        title=settings.app_name, version=settings.app_version,
        description=DESCRIPTION, lifespan=lifespan,
    )
    app.state.settings = settings
    app.add_middleware(ExceptionMiddleware, handlers={Exception: unexpected_error_handler})
    app.add_middleware(
        CORSMiddleware, allow_origins=settings.cors_origins,
        allow_methods=["GET", "POST", "PATCH", "PUT", "DELETE", "OPTIONS"],
        allow_headers=["Authorization", "Content-Type", "Last-Event-ID"], allow_credentials=True,
    )
    app.add_exception_handler(ServiceUnavailable, database_error_handler)
    app.add_exception_handler(LLMError, llm_error_handler)
    app.include_router(router)
    app.include_router(portal_router)
    @app.get("/health", include_in_schema=False)
    def legacy_health() -> dict[str, str]:
        return {"status": "ok"}

    @app.get("/ready", include_in_schema=False)
    def readiness():
        from fastapi.responses import JSONResponse
        from sqlalchemy import text
        from sqlalchemy.exc import SQLAlchemyError
        from app.storage.objects import ObjectStorageError, check_storage

        dependencies = {"database": "ok", "toolkit": "ok", "document_storage": "local"}
        failures = []
        try:
            with app.state.engine.connect() as connection:
                connection.execute(text("SELECT 1")).scalar_one()
        except SQLAlchemyError:
            dependencies["database"] = "unavailable"
            failures.append("database")
        try:
            with app.state.registry.reader.connect() as connection:
                connection.execute(text("SELECT 1")).scalar_one()
        except SQLAlchemyError:
            dependencies["toolkit"] = "unavailable"
            failures.append("toolkit")
        try:
            dependencies["document_storage"] = check_storage(required=os.getenv("VERCEL") == "1")
        except ObjectStorageError:
            dependencies["document_storage"] = "unavailable"
            failures.append("document_storage")
        body = {"status": "ready" if not failures else "not_ready", "dependencies": dependencies}
        return body if not failures else JSONResponse(body, status_code=503)

    return app


app = create_app()
