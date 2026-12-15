from base64 import urlsafe_b64decode, urlsafe_b64encode
from datetime import datetime, time, timedelta
from hashlib import sha256
from hmac import compare_digest, digest
import json
from pathlib import Path
import re
from secrets import token_bytes
from typing import Literal
from zoneinfo import ZoneInfo

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, model_validator
import yaml

from app.core.config import ROOT
from app.tools.exceptions import ToolError

ZONE = ZoneInfo("Africa/Algiers")
DEFAULT_CONFIG = ROOT / "configs/investigation_tools.yaml"


class Frozen(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


class Limits(Frozen):
    default_page_size: int = Field(default=50, ge=1, le=200)
    max_page_size: int = Field(default=200, ge=1, le=200)
    timeout_seconds: int = Field(default=10, ge=1, le=30)
    max_aggregate_rows: int = Field(default=120000, ge=1, le=120000)
    max_window_days: int = Field(default=366, ge=1, le=366)
    max_references: int = Field(default=200, ge=1, le=200)
    max_accounts: int = Field(default=20, ge=1, le=50)

    @model_validator(mode="after")
    def bounds(self):
        if self.default_page_size > self.max_page_size:
            raise ValueError("Default page size exceeds limit")
        return self


class GraphLimits(Frozen):
    default_hops: int = Field(default=1, ge=1, le=2)
    max_hops: int = Field(default=2, ge=1, le=2)
    max_nodes: int = Field(default=100, ge=1, le=100)
    max_edges: int = Field(default=300, ge=1, le=300)

    @model_validator(mode="after")
    def bounds(self):
        if self.default_hops > self.max_hops:
            raise ValueError("Default hops exceed limit")
        return self


class Security(Frozen):
    enforce_investigation_scope: Literal[True] = True
    require_historical_cutoff: Literal[True] = True
    allow_arbitrary_sql: Literal[False] = False
    allow_ledger_mutations: Literal[False] = False
    allow_evaluation_access: Literal[False] = False


class Persistence(Frozen):
    investigation_drafts_only: Literal[True] = True
    require_authorized_writer: Literal[True] = True


class Policy(Frozen):
    tools: Limits = Field(default_factory=Limits)
    graph: GraphLimits = Field(default_factory=GraphLimits)
    security: Security = Field(default_factory=Security)
    persistence: Persistence = Field(default_factory=Persistence)


def load_policy(path=DEFAULT_CONFIG):
    return Policy.model_validate(yaml.safe_load(Path(path).read_text(encoding="utf-8")))


class InvestigationContext(Frozen):
    alert_id: str
    investigation_id: str | None = None
    customer_id: str
    account_ids: tuple[str, ...]
    investigation_timestamp: AwareDatetime
    as_of: AwareDatetime
    permitted_tools: tuple[str, ...]
    identity: str = Field(min_length=1, max_length=80)
    draft_writer: bool = False
    limits: Limits
    graph: GraphLimits
    seal: str = ""

    @property
    def safe_day(self):
        return self.as_of.astimezone(ZONE).date() - timedelta(days=1)

    @property
    def date_cutoff(self):
        return datetime.combine(self.safe_day, time.max, ZONE)

    @property
    def instant_cutoff(self):
        return self.as_of - timedelta(microseconds=1)


class Authority:
    def __init__(self):
        self._secret = token_bytes(32)

    def _mac(self, value):
        return digest(self._secret, value, "sha256")

    def seal(self, context):
        return context.model_copy(update={"seal": self._mac(context.model_dump_json(exclude={"seal"}).encode()).hex()})

    def verify(self, context):
        if (not isinstance(context, InvestigationContext) or not isinstance(context.seal, str)
                or not re.fullmatch(r"[0-9a-f]{64}", context.seal)
                or not compare_digest(self.seal(context).seal, context.seal)):
            raise ToolError("permission_denied", "invalid_context", "A trusted investigation context is required.")

    def cursor(self, context, binding, value):
        raw = json.dumps([context.seal, binding, value], ensure_ascii=False, separators=(",", ":")).encode()
        return urlsafe_b64encode(raw + self._mac(raw)).decode()

    def unpack(self, context, binding, cursor):
        try:
            value = urlsafe_b64decode(cursor.encode())
            raw, signature = value[:-32], value[-32:]
            if not compare_digest(self._mac(raw), signature):
                raise ValueError
            seal, query, position = json.loads(raw)
            if seal != context.seal or query != binding:
                raise ValueError
            return position
        except (ValueError, TypeError, UnicodeError) as exc:
            raise ToolError("invalid_input", "invalid_cursor", "Cursor does not match this investigation and query.") from exc


def fingerprint(value):
    return sha256(json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode()).hexdigest()
