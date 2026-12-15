from datetime import time, datetime, timedelta
import logging
from time import perf_counter
from uuid import uuid4

from pydantic import ValidationError
from sqlalchemy.exc import DBAPIError

from app.repositories.toolkit import ToolkitRepository, connect
from app.tools.context import Authority, ZONE
from app.tools.exceptions import ToolError
from app.tools.permissions import authorize
from app.tools.schemas import Failure, Metadata, ToolResult

logger = logging.getLogger(__name__)


class Registry:
    def __init__(self, reader, writer, policy):
        self.reader, self.writer, self.policy = reader, writer, policy
        self.authority = Authority()
        self._tools = {}

    def register(self, tool):
        if tool.name in self._tools:
            raise ValueError("Duplicate tool name")
        self._tools[tool.name] = tool

    def get(self, name):
        return self._tools.get(name)

    def catalog(self):
        return [{"name": t.name, "description": t.description, "permission": t.permission,
                 "available": t.available, "input_schema": t.input_model.model_json_schema(),
                 "output_schema": t.output_model.model_json_schema()}
                for t in self._tools.values()]

    def establish(self, alert_id, *, identity, as_of=None, include_owned=False, permitted_tools=None,
                  draft_writer=False, investigation_id=None):
        """Trusted application entry point. Never register this method as a tool."""
        from app.tools.context import InvestigationContext

        with connect(self.reader, timeout=self.policy.tools.timeout_seconds) as connection:
            repository = ToolkitRepository(connection)
            alert = repository.alert(alert_id)
            if not alert:
                raise ToolError("not_found", "alert_missing", "The authorized alert does not exist.")
            stamp = datetime.fromisoformat(alert["monitoring_timestamp"])
            cut = stamp if as_of is None else as_of
            if cut.tzinfo is None or cut.utcoffset() is None:
                raise ToolError("invalid_input", "cutoff_timezone", "The historical cutoff must include a timezone.")
            accounts = (repository.history.accounts(alert["customer_id"], as_of=datetime.combine(
                cut.astimezone(ZONE).date(), time.min, ZONE) - timedelta(microseconds=1)) if include_owned else [])
            ids = {alert["account_id"], *(row["account_id"] for row in accounts)}
        if len(ids) > self.policy.tools.max_accounts:
            raise ToolError("permission_denied", "account_limit", "The trusted scope exceeds its account cap.")
        requested = set(self._tools if permitted_tools is None else permitted_tools)
        names = tuple(sorted(name for name in requested & self._tools.keys()
                             if self._tools[name].permission != "draft" or draft_writer))
        return self.authority.seal(InvestigationContext(
            alert_id=alert_id, customer_id=alert["customer_id"], account_ids=tuple(sorted(ids)),
            investigation_id=investigation_id, investigation_timestamp=stamp, as_of=cut,
            permitted_tools=names, identity=identity, draft_writer=draft_writer, limits=self.policy.tools,
            graph=self.policy.graph,
        ))

    def execute(self, name, arguments, context):
        started, invocation = perf_counter(), uuid4().hex
        answer = failure = data = None
        cutoff = trusted = None
        queries = 0
        repository = None
        try:
            self.authority.verify(context)
            trusted = context
            cutoff = context.as_of
            tool = self.get(name)
            if tool is None:
                raise ToolError("not_found", "unknown_tool", "Tool is not registered.")
            try:
                params = tool.input_model.model_validate(arguments)
            except ValidationError as exc:
                raise ToolError("invalid_input", "argument_schema", "Arguments do not match the tool schema.") from exc
            authorize(tool, params, context)
            if not tool.available:
                raise ToolError("unavailable", "tool_disabled", "The requested tool is disabled.")
            with connect(self.reader, timeout=context.limits.timeout_seconds) as connection:
                repository = ToolkitRepository(connection)
                answer = tool.execute(repository, params, context, self)
                data = tool.output_model.model_validate(answer.data).model_dump(mode="json") if answer.data is not None else None
                # A draft commit is already governed by its independent SQL timeout and transaction.
                if tool.permission != "draft" and perf_counter() - started > context.limits.timeout_seconds:
                    raise ToolError("unavailable", "execution_deadline", "The approved execution deadline was exceeded.")
            status = answer.status
        except ToolError as exc:
            status, failure = exc.status, Failure(code=exc.code, message=str(exc))
        except DBAPIError as exc:
            sqlstate = getattr(exc.orig, "sqlstate", None)
            status = "permission_denied" if sqlstate == "42501" else "unavailable" if sqlstate in (None, "57014") else "error"
            failure = Failure(code="database_operation", message="The restricted database operation could not complete.")
        except Exception:
            status = "error"
            failure = Failure(code="tool_execution", message="The tool could not complete its required operation.")
        if repository is not None:
            queries = repository.query_count
        if failure:
            answer = data = None
        elif answer and len(answer.references) > context.limits.max_references:
            answer.references = answer.references[:context.limits.max_references]
            answer.limitations.append("The reference envelope reached its cap. Use the returned evidence or source-set descriptors to resolve the remainder.")
            answer.more = True
            if status == "success":
                status = "partial"
        elapsed = (perf_counter() - started) * 1000
        result = ToolResult(
            tool_name=name, status=status, data=data, source_references=answer.references if answer else [],
            limitations=answer.limitations if answer else [], error=failure,
            metadata=Metadata(as_of=cutoff, execution_time_ms=round(elapsed, 3), record_count=answer.count if answer else 0,
                              has_more=answer.more if answer else False, query_count=queries),
        )
        logger.info("tool_invocation", extra={"tool_invocation": {
            "name": name if self.get(name) else "unknown", "invocation_id": invocation, "alert_id": trusted.alert_id if trusted else None,
            "investigation_id": trusted.investigation_id if trusted else None,
            "argument_names": sorted(self.get(name).input_model.model_fields.keys() & arguments.keys())
            if trusted and self.get(name) and isinstance(arguments, dict) else [],
            "status": status, "duration_ms": result.metadata.execution_time_ms, "records": result.metadata.record_count,
            "error_code": failure.code if failure else None, "references": len(result.source_references),
        }})
        return result
