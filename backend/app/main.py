from contextlib import asynccontextmanager
import logging
from pathlib import Path
import sys
import threading

_BACKEND_ROOT = str(Path(__file__).resolve().parents[1])
if _BACKEND_ROOT not in sys.path:
    sys.path.insert(0, _BACKEND_ROOT)

from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from app.api.admin import router as admin_router
from app.api.auth import router as auth_router
from app.api.cron import router as cron_router
from app.api.health import router as health_router
from app.api.news import router as news_router
from app.api.subscribers import router as subscribers_router
from app.config import get_settings
from app.database.seed import ensure_default_categories
from app.database.session import SessionLocal
from app.scheduler.runner import build_background_scheduler, run_startup_catchup_if_stale

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s [%(name)s] %(message)s",
)
logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    settings = get_settings()
    try:
        db = SessionLocal()
        try:
            ensure_default_categories(db)
        finally:
            db.close()
    except Exception as exc:
        logger.warning(
            "Startup category seed skipped (%s): %s",
            type(exc).__name__,
            exc,
        )

    embedded_scheduler = None
    if settings.enable_embedded_scheduler:
        logger.info("Starting embedded single-worker APScheduler in FastAPI lifespan...")
        embedded_scheduler = build_background_scheduler()
        embedded_scheduler.start()
        threading.Thread(
            target=run_startup_catchup_if_stale,
            name="smartnews-startup-catchup",
            daemon=True,
        ).start()

    try:
        yield
    finally:
        if embedded_scheduler is not None:
            embedded_scheduler.shutdown(wait=False)


def create_app() -> FastAPI:
    settings = get_settings()

    application = FastAPI(
        title=settings.app_name,
        version="1.0.0",
        lifespan=lifespan,
    )

    application.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins(),
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "DELETE", "OPTIONS"],
        allow_headers=["Content-Type", "X-CSRF-Token", "Authorization"],
    )

    @application.exception_handler(Exception)
    async def unhandled_exception_handler(_request: Request, exc: Exception) -> JSONResponse:
        logging.getLogger(__name__).exception("Unhandled backend exception: %s", exc)
        return JSONResponse(
            status_code=500,
            content={"detail": "Internal server error while processing your request."},
        )

    prefix = settings.api_v1_prefix
    application.include_router(health_router)
    application.include_router(health_router, prefix=prefix)
    application.include_router(auth_router, prefix=prefix)
    application.include_router(subscribers_router, prefix=prefix)
    application.include_router(news_router, prefix=prefix)
    application.include_router(admin_router, prefix=prefix)
    application.include_router(cron_router, prefix=prefix)

    # Serve built Vite frontend from ../dist (relative to backend/) when present
    dist_dir = (Path(__file__).resolve().parents[2] / "dist").resolve()
    index_html = dist_dir / "index.html"
    if settings.serve_frontend_dist and index_html.is_file():
        assets_dir = dist_dir / "assets"
        if assets_dir.is_dir():
            application.mount(
                "/assets",
                StaticFiles(directory=str(assets_dir)),
                name="frontend-assets",
            )

        @application.get("/{full_path:path}", include_in_schema=False)
        def serve_spa(full_path: str):
            if full_path.startswith("api/") or full_path == "api":
                raise HTTPException(status_code=404, detail="Not Found")
            if full_path:
                candidate = (dist_dir / full_path).resolve()
                if candidate.is_relative_to(dist_dir) and candidate.is_file():
                    return FileResponse(str(candidate))
            return FileResponse(str(index_html))

    return application


app = create_app()
