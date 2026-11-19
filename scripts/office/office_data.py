"""Consistent data bundles, streaming authenticated encryption and empty-DB recovery."""

import argparse
import base64
import ctypes
import hashlib
import json
import os
import shutil
import struct
import subprocess
import tempfile
import zipfile
from ctypes import wintypes
from datetime import UTC, datetime
from pathlib import Path

from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from sqlalchemy import create_engine, inspect, select, text
from sqlalchemy.engine import make_url

CHUNK = 1024**2


def digest(path):
    with Path(path).open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def protect(value: bytes, decrypt=False) -> bytes:
    class Blob(ctypes.Structure):
        _fields_ = [("size", wintypes.DWORD), ("data", ctypes.POINTER(ctypes.c_char))]

    buffer = ctypes.create_string_buffer(value)
    source = Blob(len(value), ctypes.cast(buffer, ctypes.POINTER(ctypes.c_char)))
    target = Blob()
    crypto = ctypes.windll.crypt32
    if decrypt:
        result = crypto.CryptUnprotectData(
            ctypes.byref(source), None, None, None, None, 0, ctypes.byref(target)
        )
    else:
        result = crypto.CryptProtectData(
            ctypes.byref(source), "appAllin backup", None, None, None, 4, ctypes.byref(target)
        )
    if not result:
        raise ctypes.WinError()
    try:
        return ctypes.string_at(target.data, target.size)
    finally:
        ctypes.windll.kernel32.LocalFree(target.data)


def encrypt(source: Path, destination: Path, key: bytes):
    nonce = os.urandom(8)
    header = b"AIB1" + nonce
    cipher = AESGCM(key)
    counter, total = 0, 0
    with source.open("rb") as incoming, destination.open("xb") as outgoing:
        outgoing.write(header)
        while block := incoming.read(CHUNK):
            index = struct.pack(">I", counter)
            sealed = cipher.encrypt(nonce + index, block, header + index)
            outgoing.write(struct.pack(">I", len(sealed)))
            outgoing.write(sealed)
            counter += 1
            total += len(block)
        outgoing.write(struct.pack(">I", 0))
        index = struct.pack(">I", counter)
        outgoing.write(
            cipher.encrypt(nonce + index, b"", header + b"END" + index + struct.pack(">Q", total))
        )


def decrypt(source: Path, destination: Path, key: bytes):
    cipher = AESGCM(key)
    with source.open("rb") as incoming, destination.open("xb") as outgoing:
        header = incoming.read(12)
        if len(header) != 12 or header[:4] != b"AIB1":
            raise ValueError("Formato de respaldo no valido.")
        counter, total = 0, 0
        while True:
            raw_size = incoming.read(4)
            if len(raw_size) != 4:
                raise ValueError("Respaldo truncado.")
            size = struct.unpack(">I", raw_size)[0]
            index = struct.pack(">I", counter)
            if size == 0:
                cipher.decrypt(
                    header[4:] + index,
                    incoming.read(16),
                    header + b"END" + index + struct.pack(">Q", total),
                )
                if incoming.read(1):
                    raise ValueError("Datos inesperados al final del respaldo.")
                break
            if not 16 <= size <= CHUNK + 16:
                raise ValueError("Bloque de respaldo no valido.")
            block = cipher.decrypt(header[4:] + index, incoming.read(size), header + index)
            outgoing.write(block)
            counter += 1
            total += len(block)


def pg_environment(url):
    url = make_url(url)
    return {
        **os.environ,
        "PGHOST": str(url.host),
        "PGPORT": str(url.port or 5432),
        "PGDATABASE": url.database,
        "PGUSER": url.username,
        "PGPASSWORD": url.password or "",
        "PGCONNECT_TIMEOUT": "10",
    }


def pg_run(bin_dir, command, url, *args):
    # A daemon can inherit pipe handles on Windows. Files do not keep communicate() open.
    with tempfile.TemporaryFile() as output, tempfile.TemporaryFile() as errors:
        result = subprocess.run(
            [str(Path(bin_dir) / f"{command}.exe"), *map(str, args)],
            env=pg_environment(url),
            stdout=output,
            stderr=errors,
        )
        if result.returncode:
            raise RuntimeError(f"{command} no termino correctamente (codigo {result.returncode}).")
        output.seek(0)
        return output.read()


def safe_extract(archive: Path, destination: Path):
    with zipfile.ZipFile(archive) as source:
        for item in source.infolist():
            target = (destination / item.filename).resolve()
            if not target.is_relative_to(destination.resolve()) or item.filename.startswith(
                ("/", "\\")
            ):
                raise ValueError("Archivo con ruta no permitida.")
            if (item.external_attr >> 16) & 0o170000 == 0o120000:
                raise ValueError("Enlaces no permitidos.")
        source.extractall(destination)


