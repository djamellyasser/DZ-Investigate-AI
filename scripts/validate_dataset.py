#!/usr/bin/env python3
"""Validate an existing DZ-BankSim operational export."""
import argparse
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from app.data_pipeline.config import DEFAULT_CONFIG, load_config
from app.data_pipeline.exporter import read_tables
from app.data_pipeline.validation import validate


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, default=DEFAULT_CONFIG)
    parser.add_argument("--input", type=Path, default=ROOT / "data" / "synthetic")
    args = parser.parse_args()
    report = validate(read_tables(args.input), load_config(args.config))
    print(json.dumps(report, indent=2))
    return 0 if report["valid"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
