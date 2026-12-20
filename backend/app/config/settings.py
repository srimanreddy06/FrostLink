"""Application configuration loaded from environment variables."""

from functools import lru_cache
from typing import List
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Central configuration for FrostLink supporting DEMO_MODE and AWS mode."""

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

    # Security & tokens
    jwt_secret_key: str = "frostlink-dev-secret-change-in-production-min-32-chars"
    jwt_algorithm: str = "HS256"
    jwt_expiry_minutes: int = 720
    qr_token_secret: str = "frostlink-qr-hmac-secret-change-in-production"
    qr_token_ttl_hours: int = 48

    # Storage & DB
    database_url: str = "sqlite:///./frostlink_demo.db"
    local_upload_dir: str = "./uploads"

    # Rate limiting
    rate_limit_per_minute: int = 180

    # Weather integration
    open_meteo_base_url: str = "https://api.open-meteo.com/v1/forecast"
    weather_request_timeout_seconds: float = 6.0

    # AWS configuration (used when DEMO_MODE=false)
    aws_region: str = "us-east-1"
    dynamodb_table_prefix: str = "frostlink-prod"
    s3_evidence_bucket: str = "frostlink-delivery-evidence"
    s3_donation_bucket: str = "frostlink-donation-images"
    cognito_user_pool_id: str = ""
    cognito_app_client_id: str = ""
    bedrock_model_id: str = "anthropic.claude-3-haiku-20240307-v1:0"
    sns_alert_topic_arn: str = ""

    @property
    def cors_origin_list(self) -> List[str]:
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()
