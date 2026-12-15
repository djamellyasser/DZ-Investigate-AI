import logging

from typing import Literal

from fastapi import Request
from fastapi.responses import JSONResponse

from app.schemas.status import ErrorResponse
from app.services.llm.base import LLMError

logger = logging.getLogger(__name__)


class ServiceUnavailable(Exception):
    pass


def error_response(
    status: int, code: str, message: str,
    state: Literal["unavailable", "not_configured", "error"] = "error",
) -> JSONResponse:
    return JSONResponse(
        status_code=status, content=ErrorResponse(status=state, code=code, message=message).model_dump()
    )


async def database_error_handler(request: Request, exc: ServiceUnavailable) -> JSONResponse:
    logger.warning("Database health check failed")
    return error_response(503, "database_unavailable", str(exc), "unavailable")


async def llm_error_handler(request: Request, exc: LLMError) -> JSONResponse:
    logger.warning("LLM health check failed (%s)", exc.code)
    state = "not_configured" if exc.code == "not_configured" else "error"
    if exc.code in {"provider_unavailable", "model_unavailable", "network_error", "network_timeout"}:
        state = "unavailable"
    return error_response(exc.status_code, exc.code, str(exc), state)


async def unexpected_error_handler(request: Request, exc: Exception) -> JSONResponse:
    logger.error("Unhandled application error (%s)", type(exc).__name__)
    return error_response(500, "internal_error", "An unexpected error occurred.")
