#!/usr/bin/env python3
"""Measure representative Phase 3 PostgreSQL query plans."""
import argparse
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from app.core.config import get_settings
from app.db.session import build_engine
from app.data_pipeline.database.benchmark import benchmark
from app.data_pipeline.exporter import write_json


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--report", type=Path, default=ROOT / "data/reports/phase3/benchmark.json")
    path = parser.parse_args().report.resolve()
    if path.suffix != ".json" or path == (ROOT / "data/reports/summary.json").resolve() or any(
        path.is_relative_to((ROOT / folder).resolve()) for folder in ("data/synthetic", "data/enriched", "evaluation")
    ):
        parser.error("Write benchmark JSON outside protected source and evaluation directories")
    engine = build_engine(get_settings())
    try:
        with engine.begin() as connection:
            result = benchmark(connection)
        write_json(result, path)
        for name, metrics in result["queries"].items():
            print(f"{name:28} {metrics['median_ms']:8.3f} ms")
    finally:
        engine.dispose()
