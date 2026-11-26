import json
import runpy
import shutil
import subprocess
import sys
from contextlib import nullcontext
from pathlib import Path
from types import SimpleNamespace

import pytest
from alembic import context
from alembic.config import Config
from allin_api.config import Settings
from pydantic import ValidationError


@pytest.mark.parametrize(
    ("origin", "secure", "allow_http", "authenticated", "valid"),
    [
        ("https://office:8443", True, False, True, True),
        ("http://office", False, True, True, True),
        ("http://office", False, False, True, False),
        ("http://office", True, True, True, False),
        ("https://office:8443", False, True, True, False),
        ("http://office", False, True, False, False),
        ("https://office:8443", True, False, False, False),
        ("http://office/app", False, True, True, False),
        ("http://user@office", False, True, True, False),
        ("https:///", True, False, True, False),
        ("https://user:sample@office", True, False, True, False),
        ("http://office?redirect=other", False, True, True, False),
        ("http://office#part", False, True, True, False),
        ("https://office:abc", True, False, True, False),
        ("https://office:65536", True, False, True, False),
        ("https://office:0", True, False, True, False),
    ],
)
def test_office_http_requires_explicit_exception_and_keeps_authentication(
    origin, secure, allow_http, authenticated, valid
):
    values = {
        "app_env": "office",
        "allin_auth_enabled": authenticated,
        "allin_public_origin": origin,
        "allin_cookie_secure": secure,
        "allin_allow_office_http": allow_http,
    }
    if valid:
        assert Settings(_env_file=None, **values).allin_auth_enabled
    else:
        with pytest.raises(ValidationError):
            Settings(_env_file=None, **values)


def test_local_environment_keeps_its_own_access_configuration():
    local = Settings(
        _env_file=None,
        app_env="analisis-base",
        allin_auth_enabled=False,
        allin_public_origin="http://localhost",
        allin_cookie_secure=False,
        allin_allow_office_http=False,
    )
    assert local.app_env == "analisis-base"
    assert local.allin_auth_enabled is False


def test_alembic_preserves_percent_encoded_connection_url(monkeypatch):
    import allin_api.config

    url = "postgresql+psycopg://sample:p%25ss%40word@127.0.0.1:65432/example"
    config = Config()
    seen = {}
    monkeypatch.setattr(context, "config", config, raising=False)
    monkeypatch.setattr(context, "is_offline_mode", lambda: True)
    monkeypatch.setattr(context, "configure", lambda **kwargs: seen.update(kwargs))
    monkeypatch.setattr(context, "begin_transaction", nullcontext)
    monkeypatch.setattr(context, "run_migrations", lambda: None)
    monkeypatch.setattr(allin_api.config, "get_settings", lambda: SimpleNamespace(database_url=url))
    runpy.run_path("migrations/env.py")
    assert seen["url"] == url
    assert config.get_section(config.config_ini_section)["sqlalchemy.url"] == url


@pytest.mark.parametrize(
    "allow_http,network_origin,success,app_env",
    [
        (True, "http://OFFICE:80", True, "office"),
        (False, "http://office", False, "office"),
        (True, "https://office:8443", False, "office"),
        (True, "http://office", False, "analisis-base"),
    ],
)
def test_candidate_preflight_checks_existing_configuration_without_exposing_secrets(
    tmp_path, allow_http, network_origin, success, app_env
):
    candidate = tmp_path / "package/application/apps/api/src/allin_api"
    candidate.mkdir(parents=True)
    shutil.copy2("apps/api/src/allin_api/config.py", candidate / "config.py")
    config = tmp_path / "server/shared/config"
    config.mkdir(parents=True)
    secret = "private_never_print_42"
    (config / "server.env").write_text(
        f"APP_ENV={app_env}\nALLIN_AUTH_ENABLED=true\nALLIN_COOKIE_SECURE=false\n"
        "ALLIN_PUBLIC_ORIGIN=http://office\n"
        f"ALLIN_ALLOW_OFFICE_HTTP={str(allow_http).lower()}\n"
        f"DATABASE_URL=postgresql+psycopg://sample:{secret}@127.0.0.1/example\n",
        "utf-8",
    )
    (config / "network.json").write_text(json.dumps({"origin": network_origin}), "utf-8")
    completed = subprocess.run(
        [
            sys.executable,
            str(Path("scripts/office/preflight_config.py").resolve()),
            "--root",
            str(tmp_path / "server"),
            "--package",
            str(tmp_path / "package"),
        ],
        capture_output=True,
        text=True,
    )
    assert (completed.returncode == 0) == success
    assert secret not in completed.stdout + completed.stderr
    assert "Traceback" not in completed.stderr
