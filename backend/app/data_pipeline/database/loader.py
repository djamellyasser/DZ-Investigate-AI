from dataclasses import dataclass
from hashlib import sha256
import json
from pathlib import Path

import pyarrow.parquet as pq

from app.data_pipeline.config import load_config as phase1_config
from app.data_pipeline.enrichment.config import Config
from app.data_pipeline.enrichment.provenance import Inputs, canonical_json, file_hash
from app.data_pipeline.enrichment.schemas import TABLES as PHASE2
from app.data_pipeline.enrichment.validation import validate as verify_enrichment
from app.data_pipeline.exporter import SCHEMAS as PHASE1
from app.data_pipeline.validation import validate as verify_phase1
from app.data_pipeline.database.transformer import transform

EVALUATION_FIELDS = frozenset({
    "case_id", "scenario_kind", "expected_observations", "expected_review", "context_tags",
    "expected_evidence_references", "expected_agent_behavior", "supplemental_evidence",
    "original_scenario_kind", "relevant_document_ids", "missing_information", "ground_truth", "answer_key",
})


def contains_evaluation(value):
    if isinstance(value, dict):
        return bool(EVALUATION_FIELDS.intersection(value)) or any(contains_evaluation(item) for item in value.values())
    if isinstance(value, (list, tuple)):
        return any(contains_evaluation(item) for item in value)
    return isinstance(value, str) and "DZ-EVAL-" in value.upper()


@dataclass(frozen=True)
class Release:
    rows: dict
    hashes: dict
    paths: dict
    reconciliation: dict
    pdf_count: int

    @property
    def release_id(self):
        return sha256(canonical_json(self.hashes).encode()).hexdigest()

    def check_unchanged(self):
        if self.hashes != {key: file_hash(path) for key, path in self.paths.items()}:
            raise ValueError("Operational source changed during validation or import")


def load_release(original: Path, enriched: Path, phase1_manifest: Path, config_path: Path):
    baseline = json.loads(phase1_manifest.read_text(encoding="utf-8"))
    manifest_path = enriched / "enrichment_metadata.json"
    enriched_manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    paths = {"phase1/manifest.json": phase1_manifest, "phase2/manifest.json": manifest_path}
    hashes = {name: file_hash(path) for name, path in paths.items()}
    raw = {}
    for number, directory, schemas in ((1, original, PHASE1), (2, enriched, PHASE2)):
        for name, schema in schemas.items():
            path = directory / f"{name}.parquet"
            if path.resolve().parent != directory.resolve():
                raise ValueError(f"Invalid operational path for {name}")
            value = file_hash(path)
            if number == 1:
                expected = (
                    baseline["operational_sha256"][name],
                    enriched_manifest["phase1_before_sha256"][f"operational/{name}.parquet"],
                    enriched_manifest["phase1_after_sha256"][f"operational/{name}.parquet"],
                )
            else:
                expected = (enriched_manifest["enrichment_sha256"][path.name],)
            if any(value != item for item in expected):
                raise ValueError(f"Source checksum mismatch: {name}")
            table = pq.read_table(path)
            if not table.schema.equals(schema, check_metadata=False) or EVALUATION_FIELDS.intersection(table.schema.names):
                raise ValueError(f"Unexpected operational schema: {name}")
            if any(not field.nullable and table[field.name].null_count for field in schema):
                raise ValueError(f"Missing required data: {name}")
            key = f"phase{number}/{path.name}"
            paths[key], hashes[key], raw[name] = path, value, table

    cfg = phase1_config(config_path)
    original_tables = {name: raw[name] for name in PHASE1}
    quality = verify_phase1(original_tables, cfg)
    if not quality["valid"] or quality["reconciliation"] != baseline["quality"]["reconciliation"]:
        raise ValueError("Phase 1 integrity or reconciliation failed")
    extra = {name: raw[name].to_pylist() for name in PHASE2}
    for document in extra["documents"]:
        relative = document["file_path"]
        if relative:
            path = enriched / relative
            if relative != f"documents/{document['document_id']}.pdf" or path.resolve().parent != (enriched / "documents").resolve():
                raise ValueError("A PDF reference escapes the allowlisted document directory")
            if (enriched / "documents").is_symlink():
                raise ValueError("Document directory must be part of the release")
            paths[f"phase2/{relative}"] = path
            hashes[f"phase2/{relative}"] = document["file_sha256"]
    enrichment_cfg = Config.model_validate(enriched_manifest["configuration"])
    # Evaluation is not a loader input. All operational Phase 2 checks still run.
    operational_cfg = enrichment_cfg.model_copy(update={
        "evaluation": enrichment_cfg.evaluation.model_copy(update={"enrich_existing_cases": False}),
    })
    enriched_quality = verify_enrichment(
        Inputs.from_tables(original_tables), operational_cfg, cfg, extra, [], [], enriched,
    )
    if not enriched_quality["valid"]:
        raise ValueError(f"Phase 2 operational integrity failed: {enriched_quality['errors']}")
    rows = transform(raw)
    if any(contains_evaluation(records) for records in rows.values()):
        raise ValueError("Operational data contains an evaluation annotation")
    release = Release(rows, hashes, paths, quality["reconciliation"], enriched_quality["pdf_count"])
    release.check_unchanged()
    return release
