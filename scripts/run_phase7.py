"""Validate three bounded financial graphs on the operational database."""
from datetime import datetime, timedelta
from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))

from app.repositories.toolkit import toolkit_engines
from app.tools.demo import setup

def main():
    reader, writer = toolkit_engines()
    try:
        registry, examples, before = setup(reader, writer)
        for row in examples:
            ctx = registry.establish(row["alert_id"], identity="phase7-demo", include_owned=True)
            alert = registry.execute("get_alert", {"alert_id":ctx.alert_id}, ctx).data["alert"]
            arguments = {"root_account_id": alert["account_id"], "start_date": alert["observation_start"],
                         "end_date": alert["observation_end"], "max_nodes": 40, "max_edges": 100}
            result = registry.execute("build_transaction_graph", arguments, ctx)
            denied = registry.execute("build_transaction_graph", arguments | {"root_account_id": "out-of-scope"}, ctx)
            future = registry.execute("build_transaction_graph", arguments | {
                "end_date": (ctx.as_of + timedelta(seconds=1)).isoformat()}, ctx)
            assert denied.status == "permission_denied" and future.status == "invalid_input"
            assert result.status in {"success","partial"} and result.data["analytics"]["completed_transactions"]
            data = result.data
            assert all(datetime.fromisoformat(tx["data"]["timestamp"]) < ctx.as_of for tx in data["cytoscape"]["edges"])
            assert data["analytics"]["completed_transactions"] == sum(edge["count"] for edge in data["edges"])
            assert all(node["authorized"] == (node["account_id"] in ctx.account_ids) for node in data["nodes"])
            related = registry.execute("get_related_accounts", {
                "account_id":alert["account_id"], "start_date":alert["observation_start"],
                "end_date":alert["observation_end"], "limit":12}, ctx)
            assert related.status in {"success", "partial"}
            print(row["alert_type"], ctx.alert_id, len(data["nodes"]), len(data["edges"]),
                  data["analytics"]["completed_transactions"], len(data["cytoscape"]["edges"]))
        assert setup(reader, writer)[2] == before and before["difference_centimes"] == 0
        assert before["transaction_count"] == 100_000 and before["alert_count"] == 100
    finally:
        reader.dispose()
        writer.dispose()

if __name__ == "__main__":
    main()
