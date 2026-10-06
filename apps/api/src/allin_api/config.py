from functools import lru_cache
from pathlib import Path
from uuid import UUID

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    app_env: str = "analisis-base"
    database_url: str = "postgresql+psycopg://allin:change-me@127.0.0.1:5434/allin_analisis"
    allin_source_batch_root: Path = Path("data/local/sources/batches")
    allin_local_user_id: UUID = UUID("00000000-0000-0000-0000-000000000001")
    allin_local_user_name: str = "Administrador local"


@lru_cache
def get_settings() -> Settings:
    return Settings()
