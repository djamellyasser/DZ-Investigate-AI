from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Type

from pydantic import BaseModel

from app.tools.schemas import Source


@dataclass(frozen=True)
class Tool:
    name: str
    description: str
    input_model: Type[BaseModel]
    output_model: Type[BaseModel]
    execute: Callable
    permission: str = "read"
    available: bool = True


@dataclass
class Answer:
    data: BaseModel | None
    references: list[Source] = field(default_factory=list)
    limitations: list[str] = field(default_factory=list)
    status: str = "success"
    count: int = 1
    more: bool = False
