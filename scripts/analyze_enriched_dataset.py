#!/usr/bin/env python3
"""Analyze Phase 2 exports and generate their quality report and figures."""
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))

from app.data_pipeline.enrichment.analysis import figures, report, summarize
from app.data_pipeline.enrichment.storage import arguments, validate_exports
from app.data_pipeline.exporter import write_json


def main():
    args = arguments(__doc__)
    data, cases, validation = validate_exports(args)
    if not validation["valid"]:
        raise SystemExit(f"Enrichment validation failed: {validation['errors']}")
    summary = summarize(data, cases, validation)
    figures(data, summary, args.output / "figures")
    write_json(summary, args.output / "quality_summary.json")
    destination = args.output / "quality-report.md"
    destination.write_text(report(summary), encoding="utf-8")
    print(destination)


if __name__ == "__main__":
    main()
