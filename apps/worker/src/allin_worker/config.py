from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


class WorkerSettings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    database_url: str
    allin_source_batch_root: Path = Path("data/local/sources/batches")


@lru_cache
def get_worker_settings() -> WorkerSettings:
    return WorkerSettings()
