from typing import Literal

from pydantic import BaseModel


class Health(BaseModel):
    status: Literal["operational"] = "operational"


class LLMHealth(Health):
    provider: str
    model: str


class LLMConfiguration(BaseModel):
    provider: str
    model: str
    configured: bool
    status: Literal["configured", "not_configured"]


class ProjectInfo(BaseModel):
    name: str
    version: str
    description: str
    phase: Literal[0] = 0
    llm: LLMConfiguration


class ErrorResponse(BaseModel):
    status: Literal["unavailable", "not_configured", "error"]
    code: str
    message: str
