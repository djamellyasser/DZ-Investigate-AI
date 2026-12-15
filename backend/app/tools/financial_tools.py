from app.tools.base import Answer
from app.tools.helpers import page_items, page_size, query_binding, require_all_accounts, source
from app.tools.schemas import FinancialOut


def get_financial_profile(repo, args, ctx, registry):
    require_all_accounts(repo, ctx)
    rows = repo.financial(ctx)
    binding = query_binding("get_financial_profile", args)
    refs, more = [], False
    if args.financial_profile_id:
        profiles = [row for row in rows if row["financial_profile_id"] == args.financial_profile_id]
        offset = registry.authority.unpack(ctx, binding, args.cursor) if args.cursor else 0
        limit = page_size(args, ctx)
        if profiles:
            refs = repo.profile_refs(args.financial_profile_id, ctx, offset, limit + 1)
        more = len(refs) > limit
        refs = refs[:limit]
        cursor = registry.authority.cursor(ctx, binding, offset + limit) if more else None
    else:
        profiles, cursor = page_items(rows, args, ctx, registry, binding)
        more = bool(cursor)
    return Answer(FinancialOut(profiles=profiles, source_transactions=refs, next_cursor=cursor),
                  [source("financial_profile", row["financial_profile_id"], ctx) for row in profiles] +
                  [source("transaction", row["transaction_id"], ctx) for row in refs],
                  ["Pass a financial profile ID to page through its ordered transaction references."],
                  status="partial" if more else "success" if profiles else "no_data",
                  count=len(refs) if args.financial_profile_id and profiles else len(profiles), more=more)
