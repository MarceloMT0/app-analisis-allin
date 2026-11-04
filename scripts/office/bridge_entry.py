import argparse
import json
import subprocess
from pathlib import Path

parser = argparse.ArgumentParser()
parser.add_argument("--root", type=Path, default=Path(r"C:\AppAllin"))
args = parser.parse_args()
version = json.loads((args.root / "active.json").read_text("utf-8"))["version"]
release = (args.root / "releases" / version).resolve()
if release.parent != (args.root / "releases").resolve():
    raise ValueError("Version no valida.")
result = subprocess.run(
    [
        str(release / "venv/Scripts/python.exe"),
        "-m",
        "allin_worker.capture_bridge",
        str(args.root / "shared/bridge/config.json"),
    ],
    creationflags=subprocess.CREATE_NO_WINDOW,
)
raise SystemExit(result.returncode)
