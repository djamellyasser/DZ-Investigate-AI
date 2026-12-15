import argparse
import json
from pathlib import Path

import pyarrow.parquet as pq

from app.data_pipeline.config import DEFAULT_CONFIG as PHASE1_CONFIG, ROOT, load_config as load_phase1_config
from app.data_pipeline.enrichment.config import DEFAULT_CONFIG, load_config
from app.data_pipeline.enrichment.provenance import Inputs, file_hash, protected_hashes
from app.data_pipeline.enrichment.schemas import CASES, TABLES
from app.data_pipeline.enrichment.validation import validate
from app.data_pipeline.exporter import read_tables
from app.data_pipeline.validation import validate as validate_phase1

MARKER = "enrichment_metadata.json"
EVAL_FILE = "enriched_cases.parquet"


def arguments(description):
    parser = argparse.ArgumentParser(description=description)
    parser.add_argument("--config", type=Path, default=DEFAULT_CONFIG)
    parser.add_argument("--phase1-config", type=Path, default=PHASE1_CONFIG)
    parser.add_argument("--input", type=Path, default=ROOT / "data/synthetic")
    parser.add_argument("--original-cases", type=Path, default=ROOT / "evaluation/ground_truth/investigation_cases.parquet")
    parser.add_argument("--output", type=Path, default=ROOT / "data/enriched")
    parser.add_argument("--evaluation", type=Path, default=ROOT / "evaluation/enriched_cases")
    args = parser.parse_args()
    protected = (args.input.resolve(), args.original_cases.resolve().parent)
    output, evaluation = args.output.resolve(), args.evaluation.resolve()
    def overlap(a, b):
        return a.is_relative_to(b) or b.is_relative_to(a)
    if overlap(output, evaluation) or any(overlap(path, folder) for path in (output, evaluation) for folder in protected):
        parser.error("Input, output, and evaluation paths must be disjoint")
    return args


def load_inputs(args):
    config, phase1 = load_config(args.config), load_phase1_config(args.phase1_config)
    before = protected_hashes(args.input, args.original_cases)
    tables = read_tables(args.input)
    report = validate_phase1(tables, phase1)
    if not report["valid"]:
        raise ValueError(f"Phase 1 validation failed: {report['errors']}")
    return config, phase1, before, report, Inputs.from_tables(tables), pq.read_table(args.original_cases).to_pylist()


def read_enriched(path, contract):
    table = pq.read_table(path)
    if not table.schema.equals(contract, check_metadata=True) or any(
        table[field.name].null_count for field in contract if not field.nullable
    ):
        raise ValueError(f"Invalid schema or required null in {path.name}")
    return table.to_pylist()


def validate_exports(args):
    config, phase1, before, preserved, inputs, original = load_inputs(args)
    data = {name: read_enriched(args.output / f"{name}.parquet", contract) for name, contract in TABLES.items()}
    cases = read_enriched(args.evaluation / EVAL_FILE, CASES) if config.evaluation.enrich_existing_cases else []
    result = validate(inputs, config, phase1, data, original, cases, args.output)
    manifest = json.loads((args.output / MARKER).read_text(encoding="utf-8"))
    actual_hashes = {f"{name}.parquet": file_hash(args.output / f"{name}.parquet") for name in TABLES}
    if config.evaluation.enrich_existing_cases:
        actual_hashes[EVAL_FILE] = file_hash(args.evaluation / EVAL_FILE)
    result["phase1_unchanged"] = before == manifest["phase1_before_sha256"] == manifest["phase1_after_sha256"]
    result["phase1_reconciliation"] = preserved["reconciliation"]
    result["export_hashes_match"] = actual_hashes == manifest["enrichment_sha256"]
    result["configuration_matches"] = manifest["configuration"] == config.model_dump(mode="json")
    result["valid"] &= result["phase1_unchanged"] and result["export_hashes_match"] and result["configuration_matches"]
    return data, cases, result
