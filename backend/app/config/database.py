"""Database engine and session management supporting SQLite (dev) and PostgreSQL (Neon production)."""

from typing import Optional
from fastapi import HTTPException, status
from sqlalchemy import create_engine, event
from sqlalchemy.orm import declarative_base, sessionmaker

from app.config.logging_config import logger
from app.config.settings import get_settings, redact_database_url

Base = declarative_base()

engine = None
SessionLocal = None
db_init_error: Optional[str] = None


def init_database_engine() -> None:
    """Initialize SQLAlchemy engine safely without crashing serverless module import."""
    global engine, SessionLocal, db_init_error
    settings = get_settings()
    db_url = settings.normalized_database_url
    db_init_error = None

    if not db_url:
        engine = None
        SessionLocal = None
        db_init_error = "DATABASE_URL is not configured."
        logger.error("Database initialization skipped: %s", db_init_error)
        return

    if settings.is_vercel and db_url.startswith("sqlite"):
        engine = None
        SessionLocal = None
        db_init_error = "SQLite cannot be used in Vercel serverless production; configure Neon DATABASE_URL."
        logger.error("Database configuration error: %s", db_init_error)
        return

    connect_args = {"check_same_thread": False} if db_url.startswith("sqlite") else {}
    try:
        eng = create_engine(
            db_url,
            connect_args=connect_args,
            pool_pre_ping=True,
            future=True,
        )
        if db_url.startswith("sqlite"):
            @event.listens_for(eng, "connect")
            def _set_sqlite_pragma(dbapi_connection, _connection_record):
                cursor = dbapi_connection.cursor()
                cursor.execute("PRAGMA foreign_keys=ON;")
                cursor.execute("PRAGMA journal_mode=WAL;")
                cursor.close()

        engine = eng
        SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine, future=True)
        logger.info("Database engine initialized for %s", redact_database_url(db_url))
    except Exception as exc:
        engine = None
        SessionLocal = None
        db_init_error = f"Invalid DATABASE_URL ({type(exc).__name__})."
        logger.error("Failed to initialize database engine (%s): %s", redact_database_url(db_url), type(exc).__name__)


init_database_engine()


def get_db():
    """FastAPI dependency yielding a scoped SQLAlchemy session."""
    if SessionLocal is None:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=db_init_error or "Database connection is not initialized.",
        )
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
