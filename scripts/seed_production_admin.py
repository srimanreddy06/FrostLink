"""Seed an initial production Administrator account in PostgreSQL from environment variables."""

import os
import sys
from pathlib import Path
import uuid

BACKEND_DIR = Path(__file__).resolve().parent.parent / "backend"
sys.path.insert(0, str(BACKEND_DIR))

from app.config.database import Base, SessionLocal, engine  # noqa: E402
from app.middleware.security import hash_password  # noqa: E402
from app.models.entities import SystemSetting, User  # noqa: E402


def main() -> None:
    email = os.environ.get("ADMIN_EMAIL", "").strip().lower()
    password = os.environ.get("ADMIN_PASSWORD", "").strip()
    full_name = os.environ.get("ADMIN_FULL_NAME", "FrostLink Administrator").strip()

    if not email or len(password) < 8:
        raise SystemExit("Provide ADMIN_EMAIL and ADMIN_PASSWORD (min 8 chars) environment variables.")

    Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    try:
        existing = db.query(User).filter(User.email == email).first()
        if existing:
            print(f"Admin account {email} already exists.")
            return

        db.add(
            User(
                user_id=f"USR-{uuid.uuid4().hex[:8].upper()}",
                email=email,
                full_name=full_name,
                password_hash=hash_password(password),
                role="admin",
                is_active=True,
                is_verified=True,
                is_demo=False,
            )
        )
        if not db.query(SystemSetting).filter(SystemSetting.key == "emergency_mode").first():
            db.add(SystemSetting(key="emergency_mode", value={"enabled": False, "reason": "Normal operations"}))
        db.commit()
        print(f"Created production administrator account: {email}")
    finally:
        db.close()


if __name__ == "__main__":
    main()
