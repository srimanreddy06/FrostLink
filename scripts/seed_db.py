"""Standalone database seed script for FrostLink Demo Mode."""

import sys
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parent.parent / "backend"
sys.path.insert(0, str(BACKEND_DIR))

from app.config.database import Base, SessionLocal, engine
from app.services.seed_service import seed_demo_data


def main():
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    try:
        seed_demo_data(db, force_reset=True)
        print("FrostLink demo database seeded successfully with Area A, B, and C scenario.")
    finally:
        db.close()


if __name__ == "__main__":
    main()
