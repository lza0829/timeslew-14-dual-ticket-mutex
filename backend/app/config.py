from __future__ import annotations
import os
from pathlib import Path

PROJECT_NAME = "校时楔"
DB_PATH = Path(os.environ.get("TIMESLEW_DB", str(Path(__file__).resolve().parents[2] / "data" / "timeslew.db")))
DB_PATH.parent.mkdir(parents=True, exist_ok=True)
