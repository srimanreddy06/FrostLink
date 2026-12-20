"""Store factory yielding SQLAlchemyStore backed by PostgreSQL (prod) or SQLite (local dev)."""

from typing import Generator
from fastapi import HTTPException, status

from app.config import database as db_mod
from app.repositories.base import FrostLinkStore
from app.repositories.sqlalchemy_store import SQLAlchemyStore


def create_store() -> FrostLinkStore:
    if db_mod.SessionLocal is None:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=db_mod.db_init_error or "Database connection is not configured.",
        )
    return SQLAlchemyStore(db_mod.SessionLocal())


def get_store() -> Generator[FrostLinkStore, None, None]:
    store = create_store()
    try:
        yield store
    finally:
        store.close()
