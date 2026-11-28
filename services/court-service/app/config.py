from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    SERVICE_NAME: str = "Court Service"
    DATABASE_URL: str = "mysql+pymysql://root:rootpassword@court-db:3306/soa_court_db"

    JWT_SECRET_KEY: str = "super-secret-jwt-key-change-in-production"
    JWT_ALGORITHM: str = "HS256"
    AUTH_JWT_ISSUER: str = "sport-court-auth"

    INTERNAL_TOKEN: str = "shared-internal-service-token-2026"
    BOOKING_SERVICE_URL: str = "http://booking-service:8003"

    UPLOAD_DIR: str = "/app/uploads"
    MAX_UPLOAD_SIZE: int = 20 * 1024 * 1024

    CLOUDINARY_CLOUD_NAME: str = ""
    CLOUDINARY_API_KEY: str = ""
    CLOUDINARY_API_SECRET: str = ""

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")


settings = Settings()