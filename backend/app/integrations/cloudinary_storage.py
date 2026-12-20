"""Cloudinary image storage integration with private/authenticated access and local dev fallback."""

from pathlib import Path
import uuid
import cloudinary
import cloudinary.uploader
import cloudinary.utils

from app.config.settings import get_settings

ALLOWED_IMAGE_EXTENSIONS = {".png", ".jpg", ".jpeg", ".webp"}
ALLOWED_DOC_EXTENSIONS = ALLOWED_IMAGE_EXTENSIONS | {".pdf"}
MAX_FILE_BYTES = 5 * 1024 * 1024  # 5 MB


def _cloudinary_configured() -> bool:
    s = get_settings()
    return bool(s.cloudinary_cloud_name and s.cloudinary_api_key and s.cloudinary_api_secret)


def save_uploaded_media(
    filename: str,
    content_bytes: bytes,
    *,
    folder: str = "evidence",
    private: bool = False,
    allow_pdf: bool = False,
) -> str:
    """Validate and store uploaded media in Cloudinary (prod) or local validated disk (DEMO_MODE)."""
    settings = get_settings()
    ext = Path(filename).suffix.lower()
    allowed = ALLOWED_DOC_EXTENSIONS if allow_pdf else ALLOWED_IMAGE_EXTENSIONS
    if ext not in allowed:
        raise ValueError(f"Unsupported file extension '{ext}'. Allowed: {', '.join(sorted(allowed))}.")
    if len(content_bytes) > MAX_FILE_BYTES:
        raise ValueError("Uploaded file exceeds 5 MB limit.")

    safe_id = f"{folder}_{uuid.uuid4().hex[:12]}"

    if _cloudinary_configured():
        cloudinary.config(
            cloud_name=settings.cloudinary_cloud_name,
            api_key=settings.cloudinary_api_key,
            api_secret=settings.cloudinary_api_secret,
            secure=True,
        )
        resource_type = "raw" if ext == ".pdf" else "image"
        upload_type = "authenticated" if private else "upload"
        try:
            res = cloudinary.uploader.upload(
                content_bytes,
                folder=f"frostlink/{folder}",
                public_id=safe_id,
                resource_type=resource_type,
                type=upload_type,
                overwrite=False,
            )
            if private:
                signed_url, _ = cloudinary.utils.cloudinary_url(
                    res["public_id"],
                    resource_type=resource_type,
                    type="authenticated",
                    sign_url=True,
                    secure=True,
                )
                return signed_url
            return res["secure_url"]
        except Exception as exc:
            raise RuntimeError(f"Cloudinary upload failed: {exc}") from exc

    if not settings.demo_mode:
        raise RuntimeError("Cloudinary credentials are required in production mode (DEMO_MODE=false).")

    upload_dir = Path(settings.local_upload_dir) / folder
    upload_dir.mkdir(parents=True, exist_ok=True)
    target = upload_dir / f"{safe_id}{ext}"
    target.write_bytes(content_bytes)
    return f"/uploads/{folder}/{safe_id}{ext}"
