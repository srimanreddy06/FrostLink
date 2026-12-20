"""Authentication, refresh tokens, password reset, and profile endpoints (pure JWT)."""

from datetime import datetime, timedelta, timezone
import secrets
from typing import Any, Dict, List
import uuid
from fastapi import APIRouter, Depends, File, HTTPException, Request, UploadFile, status

from app.config.settings import get_settings
from app.integrations.cloudinary_storage import save_uploaded_media
from app.middleware.security import (
    create_access_token,
    decode_refresh_token,
    get_current_user,
    hash_password,
    hash_token,
    issue_refresh_token,
    verify_password,
)
from app.repositories.base import FrostLinkStore
from app.repositories.factory import get_store
from app.schemas.schemas import (
    AuthResponse,
    LoginRequest,
    PasswordResetConfirm,
    PasswordResetRequest,
    RefreshTokenRequest,
    RegisterRequest,
    UserProfile,
)
from app.services.audit_service import create_notification, record_audit_log
from app.services.seed_service import DEMO_ACCOUNTS

router = APIRouter(prefix="/auth", tags=["Authentication"])


def _to_profile(user: Dict[str, Any], store: FrostLinkStore) -> UserProfile:
    org_name = None
    if user.get("org_id"):
        org = store.get_organisation(user["org_id"])
        org_name = org["name"] if org else None
    return UserProfile(
        user_id=user["user_id"],
        email=user["email"],
        full_name=user["full_name"],
        role=user["role"],
        org_id=user.get("org_id"),
        org_name=org_name,
        area_code=user.get("area_code"),
        phone=user.get("phone"),
        profile_image_url=user.get("profile_image_url"),
        verification_doc_url=user.get("verification_doc_url"),
        is_active=bool(user.get("is_active", True)),
        is_verified=bool(user.get("is_verified", True)),
        is_demo=bool(user.get("is_demo", False)),
        created_at=user["created_at"],
    )


@router.post("/register", response_model=AuthResponse, status_code=status.HTTP_201_CREATED)
def register(
    payload: RegisterRequest,
    request: Request,
    store: FrostLinkStore = Depends(get_store),
):
    """Register a user; prevents self-assigning admin or verified NGO privileges."""
    if payload.role == "admin":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Self-registration as admin is not permitted.",
        )

    email = payload.email.lower()
    if store.get_user_by_email(email):
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Email is already registered.")

    settings = get_settings()
    user_id = f"USR-{uuid.uuid4().hex[:8].upper()}"
    # NGO accounts always require admin verification before exercising NGO privileges
    is_verified = payload.role in ("donor", "beneficiary", "volunteer")

    user = store.create_user(
        {
            "user_id": user_id,
            "email": email,
            "full_name": payload.full_name.strip(),
            "password_hash": hash_password(payload.password),
            "role": payload.role,
            "org_id": payload.org_id,
            "area_code": payload.area_code or "AREA-A",
            "phone": payload.phone,
            "is_active": True,
            "is_verified": is_verified,
            "is_demo": settings.demo_mode,
        }
    )

    if payload.role == "volunteer":
        store.create_volunteer(
            {
                "volunteer_id": f"VOL-{uuid.uuid4().hex[:6].upper()}",
                "user_id": user["user_id"],
                "org_id": payload.org_id,
                "area_code": payload.area_code or "AREA-C",
                "vehicle_type": "Relief Van",
                "capacity_units": 200,
                "availability_status": "available",
                "completed_deliveries": 0,
            }
        )

    if payload.role == "ngo":
        create_notification(
            store,
            role_target="admin",
            title="New NGO Registration Pending Verification",
            message=f"{user['full_name']} ({email}) requested NGO access and requires admin approval.",
            category="admin",
            severity="warning",
            related_entity_id=user["user_id"],
        )

    record_audit_log(
        store,
        actor=user,
        action="USER_REGISTERED",
        entity_type="User",
        entity_id=user["user_id"],
        details={"role": user["role"], "is_verified": is_verified},
        ip_address=request.client.host if request.client else None,
    )

    access_token = create_access_token(user)
    refresh_token = issue_refresh_token(store, user)
    return AuthResponse(access_token=access_token, refresh_token=refresh_token, user=_to_profile(user, store))


@router.post("/login", response_model=AuthResponse)
def login(
    payload: LoginRequest,
    request: Request,
    store: FrostLinkStore = Depends(get_store),
):
    """Authenticate with email and password and issue JWT access + refresh tokens."""
    email = payload.email.lower()
    user = store.get_user_by_email(email)
    if not user or not verify_password(payload.password, user["password_hash"]):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid email or password.")
    if not user.get("is_active", True):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Account is deactivated.")

    record_audit_log(
        store,
        actor=user,
        action="USER_LOGIN",
        entity_type="User",
        entity_id=user["user_id"],
        ip_address=request.client.host if request.client else None,
    )

    access_token = create_access_token(user)
    refresh_token = issue_refresh_token(store, user)
    return AuthResponse(access_token=access_token, refresh_token=refresh_token, user=_to_profile(user, store))


