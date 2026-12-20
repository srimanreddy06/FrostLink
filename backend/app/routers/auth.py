"""Authentication and profile endpoints."""

from typing import List
import uuid
from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy.orm import Session

from app.config.database import get_db
from app.config.settings import get_settings
from app.middleware.security import create_access_token, get_current_user, hash_password, verify_password
from app.models.entities import Organisation, User, Volunteer
from app.schemas.schemas import AuthResponse, LoginRequest, RegisterRequest, UserProfile
from app.services.audit_service import record_audit_log
from app.services.seed_service import DEMO_ACCOUNTS

router = APIRouter(prefix="/auth", tags=["Authentication"])


def _to_profile(user: User, db: Session) -> UserProfile:
    org_name = None
    if user.org_id:
        org = db.query(Organisation).filter(Organisation.org_id == user.org_id).first()
        org_name = org.name if org else None
    return UserProfile(
        user_id=user.user_id,
        email=user.email,
        full_name=user.full_name,
        role=user.role,
        org_id=user.org_id,
        org_name=org_name,
        area_code=user.area_code,
        phone=user.phone,
        is_active=user.is_active,
        is_verified=user.is_verified,
        is_demo=user.is_demo,
        created_at=user.created_at,
    )


@router.post("/register", response_model=AuthResponse, status_code=status.HTTP_201_CREATED)
def register(payload: RegisterRequest, request: Request, db: Session = Depends(get_db)):
    """Register a new FrostLink user account."""
    if payload.role == "admin":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Self-registration as admin is not permitted.",
        )

    existing = db.query(User).filter(User.email == payload.email.lower()).first()
    if existing:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Email is already registered.")

    settings = get_settings()
    user_id = f"USR-{uuid.uuid4().hex[:8].upper()}"
    user = User(
        user_id=user_id,
        email=payload.email.lower(),
        full_name=payload.full_name.strip(),
        password_hash=hash_password(payload.password),
        role=payload.role,
        org_id=payload.org_id,
        area_code=payload.area_code or "AREA-A",
        phone=payload.phone,
        is_active=True,
        is_verified=payload.role in ("donor", "beneficiary"),
        is_demo=settings.demo_mode,
    )
    db.add(user)
    db.flush()

    if payload.role == "volunteer":
        db.add(
            Volunteer(
                volunteer_id=f"VOL-{uuid.uuid4().hex[:6].upper()}",
                user_id=user.user_id,
                org_id=payload.org_id,
                area_code=payload.area_code or "AREA-C",
                availability_status="available",
            )
        )

    record_audit_log(
        db,
        actor=user,
        action="USER_REGISTERED",
        entity_type="User",
        entity_id=user.user_id,
        details={"role": user.role},
        ip_address=request.client.host if request.client else None,
    )
    db.commit()
    db.refresh(user)

    token = create_access_token(user)
    return AuthResponse(access_token=token, user=_to_profile(user, db))


@router.post("/login", response_model=AuthResponse)
def login(payload: LoginRequest, request: Request, db: Session = Depends(get_db)):
    """Authenticate with email and password and receive a signed JWT."""
    user = db.query(User).filter(User.email == payload.email.lower()).first()
    if not user or not verify_password(payload.password, user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password.",
        )
    if not user.is_active:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Account is deactivated.")

    record_audit_log(
        db,
        actor=user,
        action="USER_LOGIN",
        entity_type="User",
        entity_id=user.user_id,
        ip_address=request.client.host if request.client else None,
    )
    db.commit()

    token = create_access_token(user)
    return AuthResponse(access_token=token, user=_to_profile(user, db))


@router.get("/profile", response_model=UserProfile)
def get_profile(current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Return the authenticated user's profile and organisation info."""
    return _to_profile(current_user, db)


@router.get("/demo-accounts")
def list_demo_accounts() -> List[dict]:
    """Expose public demo login hints only when DEMO_MODE=true."""
    settings = get_settings()
    if not settings.demo_mode:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Demo accounts unavailable in production.")
    return [
        {
            "email": acc["email"],
            "role": acc["role"],
            "full_name": acc["full_name"],
            "area_code": acc["area_code"],
        }
        for acc in DEMO_ACCOUNTS
    ]
