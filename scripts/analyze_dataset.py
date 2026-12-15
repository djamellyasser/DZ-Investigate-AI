#!/usr/bin/env python3
"""Generate figures and print EDA statistics for a validated operational export."""
import argparse
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from app.data_pipeline.analysis import analyze
from app.data_pipeline.config import DEFAULT_CONFIG, load_config
from app.data_pipeline.exporter import read_tables
from app.data_pipeline.validation import validate


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, default=DEFAULT_CONFIG)
    parser.add_argument("--input", type=Path, default=ROOT / "data" / "synthetic")
    parser.add_argument("--figures", type=Path, default=ROOT / "data" / "reports" / "figures")
    args = parser.parse_args()
    cfg = load_config(args.config)
    tables = read_tables(args.input)
    quality = validate(tables, cfg)
    if not quality["valid"]:
        raise SystemExit(f"Validation failed: {quality['errors']}")
    print(json.dumps(analyze(tables, quality, cfg, args.figures), indent=2))


if __name__ == "__main__":
    main()
