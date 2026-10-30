from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    database_url: str = "mysql+pymysql://payment:change-me@localhost:3306/soa_court_payment_db?charset=utf8mb4"
    model_config = SettingsConfigDict(env_file=".env", env_prefix="PAYMENT_", extra="ignore")


@lru_cache
def get_settings() -> Settings:
    return Settings()
