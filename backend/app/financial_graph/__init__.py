"""Bounded directed flow analysis for the investigation toolkit."""
from collections import defaultdict
from datetime import datetime

import networkx as nx


def node_id(account, side=None):
    return f"account:{account}" if account is not None else f"external:{side}"


def flow_summary(nodes, edges):
    graph = nx.DiGraph()
    for node in nodes:
        graph.add_node(node_id(node["account_id"], node["external_side"]), **node)
    for edge in edges:
        sender, receiver = edge["sender_account_id"], edge["receiver_account_id"]
        graph.add_edge(node_id(sender, "sender"), node_id(receiver, "receiver"),
                       amount=edge["amount_centimes"], count=edge["count"])
    # Untracked endpoints do not establish relationships between accounts.
    accounts = graph.subgraph(n for n, data in graph.nodes(data=True) if data["account_id"] is not None)
    components = sorted((sorted(group) for group in nx.weakly_connected_components(accounts)),
                        key=lambda group: (-len(group), group))
    metrics = {
        node: {"in_degree": graph.in_degree(node), "out_degree": graph.out_degree(node),
               "incoming_centimes": graph.in_degree(node, weight="amount"),
               "outgoing_centimes": graph.out_degree(node, weight="amount"),
               "weighted_degree_centimes": graph.degree(node, weight="amount"),
               "incoming_transactions": graph.in_degree(node, weight="count"),
               "outgoing_transactions": graph.out_degree(node, weight="count"),
               "net_centimes": graph.in_degree(node, weight="amount") - graph.out_degree(node, weight="amount")}
        for node in graph
    }
    totals = defaultdict(int)
    for edge in edges:
        kind = ("untracked" if edge["touches_untracked_endpoint"] else
                "own_customer" if edge["own_customer_transfer"] else "between_customers")
        totals[kind] += edge["amount_centimes"]
    return {"node_metrics": metrics, "weak_account_components": components,
            "repeated_directed_relationships": sum(e["count"] > 1 and not e["touches_untracked_endpoint"] for e in edges),
            "completed_transactions": sum(e["count"] for e in edges),
            "flow_centimes_by_kind": dict(totals)}


def transaction_graph(nodes, transactions):
    graph = nx.MultiDiGraph()
    for node in nodes:
        graph.add_node(node_id(node["account_id"], node["external_side"]), **node)
    for transaction in transactions:
        graph.add_edge(node_id(transaction["sender_account_id"], "sender"),
                       node_id(transaction["receiver_account_id"], "receiver"),
                       key=transaction["transaction_id"], **transaction)
    return graph


def cytoscape(graph, edge_limit=None):
    ordered = sorted(graph.edges(keys=True, data=True),
                     key=lambda edge: (datetime.fromisoformat(edge[3]["timestamp"]), edge[2]))
    return {
        "nodes": [{"data": {"id": key, **node}} for key, node in graph.nodes(data=True)],
        "edges": [{"data": {"id": key, "source": sender, "target": receiver, **transaction}}
                  for sender, receiver, key, transaction in ordered[:edge_limit]],
    }
