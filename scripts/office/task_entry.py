"""The scheduled backup resolves its tools from the active release."""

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
        "powershell.exe",
        "-NoProfile",
        "-ExecutionPolicy",
        "Bypass",
        "-File",
        str(release / "tools/Respaldar.ps1"),
        "-Root",
        str(args.root),
    ],
    creationflags=subprocess.CREATE_NO_WINDOW,
)
raise SystemExit(result.returncode)
