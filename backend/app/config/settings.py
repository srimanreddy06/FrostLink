"""Application configuration loaded from environment variables (PostgreSQL / SQLite, Gemini, Cloudinary, Vercel)."""

from functools import lru_cache
import os
import re
from typing import List
from pydantic_settings import BaseSettings, SettingsConfigDict


def clean_database_url(raw_url: str) -> str:
    """Sanitize pasted database URLs (strip quotes, 'psql ' prefix, 'DATABASE_URL=' prefix) and normalize driver."""
    url = (raw_url or "").strip()
    if not url:
        return ""

    # Strip accidental KEY=VALUE paste
    if url.startswith("DATABASE_URL="):
        url = url[len("DATABASE_URL=") :].strip()

    # Strip accidental Neon CLI snippet prefix: psql 'postgresql://...'
    if re.match(r"^psql\s+", url, flags=re.IGNORECASE):
        url = re.sub(r"^psql\s+", "", url, flags=re.IGNORECASE).strip()

    # Strip matching surrounding single or double quotes
    while len(url) >= 2 and ((url[0] == "'" and url[-1] == "'") or (url[0] == '"' and url[-1] == '"')):
        url = url[1:-1].strip()

    if url.startswith("postgres://"):
        url = "postgresql+psycopg://" + url[len("postgres://") :]
    elif url.startswith("postgresql://") and "+psycopg" not in url:
        url = "postgresql+psycopg://" + url[len("postgresql://") :]

    return url


def redact_database_url(url: str) -> str:
    """Mask user/password credentials in database URLs before logging."""
    if not url:
        return "<empty>"
    return re.sub(r"://([^:@/]+):([^@/]+)@", r"://***:***@", url)


class Settings(BaseSettings):
    """Central configuration for FrostLink supporting SQLite local dev and Neon PostgreSQL on Vercel."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    demo_mode: bool = True
    app_env: str = "development"
    app_name: str = "FrostLink"
    api_prefix: str = "/api/v1"
    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173"

    # Database (SQLite locally, Neon PostgreSQL in production)
    database_url: str = "sqlite:///./frostlink_demo.db"

    # JWT Authentication (Access + Refresh + Password Reset)
    jwt_secret_key: str = "frostlink-dev-access-secret-change-in-production-32chars"
    jwt_refresh_secret_key: str = "frostlink-dev-refresh-secret-change-in-production-32chars"
    jwt_algorithm: str = "HS256"
    jwt_access_expiry_minutes: int = 60
    jwt_refresh_expiry_days: int = 14
    password_reset_expiry_minutes: int = 30

    # QR Delivery Verification
    qr_token_secret: str = "frostlink-qr-hmac-secret-change-in-production"
    qr_token_ttl_hours: int = 48

    # Rate Limiting
    rate_limit_per_minute: int = 180

    # Open-Meteo Weather API (no API key required)
    open_meteo_base_url: str = "https://api.open-meteo.com/v1/forecast"
    weather_request_timeout_seconds: float = 6.0

    # Google Gemini AI Configuration
    gemini_api_key: str = ""
    gemini_model: str = "gemini-3.5-flash-lite"

    # Cloudinary Image Storage Configuration
    cloudinary_cloud_name: str = ""
    cloudinary_api_key: str = ""
    cloudinary_api_secret: str = ""
    local_upload_dir: str = "./uploads"

    # Background Scheduler & Vercel Cron
    scheduler_enabled: bool = True
    scheduler_interval_minutes: int = 60
    scheduler_secret: str = ""
    cron_secret: str = ""

    @property
    def is_vercel(self) -> bool:
        return os.environ.get("VERCEL") == "1" or bool(os.environ.get("VERCEL_ENV"))

    @property
    def cors_origin_list(self) -> List[str]:
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]

    @property
    def normalized_database_url(self) -> str:
        cleaned = clean_database_url(self.database_url)
        if not cleaned and not self.is_vercel:
            return "sqlite:///./frostlink_demo.db"
        return cleaned


@lru_cache
def get_settings() -> Settings:
    return Settings()
