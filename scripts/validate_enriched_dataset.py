#!/usr/bin/env python3
"""Verify the Phase 2 release and the preserved Phase 1 ledger."""
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))

from app.data_pipeline.enrichment.storage import arguments, validate_exports


if __name__ == "__main__":
    _, _, result = validate_exports(arguments(__doc__))
    print(json.dumps(result, indent=2))
    raise SystemExit(0 if result["valid"] else 1)