def verify_bundle(folder):
    manifest = json.loads((folder / "data-manifest.json").read_text("utf-8"))
    for name, expected in manifest["files"].items():
        target = (folder / name).resolve()
        if not target.is_relative_to(folder.resolve()) or target.is_symlink():
            raise ValueError("Ruta de respaldo no permitida.")
        if digest(target) != expected:
            raise ValueError(f"Huella no valida: {name}")
    return manifest


def export_data(url, bin_dir, destination: Path, shared: Path | None = None):
    from allin_imports import load_and_verify_batch_manifest
    from allin_imports.upload import job_directory
    from allin_persistence import ExcelImportJob, ImportBatch

    if destination.exists():
        raise ValueError("El paquete privado ya existe.")
    engine = create_engine(url)
    try:
        with tempfile.TemporaryDirectory(prefix="allin-data-", dir=destination.parent) as temporary:
            folder = Path(temporary)
            with engine.connect().execution_options(isolation_level="REPEATABLE READ") as db:
                db.execute(text("SET TRANSACTION READ ONLY"))
                # Same persistent worker lock used by every calculation/publication.
                db.execute(text("SET LOCAL lock_timeout = '30s'"))
                db.execute(text("SELECT pg_advisory_xact_lock(856710321)"))
                busy = db.scalar(
                    text(
                        "SELECT count(*) FROM excel_import_jobs WHERE status IN "
                        "('validating','importing')"
                    )
                )
                busy += db.scalar(
                    text("SELECT count(*) FROM recalculation_jobs WHERE status='running'")
                )
                if busy:
                    raise ValueError("Hay trabajos activos. Espera y vuelve a intentar.")
                snapshot = db.scalar(text("SELECT pg_export_snapshot()"))
                tables = inspect(db).get_table_names()
                counts = {
                    name: db.scalar(text('SELECT count(*) FROM "' + name.replace('"', '""') + '"'))
                    for name in tables
                }
                schema = db.scalar(text("SELECT version_num FROM alembic_version"))
                database_bytes = db.scalar(text("SELECT pg_database_size(current_database())"))
                sources = []
                for row in db.execute(
                    select(ImportBatch.id, ImportBatch.batch_key, ImportBatch.source_path)
                ):
                    batch = Path(row.source_path)
                    load_and_verify_batch_manifest(batch)
                    relative = "sources/" + row.batch_key
                    target = (folder / relative).resolve()
                    if target.parent != (folder / "sources").resolve():
                        raise ValueError("Identificador de lote no permitido.")
                    shutil.copytree(batch, target)
                    load_and_verify_batch_manifest(target)
                    sources.append(
                        {"id": str(row.id), "batch_key": row.batch_key, "path": relative}
                    )
                from allin_api.config import get_settings

                source_root = get_settings().allin_source_batch_root
                pending_sources = []
                for job_id in db.scalars(select(ExcelImportJob.id)):
                    pending = job_directory(source_root, job_id)
                    if pending.exists() and not (folder / "sources" / pending.name).exists():
                        shutil.copytree(pending, folder / "sources" / pending.name)
                        pending_sources.append(pending.name)
                if "source_captures" in tables:
                    from allin_persistence.office_models import SourceCapture

                    for identity, packet_path, packet_manifest in db.execute(
                        select(
                            SourceCapture.identity,
                            SourceCapture.packet_path,
                            SourceCapture.manifest,
                        )
                    ):
                        from allin_imports.captures import CaptureManifest

                        validated = CaptureManifest.model_validate(packet_manifest)
                        if validated.identity != identity:
                            raise ValueError("Identidad de captura incoherente.")
                        original = Path(packet_path) / packet_manifest["file_name"]
                        if digest(original) != packet_manifest["sha256"]:
                            raise ValueError(
                                "Una captura referenciada fue alterada; respaldo detenido."
                            )
                        packet_copy = folder / "shared/bridge/inbox" / identity
                        packet_copy.mkdir(parents=True)
                        shutil.copyfile(original, packet_copy / validated.file_name)
                        if digest(packet_copy / validated.file_name) != validated.sha256:
                            raise ValueError("La captura cambio al respaldarla.")
                        (packet_copy / "capture.json").write_text(
                            validated.model_dump_json(indent=2), "utf-8"
                        )
                pg_run(
                    bin_dir,
                    "pg_dump",
                    url,
                    "--format=custom",
                    "--no-owner",
                    "--no-acl",
                    "--snapshot",
                    snapshot,
                    "--file",
                    folder / "database.dump",
                )
            if shared:
                for name in ("config", "bridge", "pki"):
                    if (shared / name).exists():
                        shutil.copytree(shared / name, folder / "shared" / name, dirs_exist_ok=True)
            manifest = {
                "format": 1,
                "created_at": datetime.now(UTC).isoformat(),
                "schema": schema,
                "database_bytes": database_bytes,
                "counts": counts,
                "sources": sources,
                "pending_sources": pending_sources,
                "files": {
                    p.relative_to(folder).as_posix(): digest(p)
                    for p in folder.rglob("*")
                    if p.is_file()
                },
            }
            (folder / "data-manifest.json").write_text(json.dumps(manifest, indent=2), "utf-8")
            verify_bundle(folder)
            pg_run(bin_dir, "pg_restore", url, "--list", folder / "database.dump")
            with zipfile.ZipFile(
                destination, "x", compression=zipfile.ZIP_STORED, allowZip64=True
            ) as archive:
                for path in folder.rglob("*"):
                    if path.is_file():
                        archive.write(path, path.relative_to(folder).as_posix())
            destination.with_suffix(destination.suffix + ".sha256").write_text(
                digest(destination), "ascii"
            )
            return manifest
    finally:
        engine.dispose()


