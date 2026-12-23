"""Vercel FastAPI service entrypoint (`main:app`) with safe redacted boot diagnostics."""

import logging
from pathlib import Path
import sys
import traceback

from fastapi import FastAPI
from fastapi.responses import JSONResponse

BACKEND_DIR = Path(__file__).resolve().parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

try:
    from app.main import app  # noqa: E402, F401
except Exception as exc:  # pragma: no cover - diagnostic guard for serverless cold start
    logging.exception("SmartNews backend import failed: %s", exc)
    _exc_name = type(exc).__name__
    _raw_msg = str(exc)
    _safe_msg = (
        f"{_exc_name}: database URL or credential error"
        if ("://" in _raw_msg or "@" in _raw_msg or "password" in _raw_msg.lower())
        else f"{_exc_name}: {_raw_msg[:300]}"
    )
    _safe_tb = [
        line
        for line in traceback.format_exc().splitlines()[-6:]
        if "://" not in line and "password" not in line.lower() and "@" not in line
    ]

    app = FastAPI(title="SmartNews API (Diagnostic Fallback)")

    @app.api_route("/{full_path:path}", methods=["GET", "POST", "PUT", "DELETE", "OPTIONS"])
    def _startup_diagnostic_handler(full_path: str):
        return JSONResponse(
            status_code=503,
            content={
                "status": "error",
                "stage": "module_import",
                "detail": _safe_msg,
                "trace_tail": _safe_tb,
            },
        )
