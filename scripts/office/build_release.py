"""Build an offline Windows candidate from saved files, including uncommitted code."""

import argparse
import hashlib
import json
import re
import shutil
import subprocess
import urllib.request
from datetime import UTC, datetime
from pathlib import Path
from tempfile import NamedTemporaryFile

ROOT = Path(__file__).resolve().parents[2]
CACHE = ROOT / "data/local/office-install"
VENDORS = {
    "postgresql.zip": (
        "17.11-1",
        "https://get.enterprisedb.com/postgresql/postgresql-17.11-1-windows-x64-binaries.zip",
    ),
    "caddy.zip": (
        "2.11.7",
        "https://github.com/caddyserver/caddy/releases/download/"
        "v2.11.7/caddy_2.11.7_windows_amd64.zip",
    ),
    "WinSW-x64.exe": (
        "2.12.0",
        "https://github.com/winsw/winsw/releases/download/v2.12.0/WinSW-x64.exe",
    ),
    "WinSW-LICENSE.txt": (
        "2.12.0",
        "https://raw.githubusercontent.com/winsw/winsw/v2.12.0/LICENSE.txt",
    ),
    "uv-LICENSE-MIT.txt": (
        "MIT",
        "https://raw.githubusercontent.com/astral-sh/uv/main/LICENSE-MIT",
    ),
    "uv-LICENSE-APACHE.txt": (
        "Apache-2.0",
        "https://raw.githubusercontent.com/astral-sh/uv/main/LICENSE-APACHE",
    ),
}


def digest(path):
    with Path(path).open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def run(*args, **kwargs):
    subprocess.run(args, cwd=ROOT, check=True, **kwargs)


def _download_atomic(url, target):
    pending = None
    try:
        with (
            urllib.request.urlopen(url, timeout=120) as source,
            NamedTemporaryFile(
                prefix=target.name + ".", suffix=".pending", dir=target.parent, delete=False
            ) as stream,
        ):
            pending = Path(stream.name)
            shutil.copyfileobj(source, stream, 1024**2)
        pending.replace(target)
    finally:
        if pending is not None:
            pending.unlink(missing_ok=True)


def _verify_caddy(archive, sums):
    expected = next(
        (
            line.split()[0]
            for line in sums.read_text(encoding="utf-8").splitlines()
            if line.endswith("caddy_2.11.7_windows_amd64.zip")
        ),
        None,
    )
    if expected is None:
        raise ValueError("Falta la huella publicada de Caddy.")
    with archive.open("rb") as stream:
        actual = hashlib.file_digest(
            stream, "sha512" if len(expected) == 128 else "sha256"
        ).hexdigest()
    if actual != expected:
        raise ValueError("La huella publicada de Caddy no coincide.")


def download():
    cache = CACHE / "vendors"
    cache.mkdir(parents=True, exist_ok=True)
    for name, (_, url) in VENDORS.items():
        target = cache / name
        if not target.exists():
            print(f"Descargando {name}", flush=True)
            _download_atomic(url, target)
    checksums_url = (
        "https://github.com/caddyserver/caddy/releases/download/v2.11.7/caddy_2.11.7_checksums.txt"
    )
    sums = cache / "caddy-checksums.txt"
    if not sums.exists():
        _download_atomic(checksums_url, sums)
    _verify_caddy(cache / "caddy.zip", sums)
    provenance = {
        name: {"version": version, "url": url, "sha256": digest(cache / name)}
        for name, (version, url) in VENDORS.items()
    }
    (cache / "provenance.json").write_text(json.dumps(provenance, indent=2), "utf-8")
    return cache


def _validated_release(version, validation_report):
    from alembic.config import Config
    from alembic.script import ScriptDirectory

    if not re.fullmatch(r"[0-9]+\.[0-9]+\.[0-9]+(?:-[a-zA-Z0-9.-]+)?", version):
        raise ValueError("Version invalida.")
    validation = json.loads(validation_report.read_text("utf-8"))
    if validation.get("version") != version or validation.get("status") != "pass_local":
        raise ValueError("Falta un informe local aprobado para esta version.")
    policy = json.loads((ROOT / "scripts/office/release-policy.json").read_text("utf-8"))
    if (
        ScriptDirectory.from_config(Config(str(ROOT / "alembic.ini"))).get_current_head()
        != policy["schema"]
    ):
        raise ValueError("Actualizar la politica de compatibilidad antes de empaquetar.")
    return validation, policy


