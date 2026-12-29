from pathlib import Path
from typing import Literal

from pydantic_settings import BaseSettings, SettingsConfigDict

from src import PROJECT_ROOT


class Settings(BaseSettings):
    model_config = SettingsConfigDict(extra="ignore")

    DATABASE_URL: str
    READ_DATABASE_URL: str
    DATABASE_POOL_SIZE: int = 5
    DATABASE_MAX_OVERFLOW: int = 10
    DATABASE_POOL_TIMEOUT: int = 30
    DATABASE_POOL_RECYCLE: int = 1800
    DATABASE_ECHO: bool = False

    QUEUE_URL: str = ""

    STORAGE_EMULATOR_HOST: str = ""

    LOG_LEVEL: str = "INFO"
    LOG_FORMAT: Literal["text", "json"] = "text"

    ENVIRONMENT: str = "local"
    OTEL_SERVICE_NAME: str = "project-template"
    OTEL_EXPORTER_OTLP_ENDPOINT: str = ""


def create_settings(env_file: str | Path | None = None):
    if env_file is not None and not Path(env_file).is_absolute():
        env_file = PROJECT_ROOT / env_file
        return Settings(_env_file=env_file, _env_file_encoding="utf-8")
    return Settings()
