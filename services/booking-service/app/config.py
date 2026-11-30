from functools import lru_cache
from pathlib import Path

from typing import Literal

from pydantic import AliasChoices, Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    database_url: str = Field(
        default="mysql+pymysql://booking:change-me@localhost:3306/soa_court_booking_db?charset=utf8mb4",
        validation_alias=AliasChoices("BOOKING_DATABASE_URL", "DATABASE_URL"),
    )
    jwt_secret: str = Field(
        default="",
        validation_alias="JWT_SECRET_KEY",
    )
    jwt_algorithm: Literal["HS256"] = Field(
        default="HS256",
        validation_alias="JWT_ALGORITHM",
    )
    jwt_issuer: str = Field(
        default="sport-court-auth",
        validation_alias="AUTH_JWT_ISSUER",
    )
    court_service_url: str = Field(
        default="",
        validation_alias=AliasChoices("BOOKING_COURT_SERVICE_URL", "COURT_SERVICE_URL"),
    )
    payment_service_url: str = Field(
        default="",
        validation_alias=AliasChoices("BOOKING_PAYMENT_SERVICE_URL", "PAYMENT_SERVICE_URL"),
    )
    auth_service_url: str = Field(
        default="",
        validation_alias=AliasChoices("BOOKING_AUTH_SERVICE_URL", "AUTH_SERVICE_URL"),
    )
    internal_service_token: str = Field(
        default="",
        validation_alias="INTERNAL_TOKEN",
    )
    jwt_role_claim: str = "role"
    jwt_email_claim: str = "email"
    smtp_host: str = ""
    smtp_port: int = 587
    smtp_username: str = ""
    smtp_app_password: str = ""
    smtp_from: str = ""
    smtp_starttls: bool = True
    demo_checkin_mode: bool = False
    # Resolve the service-local .env independently of the process working directory.
    model_config = SettingsConfigDict(
        env_file=Path(__file__).resolve().parents[1] / ".env",
        env_prefix="BOOKING_",
        extra="ignore",
        populate_by_name=True,
    )


@lru_cache
def get_settings() -> Settings:
    return Settings()
