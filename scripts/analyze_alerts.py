#!/usr/bin/env python3
"""Analyze the persisted monitoring batch and run a read-only sensitivity check."""
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))

from app.data_pipeline.exporter import write_json
from app.monitoring.analysis import markdown, plot
from app.monitoring.commands import REPORTS, arguments, inspect
from app.monitoring.config import load_config

if __name__ == "__main__":
    args = arguments(__doc__)
    result = inspect(args.run_id, cfg=load_config(args.config), sensitivity=True)
    plot(result, REPORTS / "figures")
    write_json(result, REPORTS / "analysis.json")
    report = REPORTS / "analysis.md"
    report.write_text(markdown(result), encoding="utf-8")
    print(report)
