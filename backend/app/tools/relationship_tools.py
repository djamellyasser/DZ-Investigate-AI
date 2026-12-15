from collections import defaultdict, deque
from datetime import datetime

from app.financial_graph import cytoscape, flow_summary, transaction_graph
from app.tools.base import Answer
from app.tools.exceptions import ToolError
from app.tools.helpers import evidence_set, page_items, query_binding, source, window
from app.tools.schemas import GraphOut, RelatedOut
from app.tools.statistics_tools import all_rows


def walk(rows, root, permitted, max_hops, direction):
    by_node = defaultdict(list)
    for row in rows:
        for aid in (row["sender_account_id"], row["receiver_account_id"]):
            if aid in permitted:
                by_node[aid].append(row)
    queue = deque([(root, 0)])
    depth, edge_rows, added = {root: 0}, defaultdict(list), set()
    while queue:
        aid, current = queue.popleft()
        if current >= max_hops:
            continue
        for row in by_node[aid]:
            sender, receiver = row["sender_account_id"], row["receiver_account_id"]
            outgoing = sender == aid
            if direction != "both" and direction != ("outgoing" if outgoing else "incoming"):
                continue
            other = receiver if outgoing else sender
            if row["transaction_id"] not in added:
                edge_rows[sender, receiver].append(row)
                added.add(row["transaction_id"])
            if other not in depth:
                depth[other] = current + 1
                if other in permitted:
                    queue.append((other, current + 1))
    return depth, edge_rows


def relationship_data(repo, root, bounds, context, hops, direction, *, include_transactions=False):
    if hops > context.graph.max_hops:
        raise ToolError("invalid_input", "graph_depth", "Requested graph traversal exceeds the approved depth.")
    scope = context.account_ids if hops > 1 else (root,)
    rows = all_rows(repo, scope, bounds, context, {"transaction_status": "completed"})
    depth, edges = walk(rows, root, set(context.account_ids), hops, direction)
    output = []
    for (sender, receiver), items in edges.items():
        ordered = sorted(items, key=lambda row: (datetime.fromisoformat(row["timestamp"]), row["transaction_id"]))
        refs = evidence_set(items, scope, bounds, {"transaction_status": "completed", "sender": sender, "receiver": receiver},
                            context, "directed-completed-edge-v1")
        output.append(dict(sender_account_id=sender, receiver_account_id=receiver,
                           count=len(items), own_customer_transfer=items[0]["own_transfer"],
                           touches_untracked_endpoint=sender is None or receiver is None, amount_centimes=sum(t["amount_centimes"] for t in items),
                           first_seen=ordered[0]["timestamp"], last_seen=ordered[-1]["timestamp"],
                           depth=max(depth[sender], depth[receiver]), source_set=refs.model_dump(mode="json")))
    output.sort(key=lambda e: (e["depth"], -e["count"], e["sender_account_id"] or "", e["receiver_account_id"] or ""))
    if include_transactions:
        return output, edges
    return output


def references(edges, ctx):
    return [source("transaction", i, ctx) for i in sorted({i for edge in edges for i in edge["source_set"]["sample_transaction_ids"]})[:ctx.limits.max_references]]


LIMITS = ["Traversal continues only through authorized accounts. Other account IDs are boundary references. Null endpoints represent external movements.",
          "Edge reference samples are bounded. Replay their source-set descriptors for the complete evidence. A relationship is not a finding."]


def get_related_accounts(repo, args, ctx, registry):
    bounds = window(args.start_date, args.end_date, ctx)
    edges = relationship_data(repo, args.account_id, bounds, ctx, args.max_hops or ctx.graph.default_hops, args.direction)
    page, cursor = page_items(edges, args, ctx, registry, query_binding("get_related_accounts", args))
    for edge in page:
        sent, received = edge["sender_account_id"], edge["receiver_account_id"]
        edge["repeated_relationship"] = edge["count"] > 1 and not edge["touches_untracked_endpoint"]
        edge["direction"] = "outgoing" if sent == args.account_id else "incoming" if received == args.account_id else "indirect"
        edge["related_account_id"] = received if sent == args.account_id else sent if received == args.account_id else None
    return Answer(RelatedOut(relationships=page, truncated=bool(cursor), next_cursor=cursor), references(page, ctx), LIMITS,
                  status="partial" if cursor else "success" if page else "no_data", count=len(page), more=bool(cursor))


def build_transaction_graph(repo, args, ctx, registry):
    bounds = window(args.start_date, args.end_date, ctx)
    node_limit, edge_limit = args.max_nodes or ctx.graph.max_nodes, args.max_edges or ctx.graph.max_edges
    if node_limit > ctx.graph.max_nodes or edge_limit > ctx.graph.max_edges:
        raise ToolError("invalid_input", "graph_limit", "Requested graph size exceeds scope limits.")
    rows, movements = relationship_data(repo, args.root_account_id, bounds, ctx,
                                       args.max_hops or ctx.graph.default_hops, "both", include_transactions=True)
    nodes, edges = {(args.root_account_id, None)}, []
    for edge in rows:
        sender, receiver = edge["sender_account_id"], edge["receiver_account_id"]
        ends = {(sender, "sender" if sender is None else None), (receiver, "receiver" if receiver is None else None)}
        if nodes & ends and len(nodes | ends) <= node_limit and len(edges) < edge_limit:
            nodes.update(ends)
            edges.append(edge)
    truncated = len(edges) != len(rows)
    output = [dict(account_id=aid, external_side=side, authorized=aid in ctx.account_ids)
              for aid, side in sorted(nodes, key=lambda e: (e[0] or "", e[1] or ""))]
    selected = [row for edge in edges for row in movements[edge["sender_account_id"], edge["receiver_account_id"]]]
    transactions = [{key: row[key] for key in ("transaction_id", "timestamp", "amount_centimes",
                    "sender_account_id", "receiver_account_id")} for row in selected]
    graph = transaction_graph(output, transactions)
    sampled = graph.number_of_edges() > edge_limit
    return Answer(GraphOut(nodes=output, edges=edges, analytics=flow_summary(output, edges),
                          cytoscape=cytoscape(graph, edge_limit), metadata={"directed": True, "currency": "DZD", "truncated": truncated,
                                                                "transaction_edges_truncated": sampled, "start": bounds[0].isoformat(), "end_exclusive": bounds[1].isoformat()}),
                  references(edges, ctx), LIMITS, status="partial" if truncated or sampled else "success" if edges else "no_data",
                  count=len(edges), more=truncated or sampled)
