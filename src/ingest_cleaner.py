"""Compatibility shim re-exporting from the canonical `backend.engine.ingest` module."""

from pathlib import Path
import sys

_ROOT = Path(__file__).resolve().parents[1]
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))

from backend.engine.ingest import *  # noqa: F401,F403
