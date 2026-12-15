#!/usr/bin/env python3
"""Generate Phase 2 enrichment without modifying the Phase 1 release."""
from pathlib import Path
from shutil import copyfile
import sys
from tempfile import TemporaryDirectory

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))

from app.data_pipeline.enrichment import pipeline
from app.data_pipeline.enrichment.document_generator import render_samples
from app.data_pipeline.enrichment.provenance import file_hash, protected_hashes
from app.data_pipeline.enrichment.schemas import CASES, TABLES, as_table
from app.data_pipeline.enrichment.storage import EVAL_FILE, MARKER, arguments, load_inputs, read_enriched
from app.data_pipeline.enrichment.validation import validate
from app.data_pipeline.exporter import write_json, write_parquet


def publish(stage, output, backup, evaluation, staged_cases):
    if output.exists() and any(output.iterdir()) and not (output / MARKER).is_file():
        raise ValueError("Refusing to replace a directory without an enrichment manifest")
    evaluation.mkdir(parents=True, exist_ok=True)
    final_cases = evaluation / EVAL_FILE
    with TemporaryDirectory(prefix=".enrich-cases-", dir=evaluation) as directory:
        scratch = Path(directory)
        pending, previous = scratch / "pending.parquet", scratch / "previous.parquet"
        if staged_cases is not None:
            copyfile(staged_cases, pending)
        moved_release = False
        try:
            if final_cases.exists():
                final_cases.rename(previous)
            if output.exists():
                output.rename(backup)
            stage.rename(output)
            moved_release = True
            if staged_cases is not None:
                pending.rename(final_cases)
        except OSError:
            if moved_release:
                output.rename(stage)
            if backup.exists():
                backup.rename(output)
            if previous.exists():
                previous.rename(final_cases)
            raise


def main():
    args = arguments(__doc__)
    config, phase1, before, preserved, inputs, original = load_inputs(args)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(prefix=".enrich-", dir=args.output.parent) as temporary:
        work = Path(temporary)
        stage = work / "release"
        stage.mkdir()
        data, rng = pipeline.generate(inputs, config, phase1)
        render_samples(data["documents"], config, rng, stage)
        cases = pipeline.cases(original, inputs, data, config)
        hashes = {}
        for name, contract in TABLES.items():
            path = stage / f"{name}.parquet"
            write_parquet(as_table(data[name], contract), path)
            if read_enriched(path, contract) != data[name]:
                raise ValueError(f"Parquet round trip changed {name}")
            hashes[path.name] = file_hash(path)
        if config.evaluation.enrich_existing_cases:
            path = work / EVAL_FILE
            write_parquet(as_table(cases, CASES), path)
            if read_enriched(path, CASES) != cases:
                raise ValueError("Parquet round trip changed the cases")
            hashes[EVAL_FILE] = file_hash(path)

        report = validate(inputs, config, phase1, data, original, cases, stage)
        if not report["valid"]:
            raise ValueError(f"Enrichment validation failed: {report['errors']}")
        after = protected_hashes(args.input, args.original_cases)
        if before != after:
            raise ValueError("Protected Phase 1 exports changed during generation")
        write_json({
            "dataset": "DZ-BankSim Phase 2", "as_of_date": config.as_of_date.isoformat(),
            "configuration": config.model_dump(mode="json"), "phase1_before_sha256": before,
            "phase1_after_sha256": after, "phase1_reconciliation": preserved["reconciliation"],
            "enrichment_sha256": hashes, "validation": report,
            "provenance": {
                "phase1": "Original immutable operational exports and isolated evaluation cases",
                "calculated": "Exact centime statistics and transaction references derived from Phase 1",
                "public_statistics": "Phase 1 source registry only; no new aggregate facts were applied",
                "synthetic": "Declared profiles, supporting documents, simulated verification, and complaints",
            },
        }, stage / MARKER)
        publish(stage, args.output, work / "prior-release", args.evaluation,
                work / EVAL_FILE if config.evaluation.enrich_existing_cases else None)
        if config.evaluation.enrich_existing_cases and file_hash(args.evaluation / EVAL_FILE) != hashes[EVAL_FILE]:
            raise ValueError("Published evaluation hash did not match the validated file")
        if protected_hashes(args.input, args.original_cases) != before:
            raise ValueError("Protected Phase 1 exports changed during publication")
    print(report)


if __name__ == "__main__":
    main()
