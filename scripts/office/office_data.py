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

import psycopg
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from psycopg import sql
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
        entry = folder / name
        target = entry.resolve()
        if not target.is_relative_to(folder.resolve()) or entry.is_symlink():
            raise ValueError("Ruta de respaldo no permitida.")
        if digest(target) != expected:
            raise ValueError(f"Huella no valida: {name}")
    return manifest


def _row_count(db, table):
    return db.scalar(text('SELECT count(*) FROM "' + table.replace('"', '""') + '"'))


def _prepare_export(db):
    db.execute(text("SET TRANSACTION READ ONLY"))
    # Same persistent worker lock used by every calculation/publication.
    db.execute(text("SET LOCAL lock_timeout = '30s'"))
    db.execute(text("SELECT pg_advisory_xact_lock(856710321)"))
    busy = db.scalar(
        text("SELECT count(*) FROM excel_import_jobs WHERE status IN ('validating','importing')")
    )
    busy += db.scalar(text("SELECT count(*) FROM recalculation_jobs WHERE status='running'"))
    if busy:
        raise ValueError("Hay trabajos activos. Espera y vuelve a intentar.")
    snapshot = db.scalar(text("SELECT pg_export_snapshot()"))
    tables = inspect(db).get_table_names()
    counts = {name: _row_count(db, name) for name in tables}
    schema = db.scalar(text("SELECT version_num FROM alembic_version"))
    database_bytes = db.scalar(text("SELECT pg_database_size(current_database())"))
    return snapshot, tables, {"schema": schema, "database_bytes": database_bytes, "counts": counts}


def _copy_import_sources(db, folder):
    from allin_imports import load_and_verify_batch_manifest
    from allin_imports.upload import job_directory
    from allin_persistence import ExcelImportJob, ImportBatch

    sources = []
    for row in db.execute(select(ImportBatch.id, ImportBatch.batch_key, ImportBatch.source_path)):
        batch = Path(row.source_path)
        load_and_verify_batch_manifest(batch)
        relative = "sources/" + row.batch_key
        target = (folder / relative).resolve()
        if target.parent != (folder / "sources").resolve():
            raise ValueError("Identificador de lote no permitido.")
        shutil.copytree(batch, target)
        load_and_verify_batch_manifest(target)
        sources.append({"id": str(row.id), "batch_key": row.batch_key, "path": relative})
    from allin_api.config import get_settings

    source_root = get_settings().allin_source_batch_root
    pending_sources = []
    for job_id in db.scalars(select(ExcelImportJob.id)):
        pending = job_directory(source_root, job_id)
        if pending.exists() and not (folder / "sources" / pending.name).exists():
            shutil.copytree(pending, folder / "sources" / pending.name)
            pending_sources.append(pending.name)
    return sources, pending_sources


def _copy_capture_packets(db, folder):
    from allin_imports.captures import CaptureManifest
    from allin_imports.upload import job_directory
    from allin_persistence.office_models import SourceCapture

    manual = {}
    for capture_id, identity, packet_path, packet_manifest, job_id in db.execute(
        select(
            SourceCapture.id,
            SourceCapture.identity,
            SourceCapture.packet_path,
            SourceCapture.manifest,
            SourceCapture.job_id,
        )
    ):
        evidence = packet_manifest.get("evidence") or {}
        if (
            job_id is not None
            and "source" not in packet_manifest
            and packet_manifest.get("file_name") == "stock.xlsx"
            and evidence.get("timestamp_basis") == "operator_declared"
        ):
            original = Path(packet_path) / "stock.xlsx"
            packet = job_directory(folder / "sources", job_id)
            packet.mkdir(parents=True, exist_ok=True)
            destination = packet / original.name
            _verify_capture_file(original, packet_manifest["sha256"])
            if not destination.exists():
                shutil.copyfile(original, destination)
            _verify_capture_file(destination, packet_manifest["sha256"])
            manual[str(capture_id)] = packet.name
            continue
        validated = CaptureManifest.model_validate(packet_manifest)
        if validated.identity != identity:
            raise ValueError("Identidad de captura incoherente.")
        original = Path(packet_path) / validated.file_name
        _verify_capture_file(original, validated.sha256)
        packet_copy = folder / "shared/bridge/inbox" / identity
        packet_copy.mkdir(parents=True)
        shutil.copyfile(original, packet_copy / validated.file_name)
        _verify_capture_file(packet_copy / validated.file_name, validated.sha256)
        (packet_copy / "capture.json").write_text(validated.model_dump_json(indent=2), "utf-8")
    return manual


