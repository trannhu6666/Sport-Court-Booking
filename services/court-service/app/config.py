from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    DATABASE_URL: str = "mysql+pymysql://root:rootpassword@court-db:3306/soa_court_db"
    JWT_SECRET_KEY: str = "super-secret-jwt-key-change-in-production"
    JWT_ALGORITHM: str = "HS256"
    INTERNAL_TOKEN: str = "shared-internal-service-token-2026"
    BOOKING_SERVICE_URL: str = "http://booking-service:8003"
    UPLOAD_DIR: str = "/app/uploads"
    MAX_UPLOAD_SIZE: int = 20 * 1024 * 1024

    class Config:
        env_file = ".env"
        extra = "ignore"


settings = Settings()