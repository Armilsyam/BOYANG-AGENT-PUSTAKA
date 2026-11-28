"""Thin re-export wrapper pointing to backend.boyang_engine.docx_processor."""

from __future__ import annotations

import sys
from pathlib import Path

_BACKEND_DIR = Path(__file__).resolve().parent.parent / "backend"
if str(_BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(_BACKEND_DIR))

from boyang_engine.docx_processor import *  # noqa: F401, F403, E402
from boyang_engine.docx_processor import _infer_document_body_font  # noqa: F401, E402
