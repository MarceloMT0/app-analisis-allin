import os
from functools import lru_cache
from pathlib import Path
from urllib.parse import urlsplit
from uuid import UUID

from pydantic import model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


def _valid_office_origin(origin):
    if (
        not origin.hostname
        or origin.username is not None
        or origin.password is not None
        or origin.path not in ("", "/")
        or origin.query
        or origin.fragment
    ):
        return False
    try:
        return origin.port != 0
    except ValueError:
        return False


def _office_transport_allowed(scheme, secure_cookie, allow_http):
    if scheme == "https":
        return secure_cookie
    return scheme == "http" and allow_http and not secure_cookie


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    app_env: str = "analisis-base"
    database_url: str = "postgresql+psycopg://allin:change-me@127.0.0.1:5434/allin_analisis"
    allin_source_batch_root: Path = Path("data/local/sources/batches")
    allin_local_user_id: UUID = UUID("00000000-0000-0000-0000-000000000001")
    allin_local_user_name: str = "Administrador local"
    allin_auth_enabled: bool = False
    allin_public_origin: str = "https://localhost:8443"
    allin_cookie_secure: bool = True
    allin_allow_office_http: bool = False
    allin_session_hours: int = 12
    allin_web_root: Path | None = None
    allin_shared_root: Path = Path("data/local/office")
    allin_version: str = "development"

    @model_validator(mode="after")
    def office_security(self):
        if self.app_env != "office":
            return self
        origin = urlsplit(self.allin_public_origin)
        if not self.allin_auth_enabled or not _valid_office_origin(origin):
            raise ValueError("Oficina requiere autenticacion y un origen valido sin ruta.")
        if not _office_transport_allowed(
            origin.scheme, self.allin_cookie_secure, self.allin_allow_office_http
        ):
            raise ValueError(
                "Oficina requiere HTTPS y cookie segura; HTTP requiere una excepcion explicita."
            )
        return self


@lru_cache
def get_settings() -> Settings:
    return Settings(_env_file=os.environ.get("ALLIN_CONFIG_FILE", ".env"))
