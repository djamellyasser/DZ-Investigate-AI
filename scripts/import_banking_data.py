#!/usr/bin/env python3
"""Validate and import the operational banking release into a migrated database."""
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))

from app.data_pipeline.database.commands import arguments, run


if __name__ == "__main__":
    run(arguments(__doc__), importing=True)
