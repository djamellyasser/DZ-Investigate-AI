#!/usr/bin/env python3
"""Run deterministic Phase 4 monitoring on the imported synthetic release."""
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))

from app.data_pipeline.exporter import write_json
from app.monitoring.commands import REPORTS, arguments, generate
from app.monitoring.config import load_config

if __name__ == "__main__":
    args = arguments(__doc__, generation=True)
    result = generate(load_config(args.config), dry_run=args.dry_run)
    path = REPORTS / ("dry-run.json" if args.dry_run else "monitoring.json")
    write_json(result, path)
    print(path)
    print(result["statistics"]["candidate_count"], "triggered candidates")
    print(result["statistics"]["grouped_count"], "grouped observations")
    if "persistence" in result:
        print(result["persistence"])
