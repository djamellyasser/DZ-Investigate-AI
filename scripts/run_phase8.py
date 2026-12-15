"""Run the six roles on the three existing synthetic alerts."""
import argparse
from contextlib import nullcontext
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))

from app.agents.demo import MockGroq, summary
from app.agents.runtime import Execution, load_budget
from app.agents.specialists import SPECIALISTS, report, supervisor, verify
from app.core.config import get_settings
from app.repositories.toolkit import toolkit_engines
from app.services.llm.groq import GroqService
from app.tools.demo import setup


def provider(real):
    if not real:
        return nullcontext(MockGroq())
    settings = get_settings()
    if settings.llm_model not in {"openai/gpt-oss-20b", "openai/gpt-oss-120b"}:
        raise SystemExit("Set LLM_MODEL to openai/gpt-oss-20b or openai/gpt-oss-120b.")
    if not settings.groq_api_key.get_secret_value().strip():
        raise SystemExit("Real demo requires GROQ_API_KEY.")
    return GroqService(settings)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--real", action="store_true", help="Use Groq with the synthetic demo alerts.")
    parser.add_argument("--alert", choices=["R01", "R09", "R10"])
    args = parser.parse_args()
    reader, writer = toolkit_engines()
    try:
        registry, examples, before = setup(reader, writer)
        with provider(args.real) as llm:
            for example in examples:
                if args.alert and example["alert_type"] != args.alert:
                    continue
                context = registry.establish(example["alert_id"], identity="phase8-demo", include_owned=True)
                run = Execution(registry, context, llm, load_budget())
                alert, plan, seed = supervisor(run)
                findings = [seed]
                if alert:
                    findings.extend(SPECIALISTS[branch](run, alert) for branch in dict.fromkeys(plan.branches))
                verified, assessment = verify(run, findings)
                draft = report(run, verified, assessment, alert)
                print(json.dumps(summary(example["alert_type"], draft, run.usage)), flush=True)
                if not draft.facts:
                    raise RuntimeError("No factual evidence verified for the demo alert.")
        assert setup(reader, writer)[2] == before
    finally:
        reader.dispose()
        writer.dispose()


if __name__ == "__main__":
    main()