@router.post("/refresh", response_model=AuthResponse)
def refresh_access_token(
    payload: RefreshTokenRequest,
    store: FrostLinkStore = Depends(get_store),
):
    """Rotate refresh token and issue a new JWT access + refresh token pair."""
    claims = decode_refresh_token(payload.refresh_token)
    token_row = store.get_refresh_token_by_hash(hash_token(payload.refresh_token))
    if not token_row or token_row.get("is_revoked"):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Refresh token revoked or unknown.")

    user = store.get_user_by_id(claims["sub"])
    if not user or not user.get("is_active", True):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="User inactive or not found.")

    store.revoke_refresh_token(token_row["token_id"])
    new_access = create_access_token(user)
    new_refresh = issue_refresh_token(store, user)
    return AuthResponse(access_token=new_access, refresh_token=new_refresh, user=_to_profile(user, store))


@router.post("/logout")
def logout_user(
    payload: RefreshTokenRequest,
    current_user: Dict[str, Any] = Depends(get_current_user),
    store: FrostLinkStore = Depends(get_store),
):
    token_row = store.get_refresh_token_by_hash(hash_token(payload.refresh_token))
    if token_row and token_row["user_id"] == current_user["user_id"]:
        store.revoke_refresh_token(token_row["token_id"])
    return {"logged_out": True}


@router.post("/password-reset/request")
def request_password_reset(
    payload: PasswordResetRequest,
    store: FrostLinkStore = Depends(get_store),
):
    """Issue a time-limited single-use password reset token."""
    settings = get_settings()
    user = store.get_user_by_email(payload.email.lower())
    if not user:
        return {"message": "If an account exists for that email, a reset link has been issued."}

    raw_token = secrets.token_urlsafe(32)
    expires_at = datetime.now(timezone.utc) + timedelta(minutes=settings.password_reset_expiry_minutes)
    store.create_password_reset_token(
        {
            "token_id": str(uuid.uuid4()),
            "user_id": user["user_id"],
            "token_hash": hash_token(raw_token),
            "expires_at": expires_at.isoformat(),
            "is_used": False,
        }
    )
    record_audit_log(
        store,
        actor=user,
        action="PASSWORD_RESET_REQUESTED",
        entity_type="User",
        entity_id=user["user_id"],
    )
    resp: Dict[str, Any] = {
        "message": "If an account exists for that email, a password reset token has been generated."
    }
    if settings.demo_mode:
        resp["demo_reset_token"] = raw_token
    return resp


@router.post("/password-reset/confirm")
def confirm_password_reset(
    payload: PasswordResetConfirm,
    store: FrostLinkStore = Depends(get_store),
):
    """Verify and consume single-use reset token and update user password."""
    token_row = store.get_password_reset_token_by_hash(hash_token(payload.reset_token))
    if not token_row or token_row.get("is_used"):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid or already used reset token.")

    exp = token_row["expires_at"]
    if isinstance(exp, str):
        exp = datetime.fromisoformat(exp)
    if exp.tzinfo is None:
        exp = exp.replace(tzinfo=timezone.utc)
    if datetime.now(timezone.utc) > exp:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Password reset token has expired.")

    if not store.consume_password_reset_token_atomic(token_row["token_id"]):
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Reset token already consumed.")

    store.update_user(token_row["user_id"], {"password_hash": hash_password(payload.new_password)})
    user = store.get_user_by_id(token_row["user_id"])
    record_audit_log(
        store,
        actor=user,
        action="PASSWORD_RESET_COMPLETED",
        entity_type="User",
        entity_id=token_row["user_id"],
    )
    return {"reset": True, "message": "Password updated successfully. You may now sign in."}


@router.post("/profile/upload-image")
async def upload_profile_image(
    file: UploadFile = File(...),
    current_user: Dict[str, Any] = Depends(get_current_user),
    store: FrostLinkStore = Depends(get_store),
):
    content = await file.read()
    try:
        url = save_uploaded_media(file.filename or "avatar.jpg", content, folder="profiles", private=False)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc

    store.update_user(current_user["user_id"], {"profile_image_url": url})
    return {"profile_image_url": url}


@router.post("/ngo-verification-doc")
async def upload_ngo_verification_document(
    file: UploadFile = File(...),
    current_user: Dict[str, Any] = Depends(get_current_user),
    store: FrostLinkStore = Depends(get_store),
):
    """Upload NGO verification documents with private/authenticated storage access."""
    if current_user["role"] not in ("ngo", "admin"):
        raise HTTPException(status_code=403, detail="Only NGO accounts can submit verification documents.")
    content = await file.read()
    try:
        url = save_uploaded_media(
            file.filename or "verification.png",
            content,
            folder="ngo_docs",
            private=True,
            allow_pdf=True,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc

    store.update_user(current_user["user_id"], {"verification_doc_url": url})
    if current_user.get("org_id"):
        store.update_organisation(current_user["org_id"], {"verification_doc_url": url})
    record_audit_log(
        store,
        actor=current_user,
        action="NGO_VERIFICATION_DOC_UPLOADED",
        entity_type="User",
        entity_id=current_user["user_id"],
    )
    return {"verification_doc_url": url}


@router.get("/profile", response_model=UserProfile)
def get_profile(
    current_user: Dict[str, Any] = Depends(get_current_user),
    store: FrostLinkStore = Depends(get_store),
):
    """Return the authenticated user's profile and organisation info."""
    return _to_profile(current_user, store)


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