def _verify_capture_file(path, expected):
    if path.is_symlink() or digest(path) != expected:
        raise ValueError("Una captura referenciada fue alterada; respaldo detenido.")


def _dump_snapshot(db, url, bin_dir, folder):
    snapshot, tables, metadata = _prepare_export(db)
    sources, pending = _copy_import_sources(db, folder)
    if "source_captures" in tables:
        manual = _copy_capture_packets(db, folder)
        if manual:
            pending = list(dict.fromkeys([*pending, *manual.values()]))
            metadata["manual_stock_captures"] = manual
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
    metadata.update(sources=sources, pending_sources=pending)
    return metadata


def _write_export(url, bin_dir, folder, destination, shared, metadata):
    if shared:
        for name in ("config", "bridge", "pki"):
            if (shared / name).exists():
                shutil.copytree(shared / name, folder / "shared" / name, dirs_exist_ok=True)
    manifest = {
        "format": 1,
        "created_at": datetime.now(UTC).isoformat(),
        **metadata,
        "files": {
            p.relative_to(folder).as_posix(): digest(p) for p in folder.rglob("*") if p.is_file()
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
    destination.with_suffix(destination.suffix + ".sha256").write_text(digest(destination), "ascii")
    return manifest


def export_data(url, bin_dir, destination: Path, shared: Path | None = None):
    if destination.exists():
        raise ValueError("El paquete privado ya existe.")
    engine = create_engine(url)
    try:
        with tempfile.TemporaryDirectory(prefix="allin-data-", dir=destination.parent) as temporary:
            folder = Path(temporary)
            with engine.connect().execution_options(isolation_level="REPEATABLE READ") as db:
                metadata = _dump_snapshot(db, url, bin_dir, folder)
            return _write_export(url, bin_dir, folder, destination, shared, metadata)
    finally:
        engine.dispose()


def _validate_restored_counts(db, counts):
    for name, count in counts.items():
        if _row_count(db, name) != count:
            raise ValueError("Conteos de restauracion distintos.")


def _restore_import_sources(db, folder, manifest, source_root):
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


def _restore_bridge(db, folder, work_root, manual=None):
    if not (folder / "shared/bridge").exists():
        return
    target_bridge = work_root / "bridge"
    if any(path.is_file() for path in target_bridge.rglob("*")):
        raise ValueError("La bandeja de recuperacion no esta vacia.")
    shutil.copytree(folder / "shared/bridge", target_bridge, dirs_exist_ok=True)
    from allin_persistence.office_models import SourceCapture

    for capture_id, identity in db.execute(select(SourceCapture.id, SourceCapture.identity)):
        if manual and str(capture_id) in manual:
            continue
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


def _restore_manual_stock(db, source_root, manifest):
    restored_jobs = set(manifest.get("pending_sources", []))
    for capture_id, name in manifest.get("manual_stock_captures", {}).items():
        if name not in restored_jobs:
            raise ValueError("Falta el trabajo original de la captura manual.")
        target = (source_root / name).resolve()
        if target.parent != source_root.resolve() or not (target / "stock.xlsx").is_file():
            raise ValueError("Falta el archivo original de la captura manual.")
        db.execute(
            text("UPDATE source_captures SET packet_path=:path WHERE id=:id"),
            {"path": str(target), "id": capture_id},
        )


def _restore_private_folders(folder, work_root):
    for name, destination_name in (("pki", "pki"), ("config", "recovery-config")):
        origin = folder / "shared" / name
        if origin.exists():
            destination = work_root / destination_name
            if any(path.is_file() for path in destination.rglob("*")):
                raise ValueError("El destino privado de recuperacion no esta vacio.")
            shutil.copytree(origin, destination, dirs_exist_ok=True)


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
                _validate_restored_counts(db, manifest["counts"])
                _restore_import_sources(db, folder, manifest, source_root)
                _restore_bridge(db, folder, work_root, manifest.get("manual_stock_captures"))
                _restore_manual_stock(db, source_root, manifest)
                _restore_private_folders(folder, work_root)
            return manifest
    finally:
        engine.dispose()


def _assign_restored_objects(name, username, owner):
    # Extensions need the cluster owner. Application objects belong to its normal account.
    with psycopg.connect(dbname=name, **owner) as db:
        objects = db.execute(
            "SELECT c.relname,c.relkind FROM pg_class c "
            "JOIN pg_namespace n ON n.oid=c.relnamespace "
            "WHERE n.nspname='public' AND c.relkind IN ('r','p','S','v','m') AND NOT EXISTS "
            "(SELECT 1 FROM pg_depend d WHERE d.classid='pg_class'::regclass "
            "AND d.objid=c.oid AND d.deptype='e') "
            "ORDER BY CASE WHEN c.relkind='S' THEN 1 ELSE 0 END,c.relname"
        ).fetchall()
        for object_name, kind in objects:
            command = {"S": "SEQUENCE", "v": "VIEW", "m": "MATERIALIZED VIEW"}.get(kind, "TABLE")
            db.execute(
                sql.SQL("ALTER {} {} OWNER TO {}").format(
                    sql.SQL(command),
                    sql.Identifier("public", object_name),
                    sql.Identifier(username),
                )
            )


def restore_initial_data(url, bin_dir, archive, source_root, work_root, owner_config):
    application = make_url(url)
    admin = json.loads(owner_config.read_text("utf-8-sig"))
    port = application.port or 5432
    if application.host not in {"127.0.0.1", "localhost"} or port != admin["port"]:
        raise ValueError("La instalacion inicial requiere la BD local creada por el instalador.")
    owner = {
        "host": application.host,
        "port": port,
        "user": admin.get("owner_user", "allin_owner"),
        "password": admin["owner_password"],
    }
    restore_url = application.set(username=owner["user"], password=owner["password"])
    manifest = restore_data(
        restore_url.render_as_string(hide_password=False), bin_dir, archive, source_root, work_root
    )
    _assign_restored_objects(application.database, application.username, owner)
    with psycopg.connect(dbname=application.database, **owner, autocommit=True) as db:
        db.execute("ANALYZE")
    return manifest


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


def _import_key(args):
    key = base64.urlsafe_b64decode(args.recovery_file.read_bytes().strip())
    if len(key) != 32:
        raise ValueError("Clave de recuperacion invalida.")
    target = args.root / "shared/config/backup-key.dpapi"
    with target.open("xb") as stream:
        stream.write(protect(key))


def _initialize_key(args):
    backup_config = json.loads((args.root / "shared/config/backup.json").read_text("utf-8-sig"))
    external = Path(backup_config["onedrive_restricted_folder"]).resolve()
    if not args.recovery_file or args.recovery_file.resolve().is_relative_to(args.root.resolve()):
        raise ValueError("Guarda la clave de recuperacion fuera de la instalacion y de OneDrive.")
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


def _recover_encrypted_file(args):
    key = base64.urlsafe_b64decode(args.recovery_file.read_bytes().strip())
    recovered = args.file.with_suffix(".recovered.zip")
    decrypt(args.file, recovered, key)
    recovered.with_suffix(recovered.suffix + ".sha256").write_text(digest(recovered), "ascii")


KEY_COMMANDS = {
    "key-init": _initialize_key,
    "key-import": _import_key,
    "decrypt": _recover_encrypted_file,
}


def main():
    from allin_api.config import get_settings

    parser = argparse.ArgumentParser()
    parser.add_argument(
        "command", choices=["export", "restore", "backup", "key-init", "key-import", "decrypt"]
    )
    parser.add_argument("--file", type=Path)
    parser.add_argument("--pg-bin", type=Path, required=True)
    parser.add_argument("--root", type=Path, default=Path(r"C:\AppAllin"))
    parser.add_argument("--owner-config", type=Path)
    parser.add_argument("--recovery-file", type=Path)
    parser.add_argument("--reason", choices=["daily", "preupdate"], default="daily")
    args = parser.parse_args()
    settings = get_settings()
    handler = KEY_COMMANDS.get(args.command)
    if handler:
        handler(args)
    elif args.command == "export":
        export_data(settings.database_url, args.pg_bin, args.file)
    elif args.command == "restore":
        restore_args = (
            settings.database_url,
            args.pg_bin,
            args.file,
            settings.allin_source_batch_root,
            args.root / "shared",
        )
        if args.owner_config:
            restore_initial_data(*restore_args, args.owner_config)
        else:
            restore_data(*restore_args)
    else:
        print(json.dumps(backup(args.root, args.pg_bin, settings.database_url, args.reason)))


if __name__ == "__main__":
    main()
