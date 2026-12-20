"""Application configuration loaded from environment variables (PostgreSQL / SQLite, Gemini, Cloudinary)."""

from functools import lru_cache
from typing import List
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Central configuration for FrostLink supporting SQLite local dev and PostgreSQL production."""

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
    gemini_model: str = "gemini-2.5-flash"

    # Cloudinary Image Storage Configuration
    cloudinary_cloud_name: str = ""
    cloudinary_api_key: str = ""
    cloudinary_api_secret: str = ""
    local_upload_dir: str = "./uploads"

    # Background Scheduler (APScheduler local / persistent lock in production)
    scheduler_enabled: bool = True
    scheduler_interval_minutes: int = 60
    scheduler_secret: str = ""

    @property
    def cors_origin_list(self) -> List[str]:
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]

    @property
    def normalized_database_url(self) -> str:
        url = self.database_url.strip()
        if url.startswith("postgres://"):
            return "postgresql+psycopg://" + url[len("postgres://") :]
        if url.startswith("postgresql://") and "+psycopg" not in url:
            return "postgresql+psycopg://" + url[len("postgresql://") :]
        return url


@lru_cache
def get_settings() -> Settings:
    return Settings()
