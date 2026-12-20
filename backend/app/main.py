"""FrostLink FastAPI application entrypoint (Vercel Python / Uvicorn, Neon PostgreSQL / SQLite, Gemini, Cloudinary)."""

from contextlib import asynccontextmanager
from pathlib import Path
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from sqlalchemy import text

from app.config import database as db_mod
from app.config.logging_config import logger
from app.config.settings import get_settings, redact_database_url
from app.middleware.rate_limiter import RateLimitMiddleware
from app.routers import admin, auth, deliveries, donations, intelligence, inventory, matching, requests, transfers
from app.services.scheduler_service import start_scheduler, stop_scheduler
from app.services.seed_service import seed_demo_data


@asynccontextmanager
async def lifespan(_app: FastAPI):
    settings = get_settings()
    db_url = settings.normalized_database_url
    db_kind = "sqlite" if db_url.startswith("sqlite") else ("postgresql" if db_url else "unconfigured")
    logger.info(
        "Starting FrostLink API | DEMO_MODE=%s | DB=%s | TARGET=%s | VERCEL=%s",
        settings.demo_mode,
        db_kind,
        redact_database_url(db_url),
        settings.is_vercel,
    )

    if settings.demo_mode and not settings.is_vercel and db_mod.engine is not None and db_mod.SessionLocal is not None:
        db_mod.Base.metadata.create_all(bind=db_mod.engine)
        db = db_mod.SessionLocal()
        try:
            seeded = seed_demo_data(db, force_reset=False)
            if seeded:
                logger.info("Seeded initial Area A/B/C FrostLink demo dataset.")
        finally:
            db.close()

    start_scheduler()
    yield
    stop_scheduler()
    logger.info("Shutting down FrostLink API.")


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(
        title="FrostLink API",
        description="Intelligent Winter Relief & Resource Distribution Network (WarmthOS + AidSync)",
        version="2.0.0",
        lifespan=lifespan,
    )

    app.add_middleware(RateLimitMiddleware)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    prefix = settings.api_prefix
    app.include_router(auth.router, prefix=prefix)
    app.include_router(donations.router, prefix=prefix)
    app.include_router(requests.router, prefix=prefix)
    app.include_router(inventory.router, prefix=prefix)
    app.include_router(matching.router, prefix=prefix)
    app.include_router(transfers.router, prefix=prefix)
    app.include_router(deliveries.router, prefix=prefix)
    app.include_router(intelligence.router, prefix=prefix)
    app.include_router(admin.router, prefix=prefix)

    # Serve local dev uploads only in local non-serverless DEMO_MODE
    if settings.demo_mode and not settings.is_vercel:
        upload_path = Path(settings.local_upload_dir)
        upload_path.mkdir(parents=True, exist_ok=True)
        app.mount("/uploads", StaticFiles(directory=str(upload_path)), name="uploads")

    @app.get("/", tags=["Health"])
    def root():
        return {
            "service": "FrostLink API",
            "version": "2.0.0",
            "health": "/health",
            "docs": "/docs",
        }

    @app.get("/health", tags=["Health"])
    def health_check():
        db_url = settings.normalized_database_url
        db_kind = "sqlite" if db_url.startswith("sqlite") else ("postgresql" if db_url else "unconfigured")
        db_connected = False
        db_error = db_mod.db_init_error

        if db_mod.engine is not None:
            try:
                with db_mod.engine.connect() as conn:
                    conn.execute(text("SELECT 1"))
                db_connected = True
                db_error = None
            except Exception as exc:
                db_error = f"Database connectivity check failed ({type(exc).__name__})."
                logger.warning("Health check database ping failed: %s", type(exc).__name__)

        return {
            "status": "healthy" if db_connected else "degraded",
            "service": "FrostLink API",
            "version": "2.0.0",
            "runtime": "vercel-serverless" if settings.is_vercel else "uvicorn",
            "demo_mode": settings.demo_mode,
            "database_backend": db_kind,
            "database_connected": db_connected,
            "database_error": db_error,
            "scheduler_mode": "vercel-cron" if settings.is_vercel else ("apscheduler" if settings.scheduler_enabled else "disabled"),
            "ai_provider": "google-gemini" if settings.gemini_api_key else "demo-local",
            "storage_provider": "cloudinary" if (settings.cloudinary_cloud_name and settings.cloudinary_api_key and settings.cloudinary_api_secret) else "local",
        }

    return app


app = create_app()