def _stage_application(destination, version):
    app = destination / "application"
    # Explicit allowlist avoids the private, ignored materials beside the source tree.
    for name in ("apps/api/src", "apps/worker/src", "packages", "migrations"):
        shutil.copytree(
            ROOT / name,
            app / name,
            ignore=shutil.ignore_patterns(
                "__pycache__",
                "*.pyc",
                "dist",
                "*.egg-info",
                ".env",
                ".env.*",
                "*.xlsx",
                "*.xlsm",
                "*.xlsb",
                "*.xls",
                "*.zip",
                "*.log",
                "*.dump",
            ),
        )
    shutil.copy2(ROOT / "alembic.ini", app / "alembic.ini")
    (app / "scripts").mkdir()
    shutil.copy2(
        ROOT / "scripts/adapt_component_frequencies.py",
        app / "scripts/adapt_component_frequencies.py",
    )
    shutil.copytree(ROOT / "apps/web/dist", app / "web")
    shutil.copytree(
        ROOT / "scripts/office",
        destination / "tools",
        ignore=shutil.ignore_patterns("__pycache__", "*.pyc", "build_release.py", "probe_*.py"),
    )
    if (ROOT / "docs/deployment").exists():
        shutil.copytree(ROOT / "docs/deployment", destination / "manual")
    update_manual = destination / "manual" / f"ACTUALIZAR-{version}.md"
    if update_manual.exists():
        shutil.copy2(update_manual, destination / "LEEME-ACTUALIZACION.md")
        prompt = (
            "\n".join(
                line[2:]
                for line in update_manual.read_text("utf-8").splitlines()
                if line.startswith("> ")
            )
            + "\n"
        )
        (destination / "PROMPT-PARA-EL-AGENTE.txt").write_text(prompt, "utf-8")
    return app


def _stage_runtime(destination, vendors):
    runtime = destination / "runtime"
    runtime.mkdir()
    for name in (*VENDORS, "provenance.json"):
        shutil.copy2(vendors / name, runtime / name)
    python = next((CACHE / "vendor-python").glob("cpython-3.12.14-windows-x86_64-none"))
    shutil.copytree(python, runtime / "python")
    shutil.copy2(shutil.which("uv"), runtime / "uv.exe")
    return python


def _stage_wheels(destination):
    wheels = CACHE / "wheels"
    wheels.mkdir(exist_ok=True)
    run("uv", "build", "--all-packages", "--wheel", "--out-dir", str(wheels))
    requirements = CACHE / "requirements.txt"
    with requirements.open("w", encoding="utf-8") as stream:
        run(
            "uv",
            "export",
            "--frozen",
            "--no-dev",
            "--no-editable",
            "--no-emit-workspace",
            "--format",
            "requirements-txt",
            stdout=stream,
        )
    run(
        "uvx",
        "--from",
        "pip==25.3",
        "pip",
        "download",
        "--only-binary=:all:",
        "--dest",
        str(wheels),
        "-r",
        str(requirements),
    )
    shutil.copytree(wheels, destination / "wheelhouse")
    shutil.copy2(requirements, destination / "requirements.txt")


def _file_hashes(folder):
    return {
        path.relative_to(folder).as_posix(): digest(path)
        for path in sorted(folder.rglob("*"))
        if path.is_file()
    }


def _write_manifest(destination, app, python, version, validation, policy):
    # Record every real saved implementation file.
    source_files = _file_hashes(app)
    code_hash = hashlib.sha256(json.dumps(source_files, sort_keys=True).encode()).hexdigest()
    files = _file_hashes(destination)
    manifest = {
        "format": 1,
        "version": version,
        "built_at": datetime.now(UTC).isoformat(),
        "code_sha256": code_hash,
        "files": files,
        "python": "3.12.14",
        "postgresql": "17.11",
        "caddy": "2.11.7",
        "winsw": "2.12.0",
        "uv": subprocess.check_output(["uv", "--version"], text=True).strip(),
        "python_build": (python / "BUILD").read_text().strip(),
        "python_runtime_source": "https://github.com/astral-sh/python-build-standalone",
        "initial_schema": "0030_excepciones_frecuencia",
        "schema": policy["schema"],
        "compatible_from": policy["compatible_from"],
        "code_rollback_schemas": policy["code_rollback_schemas"],
        "status": "candidate",
        "office_acceptance": "pending",
        "validation": validation,
    }
    (destination / "release.json").write_text(json.dumps(manifest, indent=2), "utf-8")


def build(version: str, validation_report: Path, *, archive: bool = True):
    validation, policy = _validated_release(version, validation_report)
    vendors = download()
    destination = CACHE / "packages" / f"appAllin-Oficina-{version}-win-x64"
    if destination.exists():
        raise ValueError("El destino ya existe: usa otra version o elimina solo ese candidato.")
    destination.mkdir(parents=True)
    app = _stage_application(destination, version)
    python = _stage_runtime(destination, vendors)
    _stage_wheels(destination)
    _write_manifest(destination, app, python, version, validation, policy)
    if archive:
        zipped = shutil.make_archive(str(destination), "zip", destination)
        Path(zipped + ".sha256").write_text(digest(zipped), "ascii")
        print(zipped)
    else:
        print(destination)
    return destination


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--version", default="1.0.0")
    parser.add_argument("--download-only", action="store_true")
    parser.add_argument("--validation-report", type=Path)
    parser.add_argument("--directory-only", action="store_true")
    args = parser.parse_args()
    if args.download_only:
        download()
    else:
        if args.validation_report is None:
            parser.error("--validation-report es obligatorio para empaquetar.")
        build(args.version, args.validation_report, archive=not args.directory_only)
