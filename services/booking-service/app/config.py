from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    database_url: str = "mysql+pymysql://booking:change-me@localhost:3306/soa_court_booking_db?charset=utf8mb4"
    model_config = SettingsConfigDict(env_file=".env", env_prefix="BOOKING_", extra="ignore")


@lru_cache
def get_settings() -> Settings:
    return Settings()