def restore_data(url, bin_dir, archive: Path, source_root: Path, work_root: Path):
    engine = create_engine(url)
    try:
        with engine.connect() as db:
            if inspect(db).get_table_names():
                raise ValueError("La restauracion inicial requiere una base vacia.")
        with tempfile.TemporaryDirectory(prefix="allin-restore-", dir=work_root) as temporary:
            folder = Path(temporary)
            safe_extract(archive, folder)
            manifest = verify_bundle(folder)
            pg_run(
                bin_dir,
                "pg_restore",
                url,
                "--exit-on-error",
                "--single-transaction",
                "--no-owner",
                "--no-acl",
                "--dbname",
                make_url(url).database,
                folder / "database.dump",
            )
            source_root.mkdir(parents=True, exist_ok=True)
            with engine.begin() as db:
                for name, count in manifest["counts"].items():
                    if (
                        db.scalar(text('SELECT count(*) FROM "' + name.replace('"', '""') + '"'))
                        != count
                    ):
                        raise ValueError("Conteos de restauracion distintos.")
                for source in manifest["sources"]:
                    target = (source_root / source["batch_key"]).resolve()
                    origin = (folder / source["path"]).resolve()
                    if target.parent != source_root.resolve() or not origin.is_relative_to(folder):
                        raise ValueError("Ruta de fuente no permitida.")
                    if target.exists():
                        raise ValueError("El destino de fuentes no esta vacio.")
                    shutil.copytree(origin, target)
                    db.execute(
                        text("UPDATE import_batches SET source_path=:path WHERE id=:id"),
                        {"path": str(target.resolve()), "id": source["id"]},
                    )
                for name in manifest.get("pending_sources", []):
                    target = (source_root / name).resolve()
                    if target.parent != source_root.resolve() or target.exists():
                        raise ValueError("Carpeta de trabajo no permitida.")
                    shutil.copytree(folder / "sources" / name, target)
                if (folder / "shared/bridge").exists():
                    target_bridge = work_root / "bridge"
                    if any(path.is_file() for path in target_bridge.rglob("*")):
                        raise ValueError("La bandeja de recuperacion no esta vacia.")
                    shutil.copytree(folder / "shared/bridge", target_bridge, dirs_exist_ok=True)
                    from allin_persistence.office_models import SourceCapture

                    for capture_id, identity in db.execute(
                        select(SourceCapture.id, SourceCapture.identity)
                    ):
                        packet = (target_bridge / "inbox" / identity).resolve()
                        if packet.parent != (target_bridge / "inbox").resolve():
                            raise ValueError("Identidad de captura no permitida.")
                        db.execute(
                            text("UPDATE source_captures SET packet_path=:path WHERE id=:id"),
                            {"path": str(packet), "id": capture_id},
                        )
                    bridge_config = target_bridge / "config.json"
                    if bridge_config.exists():
                        values = json.loads(bridge_config.read_text("utf-8-sig"))
                        values["shared_root"] = str(target_bridge.resolve())
                        bridge_config.write_text(json.dumps(values, indent=2), "utf-8")
                for name, destination_name in (("pki", "pki"), ("config", "recovery-config")):
                    origin = folder / "shared" / name
                    if origin.exists():
                        destination = work_root / destination_name
                        if any(path.is_file() for path in destination.rglob("*")):
                            raise ValueError("El destino privado de recuperacion no esta vacio.")
                        shutil.copytree(origin, destination, dirs_exist_ok=True)
            return manifest
    finally:
        engine.dispose()


