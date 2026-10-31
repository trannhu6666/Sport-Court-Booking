from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    database_url: str = "mysql+pymysql://booking:change-me@localhost:3306/soa_court_booking_db?charset=utf8mb4"
    jwt_secret: str = ""
    court_service_url: str = ""
    internal_service_token: str = ""
    jwt_role_claim: str = "role"
    jwt_email_claim: str = "email"
    smtp_host: str = ""
    smtp_port: int = 587
    smtp_username: str = ""
    smtp_app_password: str = ""
    smtp_from: str = ""
    smtp_starttls: bool = True
    # Resolve the service-local .env independently of the process working directory.
    model_config = SettingsConfigDict(
        env_file=Path(__file__).resolve().parents[1] / ".env",
        env_prefix="BOOKING_",
        extra="ignore",
    )


@lru_cache
def get_settings() -> Settings:
    return Settings()
