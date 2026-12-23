"""Vercel FastAPI service entrypoint (`main:app`) with top-level `app` binding."""

import logging
from pathlib import Path
import sys
import traceback

from fastapi import FastAPI
from fastapi.responses import JSONResponse

BACKEND_DIR = Path(__file__).resolve().parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))


def _build_app() -> FastAPI:
    try:
        from app.main import app as smartnews_app

        return smartnews_app
    except Exception as exc:  # pragma: no cover - diagnostic guard for serverless cold start
        logging.exception("SmartNews backend import failed: %s", exc)
        exc_name = type(exc).__name__
        raw_msg = str(exc)
        safe_msg = (
            f"{exc_name}: database URL or credential error"
            if ("://" in raw_msg or "@" in raw_msg or "password" in raw_msg.lower())
            else f"{exc_name}: {raw_msg[:300]}"
        )
        safe_tb = [
            line
            for line in traceback.format_exc().splitlines()[-6:]
            if "://" not in line and "password" not in line.lower() and "@" not in line
        ]

        fallback = FastAPI(title="SmartNews API (Diagnostic Fallback)")

        @fallback.api_route("/{full_path:path}", methods=["GET", "POST", "PUT", "DELETE", "OPTIONS"])
        def _startup_diagnostic_handler(full_path: str):
            return JSONResponse(
                status_code=503,
                content={
                    "status": "error",
                    "stage": "module_import",
                    "detail": safe_msg,
                    "trace_tail": safe_tb,
                },
            )

        return fallback


app = _build_app()
