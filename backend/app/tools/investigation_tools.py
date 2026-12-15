import json

from sqlalchemy import text
from sqlalchemy.exc import DBAPIError

from app.repositories.toolkit import connect
from app.tools.base import Answer
from app.tools.context import fingerprint
from app.tools.evidence_tools import resolve
from app.tools.exceptions import ToolError
from app.tools.helpers import source
from app.tools.schemas import DraftOut


def save_investigation(repo, args, ctx, registry):
    target = args.investigation_id or ctx.investigation_id
    if not ctx.draft_writer or (args.investigation_id and args.investigation_id != ctx.investigation_id):
        raise ToolError("permission_denied", "draft_scope", "The investigation draft is not authorized.")
    checked = resolve(repo, args.verified_source_references, ctx)
    if any(row["state"] != "available" or ref.field and ref.field not in row["record"]
           for ref, row in zip(args.verified_source_references, checked, strict=True)):
        raise ToolError("invalid_input", "draft_reference", "Every draft reference must resolve in scope at the authorized cutoff.")
    refs = [source(ref.source_type, ref.record_id, ctx, ref.field) for ref in args.verified_source_references]
    draft_id = "DZ-DRAFT-" + fingerprint([ctx.alert_id, target, ctx.identity])[:24]
    payload = {"observations": args.draft_observations, "limitations": args.limitations,
               "missing_information": args.missing_information, "as_of": ctx.as_of.isoformat(),
               "source_references": [ref.model_dump(mode="json") for ref in refs]}
    try:
        with connect(registry.writer, writer=True, timeout=ctx.limits.timeout_seconds) as connection:
            result = connection.execute(text("""
                SELECT toolkit_draft.save(:id,:alert,:investigation,:identity,:revision,:status,CAST(:payload AS jsonb))
            """), {"id": draft_id, "alert": ctx.alert_id, "investigation": target, "identity": ctx.identity,
                   "revision": args.expected_revision, "status": args.draft_status, "payload": json.dumps(payload)}).scalar_one()
    except DBAPIError as exc:
        if getattr(exc.orig, "sqlstate", None) in ("22023", "40001"):
            raise ToolError("invalid_input", "draft_conflict", "Draft revision, transition, or investigation state conflicts.") from None
        raise
    return Answer(DraftOut.model_validate(result), refs,
                  ["The draft stores unverified narrative and independently resolved source references."])
