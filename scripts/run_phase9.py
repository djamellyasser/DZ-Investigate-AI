"""Checkpoint synthetic investigations and wait for a human draft review."""
import argparse
import json
import os
from pathlib import Path
import pwd
import sys
from uuid import uuid4

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))

from run_phase8 import provider
from app.agents.contracts import Draft
from app.agents.demo import summary
from app.agents.runtime import load_budget
from app.orchestration.checkpoints import PostgresCheckpoints
from app.orchestration.workflow import InvestigationWorkflow
from app.repositories.toolkit import toolkit_engines
from app.tools.demo import setup


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--real", action="store_true", help="Use Groq with the synthetic demo alerts.")
    parser.add_argument("--setup-checkpoints", action="store_true", help="Initialize the dedicated checkpoint database.")
    parser.add_argument("--thread", help="Load a previously started thread.")
    parser.add_argument("--alert", choices=["R01", "R09", "R10"], help="Select one demo alert.")
    parser.add_argument("--review", choices=["reviewed", "changes_requested"])
    parser.add_argument("--notes", help="Human review notes.")
    parser.add_argument("--show-draft", action="store_true", help="Print the full synthetic draft and evidence.")
    args = parser.parse_args()
    if (args.thread and not args.alert or args.review and not (args.thread and args.notes)
            or args.notes and not args.review):
        parser.error("Supply --alert with --thread and supply --thread and --notes with --review.")
    dsn = os.environ.get("INVESTIGATION_CHECKPOINT_DSN")
    if not dsn:
        parser.error("Set INVESTIGATION_CHECKPOINT_DSN to the dedicated PostgreSQL workflow database.")
    checkpoints = PostgresCheckpoints(dsn)
    if args.setup_checkpoints:
        checkpoints.setup()
    account = pwd.getpwuid(os.geteuid()).pw_name
    allowed_reviewer = os.environ.get("INVESTIGATION_DEMO_REVIEWER")
    reader, writer = toolkit_engines()
    try:
        registry, examples, before = setup(reader, writer)
        with provider(args.real) as llm:
            workflow = InvestigationWorkflow(registry, llm, checkpoints, load_budget(),
                                             authorize_review=lambda reviewer, _: reviewer == account == allowed_reviewer)
            for example in examples:
                rule = example["alert_type"]
                if args.alert and rule != args.alert:
                    continue
                context = registry.establish(example["alert_id"], identity="phase9-demo", include_owned=True)
                thread = args.thread or str(uuid4())
                if args.review:
                    state = workflow.resume(thread, context, reviewer=account,
                                            review={"disposition": args.review, "notes": args.notes})
                elif args.thread:
                    state = workflow.recover(thread, context)
                else:
                    state = workflow.start(thread, context)
                result = summary(rule, Draft.model_validate(state["draft"]), state["usage"])
                result.update(thread=thread, awaiting_review=bool(state.get("__interrupt__")),
                              review=state.get("review"), additional_rounds=state["round_number"])
                if args.show_draft:
                    result["draft"] = state["draft"]
                print(json.dumps(result), flush=True)
        assert setup(reader, writer)[2] == before
    finally:
        reader.dispose()
        writer.dispose()


if __name__ == "__main__":
    main()
