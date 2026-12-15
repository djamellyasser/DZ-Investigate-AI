from decimal import Decimal, ROUND_HALF_UP

from app.tools.base import Answer
from app.tools.exceptions import ToolError
from app.tools.helpers import scoped_accounts, source, window
from app.tools.schemas import ComparisonOut
from app.tools.statistics_tools import calculate


def compare_activity(repo, args, ctx, registry):
    recent = window(args.observation_start, args.observation_end, ctx)
    history = window(args.baseline_start, args.baseline_end, ctx)
    if history[1] > recent[0]:
        raise ToolError("invalid_input", "overlapping_baseline", "Baseline must end before or at the observation start.")
    scope = scoped_accounts(args, ctx)
    left, old_peers = calculate(repo, scope, history, "none", ctx)
    right, new_peers = calculate(repo, scope, recent, "none", ctx)
    old_seconds, new_seconds = (Decimal(str((b - a).total_seconds())) for a, b in (history, recent))
    changes = {}
    for metric in args.comparison_metrics:
        old, new = left.figures[metric], right.figures[metric]
        rate = Decimal(new) * old_seconds - Decimal(old) * new_seconds
        relative = (rate * 10000 / (old * new_seconds)).quantize(Decimal("1"), rounding=ROUND_HALF_UP) if old else None
        changes[metric] = {"absolute_difference": new - old,
                           "daily_rate_change_bps": int(relative) if relative is not None else None}
    enough = left.figures["attempts"] >= 3 and bool(right.figures["attempts"])
    channel_delta = {channel: right.figures["completed_channels"].get(channel, 0) - left.figures["completed_channels"].get(channel, 0)
                     for channel in sorted(left.figures["completed_channels"].keys() | right.figures["completed_channels"].keys())}
    refs = [source("transaction", i, ctx) for i in
            sorted(set(left.provenance.sample_transaction_ids + right.provenance.sample_transaction_ids))]
    return Answer(ComparisonOut(observation=right, baseline=left, differences=changes, sufficient=enough,
                                channel_changes=channel_delta, counterparty_changes={
                                    "new": sorted(new_peers-old_peers), "previous_only": sorted(old_peers-new_peers),
                                }), refs, ["Rate changes normalize interval duration. Zero denominators remain undefined."],
                  status="success" if enough else "insufficient_data",
                  count=left.figures["attempts"] + right.figures["attempts"])
