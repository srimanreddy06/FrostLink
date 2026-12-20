"""Store factory yielding SQLAlchemyStore backed by PostgreSQL (prod) or SQLite (local dev)."""

from typing import Generator

from app.config.database import SessionLocal
from app.repositories.base import FrostLinkStore
from app.repositories.sqlalchemy_store import SQLAlchemyStore


def create_store() -> FrostLinkStore:
    return SQLAlchemyStore(SessionLocal())


def get_store() -> Generator[FrostLinkStore, None, None]:
    store = create_store()
    try:
        yield store
    finally:
        store.close()
