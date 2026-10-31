from functools import lru_cache
from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    database_url: str = "mysql+pymysql://payment:change-me@localhost:3306/soa_court_payment_db?charset=utf8mb4"
    jwt_secret: str = ""
    booking_service_url: str = ""
    internal_service_token: str = ""
    jwt_role_claim: str = "role"
    vnpay_tmn_code: str = Field(default="", validation_alias="VNPAY_TMN_CODE")
    vnpay_hash_secret: str = Field(default="", validation_alias="VNPAY_HASH_SECRET")
    vnpay_payment_url: str = Field(default="https://sandbox.vnpayment.vn/paymentv2/vpcpay.html", validation_alias="VNPAY_PAYMENT_URL")
    vnpay_return_url: str = Field(default="", validation_alias="VNPAY_RETURN_URL")
    vnpay_ipn_url: str = Field(default="", validation_alias="VNPAY_IPN_URL")
    vnpay_frontend_return_url: str = Field(default="", validation_alias="VNPAY_FRONTEND_RETURN_URL")
    # Resolve the service-local .env from this file, not the process working directory.
    model_config = SettingsConfigDict(
        env_file=Path(__file__).resolve().parents[1] / ".env",
        env_prefix="PAYMENT_",
        extra="ignore",
    )


@lru_cache
def get_settings() -> Settings:
    return Settings()
