"""One local supervisor for API/static web and the separate calculation worker."""

import json
import os
import subprocess
import sys
from contextlib import ExitStack
from pathlib import Path
from threading import Event

ROOT = Path(__file__).resolve().parents[1]
RUNTIME = ROOT / "data" / "local" / "runtime"


def _stop_processes(children):
    for child in children:
        if child.poll() is None:
            child.terminate()
    for child in children:
        try:
            child.wait(timeout=10)
        except subprocess.TimeoutExpired:
            child.kill()
            child.wait(timeout=5)


def main() -> None:
    RUNTIME.mkdir(parents=True, exist_ok=True)
    stop_file = RUNTIME / "stop.request"
    marker = RUNTIME / "supervisor.json"
    stop_file.unlink(missing_ok=True)
    commands = [
        [
            sys.executable,
            "-m",
            "uvicorn",
            "--no-access-log",
            "allin_api.main:app",
            "--host",
            "127.0.0.1",
            "--port",
            "8002",
        ],
        [sys.executable, "-m", "allin_worker.main", "work"],
    ]
    children: list[subprocess.Popen] = []
    with ExitStack() as logs:
        try:
            for name, command in zip(("api", "worker"), commands, strict=True):
                log = logs.enter_context((RUNTIME / f"{name}.log").open("a", encoding="utf-8"))
                children.append(subprocess.Popen(command, cwd=ROOT, stdout=log, stderr=log))
            marker.write_text(json.dumps({"pid": os.getpid()}), encoding="utf-8")
            wait = Event()
            while not stop_file.exists():
                if any(child.poll() is not None for child in children):
                    raise RuntimeError("Un servicio se detuvo. Revisa data/local/runtime/*.log.")
                wait.wait(1)
        except KeyboardInterrupt:
            pass
        finally:
            _stop_processes(children)
            stop_file.unlink(missing_ok=True)
            marker.unlink(missing_ok=True)


if __name__ == "__main__":
    main()
