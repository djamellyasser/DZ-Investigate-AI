#!/usr/bin/env python3
"""Run the Phase 5 read-only toolkit demonstration and benchmarks."""
import argparse
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))

from app.core.logging import configure_logging
from app.data_pipeline.exporter import write_json
from app.repositories.toolkit import toolkit_engines
from app.tools.demo import REPORTS, audit_access, audit_demo, benchmark, setup, walk

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--smoke", action="store_true", help="Skip repeated benchmark measurements.")
    parser.add_argument("--repeats", type=int, default=3, choices=range(1, 21))
    args = parser.parse_args()
    configure_logging(False)
    reader, writer = toolkit_engines()
    try:
        registry, examples, before = setup(reader, writer)
        demos, audits, calls = [], [], {}
        for example in examples:
            demo, context, invocations = walk(registry, example["alert_id"])
            demos.append(demo)
            audits.append(audit_demo(registry, demo, context))
            for name, invocation in invocations.items():
                calls.setdefault(name, invocation)
        _, _, after = setup(reader, writer)
        assert before == after and after["difference_centimes"] == 0 and after["mismatch_count"] == 0
        results = {"revision": "0008_investigation_toolkit", "tool_count": len(registry.catalog()),
                   "unavailable_tools": [item["name"] for item in registry.catalog() if not item["available"]],
                   "source_references_verified": audits, "preservation": after, "demos": demos,
                   "access_checks": audit_access(registry, context), "temporal_checks": True}
        if not args.smoke:
            results["benchmark"] = benchmark(registry, calls, examples, args.repeats)
            _, _, final = setup(reader, writer)
            assert final == before
            write_json(results["benchmark"], REPORTS / "benchmark.json")
        write_json(registry.catalog(), REPORTS / "schemas.json")
        write_json(results, REPORTS / ("smoke.json" if args.smoke else "validation.json"))
        print(f"Verified {len(demos)} demonstrations and {sum(audits)} scoped references. Alerts and ledger unchanged.")
    finally:
        reader.dispose()
        writer.dispose()

if __name__ == "__main__":
    main()
