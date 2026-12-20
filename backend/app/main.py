"""FrostLink FastAPI application entrypoint (PostgreSQL/SQLite, JWT, Gemini, Cloudinary, APScheduler)."""

from contextlib import asynccontextmanager
from pathlib import Path
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from app.config.database import Base, SessionLocal, engine
from app.config.logging_config import logger
from app.config.settings import get_settings
from app.middleware.rate_limiter import RateLimitMiddleware
from app.routers import admin, auth, deliveries, donations, intelligence, inventory, matching, requests, transfers
from app.services.scheduler_service import start_scheduler, stop_scheduler
from app.services.seed_service import seed_demo_data


@asynccontextmanager
async def lifespan(_app: FastAPI):
    settings = get_settings()
    db_kind = "sqlite" if settings.normalized_database_url.startswith("sqlite") else "postgresql"
    logger.info("Starting FrostLink API | DEMO_MODE=%s | DB=%s", settings.demo_mode, db_kind)

    Base.metadata.create_all(bind=engine)
    if settings.demo_mode:
        db = SessionLocal()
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

    # Serve local dev uploads when Cloudinary is not configured in DEMO_MODE
    if settings.demo_mode:
        upload_path = Path(settings.local_upload_dir)
        upload_path.mkdir(parents=True, exist_ok=True)
        app.mount("/uploads", StaticFiles(directory=str(upload_path)), name="uploads")

    @app.get("/health", tags=["Health"])
    def health_check():
        db_kind = "sqlite" if settings.normalized_database_url.startswith("sqlite") else "postgresql"
        return {
            "status": "healthy",
            "service": "FrostLink API",
            "version": "2.0.0",
            "demo_mode": settings.demo_mode,
            "database_backend": db_kind,
            "ai_provider": "google-gemini" if settings.gemini_api_key else "demo-local",
            "storage_provider": "cloudinary" if settings.cloudinary_cloud_name else "local",
        }

    return app


app = create_app()
