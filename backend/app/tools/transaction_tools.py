from app.tools.base import Answer
from app.tools.helpers import page_size, query_binding, scoped_accounts, source, window
from app.tools.schemas import TransactionsOut

FILTERS = ("direction", "transaction_status", "payment_channel", "transaction_type", "counterparty_account_id",
           "minimum_amount_centimes", "maximum_amount_centimes")


def get_transactions(repo, args, ctx, registry):
    bounds = window(args.start_date, args.end_date, ctx)
    binding = query_binding("get_transactions", args)
    before = registry.authority.unpack(ctx, binding, args.cursor) if args.cursor else None
    filters = {key: getattr(args, key) for key in FILTERS if getattr(args, key) is not None}
    limit = page_size(args, ctx)
    rows = repo.activity(scoped_accounts(args, ctx), *bounds, filters, limit + 1, before)
    more = len(rows) > limit
    rows = rows[:limit]
    cursor = registry.authority.cursor(ctx, binding, [rows[-1]["timestamp"], rows[-1]["transaction_id"]]) if more else None
    return Answer(TransactionsOut(transactions=rows, next_cursor=cursor),
                  [source("transaction", r["transaction_id"], ctx) for r in rows],
                  ["Complete history requires following each cursor." ] if more else [],
                  status="partial" if more else "success" if rows else "no_data", count=len(rows), more=more)
