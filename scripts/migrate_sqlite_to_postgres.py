"""Migrate existing records from a local SQLite database to a target PostgreSQL database (Neon)."""

import os
import sys
from pathlib import Path
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

BACKEND_DIR = Path(__file__).resolve().parent.parent / "backend"
sys.path.insert(0, str(BACKEND_DIR))

from app.config.database import Base  # noqa: E402
from app.models.entities import (  # noqa: E402
    AIRecommendation,
    Allocation,
    AuditLog,
    Complaint,
    Delivery,
    Donation,
    Inventory,
    Notification,
    Organisation,
    PasswordResetToken,
    QRVerificationToken,
    RefreshToken,
    ReliefRequest,
    ResourceTransfer,
    ScheduledJobLock,
    SystemSetting,
    User,
    Volunteer,
    WeatherSnapshot,
)


ORDERED_MODELS = [
    Organisation,
    User,
    RefreshToken,
    PasswordResetToken,
    Volunteer,
    Donation,
    Inventory,
    ReliefRequest,
    Allocation,
    ResourceTransfer,
    Delivery,
    QRVerificationToken,
    WeatherSnapshot,
    Notification,
    AIRecommendation,
    AuditLog,
    SystemSetting,
    Complaint,
    ScheduledJobLock,
]


def normalize_url(url: str) -> str:
    url = url.strip()
    if url.startswith("postgres://"):
        return "postgresql+psycopg://" + url[len("postgres://") :]
    if url.startswith("postgresql://") and "+psycopg" not in url:
        return "postgresql+psycopg://" + url[len("postgresql://") :]
    return url


def migrate(source_sqlite_url: str, target_postgres_url: str) -> None:
    src_engine = create_engine(source_sqlite_url, connect_args={"check_same_thread": False})
    tgt_engine = create_engine(normalize_url(target_postgres_url), pool_pre_ping=True)

    Base.metadata.create_all(bind=tgt_engine)
    SrcSession = sessionmaker(bind=src_engine)
    TgtSession = sessionmaker(bind=tgt_engine)

    src = SrcSession()
    tgt = TgtSession()
    try:
        for model in ORDERED_MODELS:
            rows = src.query(model).all()
            if not rows:
                continue
            pk_cols = [c.name for c in model.__table__.primary_key.columns]
            inserted = 0
            for row in rows:
                pk_filter = {c: getattr(row, c) for c in pk_cols}
                if tgt.query(model).filter_by(**pk_filter).first():
                    continue
                data = {col.name: getattr(row, col.name) for col in model.__table__.columns}
                tgt.add(model(**data))
                inserted += 1
            tgt.commit()
            print(f"{model.__tablename__}: migrated {inserted} new row(s) (source total: {len(rows)})")
    finally:
        src.close()
        tgt.close()


if __name__ == "__main__":
    src_url = os.environ.get("SOURCE_SQLITE_URL", f"sqlite:///{BACKEND_DIR / 'frostlink_demo.db'}")
    tgt_url = os.environ.get("TARGET_DATABASE_URL") or os.environ.get("DATABASE_URL")
    if not tgt_url or tgt_url.startswith("sqlite"):
        raise SystemExit("Set TARGET_DATABASE_URL (or DATABASE_URL) to your PostgreSQL connection string.")
    migrate(src_url, tgt_url)
