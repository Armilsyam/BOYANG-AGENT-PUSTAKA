"""Thin re-export wrapper pointing to backend.boyang_engine.verifier."""

from __future__ import annotations

import sys
from pathlib import Path

_BACKEND_DIR = Path(__file__).resolve().parent.parent / "backend"
if str(_BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(_BACKEND_DIR))

from boyang_engine.verifier import *  # noqa: F401, F403, E402
