"""Application settings for MakkalVoice backend."""
from pathlib import Path
from pydantic_settings import BaseSettings, SettingsConfigDict

BASE_DIR = Path(__file__).resolve().parent.parent.parent.parent


class Settings(BaseSettings):
    APP_NAME: str = "MakkalVoice"
    APP_ENV: str = "development"
    SECRET_KEY: str = "makkalvoice-ccmc-dev-secret-change-in-production-2026"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 60
    REFRESH_TOKEN_EXPIRE_DAYS: int = 7

    DATABASE_URL: str = "postgresql+psycopg2://postgres:postgres@localhost:5432/makkalvoice"
    FRONTEND_ORIGIN: str = "http://localhost:5173"
    UPLOAD_DIR: str = str(BASE_DIR / "backend" / "uploads")
    DATA_DIR: str = str(BASE_DIR / "data")
    COOKIE_SECURE: bool = False

    model_config = SettingsConfigDict(
        env_file=str(BASE_DIR / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )


settings = Settings()
