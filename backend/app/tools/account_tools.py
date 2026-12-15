from app.tools.base import Answer
from app.tools.exceptions import ToolError
from app.tools.helpers import source
from app.tools.schemas import AccountOut


def get_account_details(repo, args, ctx, registry):
    context = repo.account_context(args.account_id, ctx)
    row = repo.history.account(args.account_id, as_of=ctx.instant_cutoff) if context else None
    if not row:
        raise ToolError("not_found", "account_cutoff", "Account is unavailable at the cutoff.")
    row["account_status"] = None
    i = context["institution"]
    refs = [source("account", args.account_id, ctx), source("institution", i["institution_id"], ctx),
            *(source("merchant", m["merchant_id"], ctx) for m in context["merchants"])]
    if row["balance_at_centimes"] is not None:
        row["balance_at_centimes"] = int(row["balance_at_centimes"])
    return Answer(AccountOut(account=row, **context), refs,
                  ["The balance uses completed movements before the cutoff. The release has no historical account-status event log."])
