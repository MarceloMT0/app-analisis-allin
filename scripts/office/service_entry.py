"""Stable Windows service entry: resolve the selected release at each restart."""

import argparse
import json
import os
import subprocess
from pathlib import Path


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("kind", choices=["api", "worker"])
    parser.add_argument("--root", type=Path, default=Path(r"C:\AppAllin"))
    args = parser.parse_args()
    active = json.loads((args.root / "active.json").read_text("utf-8"))["version"]
    release = (args.root / "releases" / active).resolve()
    if release.parent != (args.root / "releases").resolve():
        raise ValueError("Seleccion de version no valida.")
    os.environ["ALLIN_CONFIG_FILE"] = str(args.root / "shared/config/server.env")
    os.environ["ALLIN_WEB_ROOT"] = str(release / "application/web")
    os.environ["ALLIN_VERSION"] = active
    os.chdir(release / "application")
    python = release / "venv/Scripts/python.exe"
    if args.kind == "api":
        config = json.loads((args.root / "shared/config/network.json").read_text("utf-8"))
        command = [
            str(python),
            "-m",
            "uvicorn",
            "allin_api.main:app",
            "--host",
            "127.0.0.1",
            "--port",
            str(config["api_port"]),
            "--no-access-log",
            "--no-proxy-headers",
        ]
    else:
        command = [str(python), "-m", "allin_worker.main", "work"]
    # Keep a stable parent for WinSW on Windows, where exec creates another PID.
    child = subprocess.Popen(command)
    try:
        return_code = child.wait()
    except KeyboardInterrupt:
        child.terminate()
        return_code = child.wait(timeout=180)
    raise SystemExit(return_code)


if __name__ == "__main__":
    main()