def backup(root: Path, bin_dir: Path, url: str, reason="daily"):
    shared = root / "shared"
    target = shared / "backups"
    target.mkdir(parents=True, exist_ok=True)
    config = json.loads((shared / "config/backup.json").read_text("utf-8-sig"))
    key = protect((shared / "config/backup-key.dpapi").read_bytes(), decrypt=True)
    label = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ") + "-" + reason
    plain, sealed = target / (label + ".zip"), target / (label + ".aibenc")
    try:
        manifest = export_data(url, bin_dir, plain, shared)
        encrypt(plain, sealed, key)
        check = target / (label + ".verify.zip")
        try:
            decrypt(sealed, check, key)
            if digest(plain) != digest(check):
                raise ValueError("El respaldo cifrado no se pudo verificar.")
        finally:
            check.unlink(missing_ok=True)
        external = Path(config["onedrive_restricted_folder"])
        if not external.is_dir():
            raise ValueError(
                "Carpeta corporativa de respaldo no disponible; copia local conservada."
            )
        pending = external / (sealed.name + ".pending")
        shutil.copyfile(sealed, pending)
        if digest(pending) != digest(sealed):
            raise ValueError("Copia externa incompleta; copia local conservada.")
        pending.replace(external / sealed.name)
        report = {
            "local": "encrypted_verified",
            "external": "copied_sync_unconfirmed",
            "sha256": digest(sealed),
            "schema": manifest["schema"],
            "name": sealed.name,
        }
        (target / "last-backup.json").write_text(json.dumps(report, indent=2), "utf-8")
        # Prune backup artifacts only, after an independently verified new copy exists.
        for directory, keep in ((target, 7), (external, 30)):
            for path in sorted(directory.glob("*-daily.aibenc"), reverse=True)[keep:]:
                path.unlink()
            for path in sorted(directory.glob("*-preupdate.aibenc"), reverse=True)[3:]:
                path.unlink()
        return report
    finally:
        plain.unlink(missing_ok=True)


def main():
    from allin_api.config import get_settings

    parser = argparse.ArgumentParser()
    parser.add_argument(
        "command", choices=["export", "restore", "backup", "key-init", "key-import", "decrypt"]
    )
    parser.add_argument("--file", type=Path)
    parser.add_argument("--pg-bin", type=Path, required=True)
    parser.add_argument("--root", type=Path, default=Path(r"C:\AppAllin"))
    parser.add_argument("--recovery-file", type=Path)
    parser.add_argument("--reason", choices=["daily", "preupdate"], default="daily")
    args = parser.parse_args()
    settings = get_settings()
    if args.command == "key-import":
        key = base64.urlsafe_b64decode(args.recovery_file.read_bytes().strip())
        if len(key) != 32:
            raise ValueError("Clave de recuperacion invalida.")
        target = args.root / "shared/config/backup-key.dpapi"
        with target.open("xb") as stream:
            stream.write(protect(key))
    elif args.command == "key-init":
        backup_config = json.loads((args.root / "shared/config/backup.json").read_text("utf-8-sig"))
        external = Path(backup_config["onedrive_restricted_folder"]).resolve()
        if not args.recovery_file or args.recovery_file.resolve().is_relative_to(
            args.root.resolve()
        ):
            raise ValueError(
                "Guarda la clave de recuperacion fuera de la instalacion y de OneDrive."
            )
        target = args.root / "shared/config/backup-key.dpapi"
        if args.recovery_file.resolve().is_relative_to(external):
            raise ValueError("La clave de recuperacion no puede estar junto al respaldo externo.")
        if target.exists() or args.recovery_file.exists():
            raise ValueError("La clave o el archivo de recuperacion ya existe.")
        key = AESGCM.generate_key(bit_length=256)
        with args.recovery_file.open("xb") as stream:
            stream.write(base64.urlsafe_b64encode(key))
        with target.open("xb") as stream:
            stream.write(protect(key))
    elif args.command == "decrypt":
        key = base64.urlsafe_b64decode(args.recovery_file.read_bytes().strip())
        recovered = args.file.with_suffix(".recovered.zip")
        decrypt(args.file, recovered, key)
        recovered.with_suffix(recovered.suffix + ".sha256").write_text(digest(recovered), "ascii")
    elif args.command == "export":
        export_data(settings.database_url, args.pg_bin, args.file)
    elif args.command == "restore":
        restore_data(
            settings.database_url,
            args.pg_bin,
            args.file,
            settings.allin_source_batch_root,
            args.root / "shared",
        )
    else:
        print(json.dumps(backup(args.root, args.pg_bin, settings.database_url, args.reason)))


if __name__ == "__main__":
    main()
