from functools import lru_cache
from pathlib import Path
from typing import List

from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parents[2]
ENV_FILE_PATH = BACKEND_DIR / ".env"


class Settings(BaseSettings):
    APP_NAME: str = "AegisSight"
    APP_ENV: str = "development"
    SECRET_KEY: str = "dev-only-change-in-production-use-64-char-random-secret-key"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 30
    REFRESH_TOKEN_EXPIRE_DAYS: int = 7

    DATABASE_URL: str = "sqlite:///./data/cctv.db"
    STORAGE_ROOT: str = "./storage"
    MAX_UPLOAD_SIZE_MB: int = 25

    CORS_ORIGINS: str = "http://localhost:5173,http://127.0.0.1:5173"

    # Multi-provider AI configuration (secrets must never be returned by APIs)
    NVIDIA_API_KEY: str = ""
    NVIDIA_ENABLE_QWEN_IMAGE_EDIT: bool = True
    NVIDIA_ENABLE_FLUX_1_KONTEXT_DEV: bool = False
    NVIDIA_ENABLE_FLUX_2_KLEIN_4B: bool = True
    NVIDIA_ENABLE_FLUX_3_IMAGE_KLEIN: bool = False
    STABILITY_API_KEY: str = ""
    REPLICATE_API_TOKEN: str = ""
    AI_PROVIDER_ENABLED: bool = False
    AI_ACTIVE_PROVIDER: str = "local"
    AI_ACTIVE_MODEL: str = "local-processing"
    AI_REQUEST_TIMEOUT: int = 180
    AI_MAX_RETRIES: int = 2
    AI_MAX_UPLOAD_MB: int = 15

    ACTIVE_PROCESSING_PROVIDER: str = "local:local-processing"

    DEFAULT_ADMIN_EMAIL: str = "admin@campus-security.edu"
    DEFAULT_ADMIN_PASSWORD: str = "ChangeMe!2026"
    DEFAULT_ADMIN_NAME: str = "Campus Super Administrator"
    ALLOW_SELF_REGISTRATION: bool = False

    PROCESSING_SYNC_MODE: bool = False

    model_config = SettingsConfigDict(
        env_file=str(ENV_FILE_PATH),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    @property
    def cors_origins_list(self) -> List[str]:
        return [origin.strip() for origin in self.CORS_ORIGINS.split(",") if origin.strip()]

    @property
    def storage_path(self) -> Path:
        return Path(self.STORAGE_ROOT).resolve()

    @property
    def max_upload_bytes(self) -> int:
        return self.MAX_UPLOAD_SIZE_MB * 1024 * 1024

    @property
    def ai_max_upload_bytes(self) -> int:
        return self.AI_MAX_UPLOAD_MB * 1024 * 1024

    @field_validator("SECRET_KEY")
    @classmethod
    def check_secret_key(cls, value: str) -> str:
        if len(value) < 16:
            raise ValueError("SECRET_KEY must be at least 16 characters long.")
        return value


@lru_cache(maxsize=4)
def _load_settings_cached(_env_mtime_ns: int | None) -> Settings:
    return Settings()


def _get_env_mtime_ns() -> int | None:
    try:
        return ENV_FILE_PATH.stat().st_mtime_ns
    except OSError:
        return None


def get_settings() -> Settings:
    return _load_settings_cached(_get_env_mtime_ns())


get_settings.cache_clear = _load_settings_cached.cache_clear  # type: ignore[attr-defined]
