#!/usr/bin/env python3
"""Thin wrapper & CLI entrypoint pointing to backend.boyang_engine.openalex_api."""

from __future__ import annotations

import sys
from pathlib import Path

_BACKEND_DIR = Path(__file__).resolve().parents[4] / "backend"
if str(_BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(_BACKEND_DIR))

from boyang_engine.openalex_api import *  # noqa: F401, F403, E402
from boyang_engine.openalex_api import main  # noqa: F401, E402

if __name__ == "__main__":
    main()
