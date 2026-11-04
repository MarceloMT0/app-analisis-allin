import os
from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


class WorkerSettings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    database_url: str
    app_env: str = "analisis-base"
    allin_source_batch_root: Path = Path("data/local/sources/batches")
    allin_shared_root: Path = Path("data/local/office")
    allin_ingestion_enabled: bool = False


@lru_cache
def get_worker_settings() -> WorkerSettings:
    return WorkerSettings(_env_file=os.environ.get("ALLIN_CONFIG_FILE", ".env"))
