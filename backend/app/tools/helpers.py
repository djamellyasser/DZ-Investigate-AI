from datetime import date, datetime
import re

from app.tools.context import ZONE, fingerprint
from app.tools.exceptions import ToolError
from app.tools.schemas import Source, SourceSet


def instant(value):
    if isinstance(value, datetime):
        if value.tzinfo is None or value.utcoffset() is None:
            raise ToolError("invalid_input", "aware_window", "Time windows require a timezone or local calendar date.")
        return value.astimezone(ZONE)
    return datetime.combine(value, datetime.min.time(), ZONE)


def window(start, end, ctx):
    start, end = instant(start), instant(end)
    if start >= end or end > ctx.as_of or (end - start).total_seconds() > ctx.limits.max_window_days * 86400:
        raise ToolError("invalid_input", "window_bounds", "Use a bounded half-open interval ending by the authorized cutoff.")
    return start, end


def source(kind, identifier, ctx, field=None):
    return Source(source_type=kind, record_id=identifier, field=field, availability_cutoff=ctx.as_of)


def scoped_accounts(args, ctx):
    return (args.account_id,) if args.account_id else ctx.account_ids


def require_all_accounts(repo, ctx):
    related = {a["account_id"] for a in repo.history.accounts(ctx.customer_id, as_of=ctx.date_cutoff)}
    if not related <= set(ctx.account_ids):
        raise ToolError("permission_denied", "customer_aggregate_scope", "The customer-wide evidence requires all customer accounts in scope.")


def page_size(args, ctx):
    return args.limit or ctx.limits.default_page_size


def page_items(values, args, ctx, registry, binding):
    offset = registry.authority.unpack(ctx, binding, args.cursor) if args.cursor else 0
    if not isinstance(offset, int) or offset < 0:
        raise ToolError("invalid_input", "invalid_cursor", "Invalid page position.")
    limit = page_size(args, ctx)
    rows = values[offset:offset + limit]
    more = len(values) > offset + limit
    return rows, registry.authority.cursor(ctx, binding, offset + limit) if more else None


def query_binding(tool, args):
    return fingerprint([tool, args.model_dump(mode="json", exclude={"cursor", "limit"})])


def evidence_set(rows, scope, bounds, filters, ctx, formula):
    ids = sorted(r["transaction_id"] for r in rows)
    definition = {"scope": list(scope), "start": bounds[0].isoformat(), "end": bounds[1].isoformat(),
                  "filters": filters, "formula": formula}
    return SourceSet(formula=formula, scope=list(scope), start=bounds[0], end_exclusive=bounds[1], filters=filters,
                     record_count=len(ids), sha256=fingerprint([definition, ids]),
                     sample_transaction_ids=ids[:min(10, ctx.limits.max_references)],
                     resolution="Replay get_transactions with the same scope, half-open window and filters. "
                                "For an edge, retain the listed directed endpoints before hashing.")


def portable_document(row):
    record = dict(row)
    path = record.pop("file_path", None)
    if path and re.fullmatch(r"documents/DZ-DOC-[0-9]+\.pdf", path) and path == f"documents/{record['document_id']}.pdf":
        record["document_reference"] = path
    else:
        record["document_reference"] = None
    record["content_trust"] = "untrusted_document_data"
    return record
