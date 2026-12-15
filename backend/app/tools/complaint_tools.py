from datetime import datetime

from app.tools.base import Answer
from app.tools.context import ZONE
from app.tools.helpers import page_items, query_binding, source, window
from app.tools.schemas import ComplaintsOut


def get_customer_complaints(repo, args, ctx, registry):
    start, end = window(args.start_date, args.end_date, ctx)
    rows = [item for item in repo.history.complaints(ctx.customer_id, as_of=ctx.date_cutoff)
            if item["account_id"] in ctx.account_ids
            and (not args.account_id or args.account_id == item["account_id"])
            and (not args.transaction_id or args.transaction_id == item["transaction_id"])
            and start <= datetime.fromisoformat(item["submission_date"]).replace(tzinfo=ZONE) < end]
    page, cursor = page_items(rows, args, ctx, registry, query_binding("get_customer_complaints", args))
    return Answer(ComplaintsOut(complaints=page, next_cursor=cursor),
                  [source("complaint", item["complaint_id"], ctx) for item in page],
                  ["Submission and resolution use source calendar days. A dispute is a reported claim."],
                  status="partial" if cursor else "success" if page else "no_data", count=len(page), more=bool(cursor))
