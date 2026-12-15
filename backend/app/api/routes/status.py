import os

from fastapi import APIRouter, HTTPException, Request
from sqlalchemy.exc import SQLAlchemyError

from app.core.errors import ServiceUnavailable
from app.db.session import check_database
from app.schemas.status import ErrorResponse, Health, LLMConfiguration, LLMHealth, ProjectInfo
from app.services.llm.base import LLMService

router = APIRouter(prefix="/api", tags=["System"])
DESCRIPTION = "An investigation copilot for banking analysts reviewing fraud and AML/CFT alerts."


@router.get("/health")
def health() -> Health:
    return Health()


@router.get("/health/database", responses={503: {"model": ErrorResponse}})
def database_health(request: Request) -> Health:
    try:
        check_database(request.app.state.engine)
    except SQLAlchemyError as exc:
        sqlstate = getattr(getattr(exc, "orig", None), "sqlstate", None)
        if sqlstate in {"28P01", "28000"}:
            message = "PostgreSQL rejected the configured credentials. Check the existing database role."
        elif sqlstate == "3D000":
            message = "The configured PostgreSQL database does not exist."
        else:
            message = "PostgreSQL could not be reached or did not answer the health query. Check its host, port, and service status."
        raise ServiceUnavailable(message) from None
    return Health()


@router.post("/health/llm", responses={
    status: {"model": ErrorResponse} for status in (429, 502, 503, 504)
})
def llm_health(request: Request) -> LLMHealth:
    if os.getenv("DZ_DEMO_ADMIN_PASSWORD") or os.getenv("DZ_DEMO_ANALYST_PASSWORD"):
        from app.portal.auth import COOKIE, current_user, origin
        origin(request)
        if current_user(request, request.cookies.get(COOKIE)).role != "admin":
            raise HTTPException(403, "Connectivity test requires an administrator.")
    llm: LLMService = request.app.state.llm
    llm.test_connectivity()
    settings = request.app.state.settings
    return LLMHealth(provider=settings.llm_provider, model=settings.llm_model)


@router.get("/info")
def info(request: Request) -> ProjectInfo:
    settings = request.app.state.settings
    configured = request.app.state.llm.configured
    return ProjectInfo(
        name=settings.app_name, version=settings.app_version, description=DESCRIPTION,
        llm=LLMConfiguration(provider=settings.llm_provider, model=settings.llm_model,
                             configured=configured,
                             status="configured" if configured else "not_configured"),
    )
