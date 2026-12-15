#!/usr/bin/env python3
"""Validate alert evidence, date cutoffs, recorded selection, and the immutable ledger."""
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))

from app.data_pipeline.exporter import write_json
from app.monitoring.commands import REPORTS, arguments, inspect
from app.monitoring.config import load_config

if __name__ == "__main__":
    args = arguments(__doc__)
    result = inspect(args.run_id, cfg=load_config(args.config))
    write_json(result, REPORTS / "validation.json")
    print(result["validation"])
