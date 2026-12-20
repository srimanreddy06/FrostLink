"""Vercel Python Serverless Function entrypoint exporting FastAPI `app` with safe startup logging."""

import logging
import sys
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

try:
    from app.main import app  # noqa: E402, F401
except Exception as exc:
    logging.getLogger("frostlink").exception("Critical startup failure importing app.main: %s", type(exc).__name__)
    raise
