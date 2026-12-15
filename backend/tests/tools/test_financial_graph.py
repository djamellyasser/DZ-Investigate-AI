from app.financial_graph import cytoscape, flow_summary, transaction_graph


def test_directed_multigraph_preserves_movements_and_integer_flow():
    nodes = [{"account_id": aid, "external_side": side, "authorized": aid == "A"}
             for aid, side in [("A", None), ("B", None), ("C", None), (None, "sender")]]
    movements = [dict(transaction_id=ref, sender_account_id=sender, receiver_account_id=receiver,
                      amount_centimes=amount, timestamp="2025-06-29T19:00:00+01:00")
                 for ref, sender, receiver, amount in [
                     ("1", "A", "B", 2**54), ("2", "A", "B", 101), ("3", "B", "A", 201),
                     ("4", None, "A", 301), ("5", None, "C", 401)]]
    edges = [dict(sender_account_id=sender, receiver_account_id=receiver,
                  amount_centimes=amount, count=count, own_customer_transfer=False,
                  touches_untracked_endpoint=sender is None)
             for sender, receiver, amount, count in [
                 ("A", "B", 2**54 + 101, 2), ("B", "A", 201, 1),
                 (None, "A", 301, 1), (None, "C", 401, 1)]]
    graph = transaction_graph(nodes, movements)
    assert graph["account:A"]["account:B"]["2"] == movements[1]
    summary = flow_summary(nodes, edges)
    assert summary["completed_transactions"] == 5
    assert summary["node_metrics"]["account:A"]["weighted_degree_centimes"] == 2**54 + 603
    assert summary["weak_account_components"] == [["account:A", "account:B"], ["account:C"]]
    assert summary["repeated_directed_relationships"] == 1
    elements = {edge["data"]["id"]: edge["data"] for edge in cytoscape(graph)["edges"]}
    assert len(cytoscape(graph, 2)["edges"]) == 2
    assert elements["4"]["source"] == "external:sender"
    assert elements["1"]["amount_centimes"] == 2**54
