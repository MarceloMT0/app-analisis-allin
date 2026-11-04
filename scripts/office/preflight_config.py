"""Load the candidate settings with the existing configuration, without printing secrets."""

import argparse
import importlib.util
import json
from pathlib import Path
from urllib.parse import urlsplit


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", type=Path, required=True)
    parser.add_argument("--package", type=Path, required=True)
    args = parser.parse_args()
    spec = importlib.util.spec_from_file_location(
        "candidate_config", args.package / "application/apps/api/src/allin_api/config.py"
    )
    try:
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        settings = module.Settings(_env_file=args.root / "shared/config/server.env")
        if settings.app_env != "office" or not settings.allin_auth_enabled:
            raise ValueError("office authentication required")
        network = json.loads((args.root / "shared/config/network.json").read_text("utf-8-sig"))
        configured = urlsplit(settings.allin_public_origin)
        declared = urlsplit(network["origin"])

        def identity(value):
            return (
                value.scheme,
                value.hostname,
                value.port or (443 if value.scheme == "https" else 80),
            )

        if identity(configured) != identity(declared):
            raise ValueError("origin mismatch")
    except Exception:
        raise SystemExit(
            "La configuracion existente no es compatible con el candidato. "
            "Revisar modo de acceso, cookie, excepcion HTTP y network.json localmente. "
            "No se imprimen valores privados y no se detuvieron servicios."
        ) from None
    print(json.dumps({"candidate_configuration": "pass", "transport": configured.scheme}))


if __name__ == "__main__":
    main()
