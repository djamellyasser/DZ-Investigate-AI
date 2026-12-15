#!/usr/bin/env python3
"""Generate and audit DZ-BankSim using a Python 3.12 data environment."""
import argparse
import hashlib
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

import pyarrow as pa

from app.data_pipeline.analysis import analyze, format_report
from app.data_pipeline.config import DEFAULT_CONFIG, load_config
from app.data_pipeline.exporter import EVALUATION_SCHEMA, read_tables, write_json, write_parquet
from app.data_pipeline.pipeline import generate
from app.data_pipeline.validation import validate


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, default=DEFAULT_CONFIG)
    parser.add_argument("--output", type=Path, default=ROOT / "data" / "synthetic")
    parser.add_argument("--reports", type=Path, default=ROOT / "data" / "reports")
    parser.add_argument("--evaluation", type=Path, default=ROOT / "evaluation" / "ground_truth")
    parser.add_argument("--quality-report", type=Path, default=ROOT / "docs" / "data-quality-report.md")
    args = parser.parse_args()
    operational = args.output.resolve()
    for path in (args.evaluation, args.reports, args.quality_report):
        if path.resolve().is_relative_to(operational):
            parser.error("Evaluation and report files must be outside the operational export directory")

    config = load_config(args.config)
    tables, cases = generate(config)
    quality = validate(tables, config)
    if not quality["valid"]:
        raise SystemExit(f"Validation failed: {quality['errors']}")
    for name, table in tables.items():
        write_parquet(table, args.output / f"{name}.parquet")
    exported = read_tables(args.output)
    for name, table in exported.items():
        if not table.equals(tables[name], check_metadata=True):
            raise SystemExit(f"Parquet round-trip changed {name}")
    write_parquet(pa.Table.from_pylist(cases, schema=EVALUATION_SCHEMA),
                  args.evaluation / "investigation_cases.parquet")

    stats = analyze(exported, quality, config, args.reports / "figures")
    checksums = {}
    for name in tables:
        with (args.output / f"{name}.parquet").open("rb") as handle:
            checksums[name] = hashlib.file_digest(handle, "sha256").hexdigest()
    write_json({"configuration": config.model_dump(mode="json"), "quality": quality,
                "statistics": stats, "operational_sha256": checksums, "evaluation_cases": len(cases)},
               args.reports / "summary.json")
    args.quality_report.parent.mkdir(parents=True, exist_ok=True)
    args.quality_report.write_text(format_report(config, quality, stats, len(cases), checksums), encoding="utf-8")
    print("Generated and verified", quality["row_counts"])
    print("Transaction statuses", stats["statuses"])
    print("Evaluation cases", len(cases))
    print("Balance reconciliation difference (centimes)", quality["reconciliation"]["difference_minor"])
    print("Report", args.quality_report)


if __name__ == "__main__":
    main()
