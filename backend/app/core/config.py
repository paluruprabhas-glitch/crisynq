from functools import lru_cache
from pathlib import Path
from typing import List
from pydantic_settings import BaseSettings, SettingsConfigDict


ROOT_DIR = Path(__file__).resolve().parents[3]
BACKEND_DIR = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=[str(ROOT_DIR / ".env"), str(BACKEND_DIR / ".env")],
        env_file_encoding="utf-8",
        extra="ignore",
    )

    APP_NAME: str = "CRISYNQ"
    APP_ENV: str = "development"
    DEBUG: bool = False
    SECRET_KEY: str = "crisynq-dev-secret-change-in-production-64-chars-minimum-key-9981"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 480
    ALLOWED_ORIGINS: str = "http://localhost:5173,http://127.0.0.1:5173"

    DATABASE_URL: str = ""
    SUPABASE_URL: str = ""
    SUPABASE_ANON_KEY: str = ""
    SUPABASE_SERVICE_ROLE_KEY: str = ""

    GEMINI_API_KEY: str = ""
    GEMINI_MODEL: str = "gemini-2.5-flash"
    AGENT_TIMEOUT_SECONDS: int = 25
    AGENT_MAX_RETRIES: int = 2

    WEATHER_API_KEY: str = ""
    WEATHER_PROVIDER: str = "open_meteo"
    OSRM_BASE_URL: str = "https://router.project-osrm.org"

    SMTP_HOST: str = ""
    SMTP_PORT: int = 587
    SMTP_USER: str = ""
    SMTP_PASSWORD: str = ""
    SMTP_FROM_EMAIL: str = "alerts@crisynq.local"
    EMAIL_NOTIFICATIONS_ENABLED: bool = False

    RATE_LIMIT_PER_MINUTE: int = 180

    @property
    def effective_database_url(self) -> str:
        if self.DATABASE_URL.strip():
            return self.DATABASE_URL.strip()
        db_path = BACKEND_DIR / "crisynq_local.db"
        return f"sqlite:///{db_path.as_posix()}"

    @property
    def cors_origins(self) -> List[str]:
        return [o.strip() for o in self.ALLOWED_ORIGINS.split(",") if o.strip()]

    @property
    def is_postgres(self) -> bool:
        return self.effective_database_url.startswith("postgresql")


@lru_cache
def get_settings() -> Settings:
    return Settings()
