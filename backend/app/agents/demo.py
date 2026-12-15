"""Demo-only provider and compact execution summaries for synthetic alerts."""
import json

from app.agents.specialists import BRANCHES
from app.services.llm.base import Completion


class MockGroq:
    def generate_structured(self, messages, tokens, timeout):
        role = messages[0].content
        data = json.loads(messages[1].content)
        if role.startswith("Supervisor"):
            return Completion(json.dumps({"branches": BRANCHES}))
        facts = data.get("candidates", data.get("verified", []))
        return Completion(json.dumps({"facts": [row["id"] for row in facts[:8]]}))


def summary(rule, draft, usage):
    return {"rule": rule, "alert_id": draft.alert_id, "verified_facts": len(draft.facts),
            "citations": sum(f.verification_arguments["claim_type"] == "regulatory_citation" for f in draft.facts),
            "uncertainties": draft.uncertainties, "usage": dict(usage)}
