import importlib.util
import json
import struct
import sys
import zipfile
from base64 import urlsafe_b64decode
from contextlib import nullcontext
from datetime import date, datetime, timedelta
from pathlib import Path
from types import SimpleNamespace
from uuid import UUID

import allin_imports
import pytest
from allin_api import config
from allin_imports import captures
from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

spec = importlib.util.spec_from_file_location("office_data", Path("scripts/office/office_data.py"))
office = importlib.util.module_from_spec(spec)
spec.loader.exec_module(office)


def test_streaming_backup_recovers_and_rejects_truncation_and_tampering(tmp_path):
    source = tmp_path / "data"
    source.write_bytes(b"private-example" * 200_000)
    key = AESGCM.generate_key(bit_length=256)
    sealed, recovered = tmp_path / "sealed", tmp_path / "recovered"
    office.encrypt(source, sealed, key)
    office.decrypt(sealed, recovered, key)
    assert office.digest(recovered) == office.digest(source)
    assert b"private-example" not in sealed.read_bytes()
    altered = tmp_path / "altered"
    data = bytearray(sealed.read_bytes())
    data[100] ^= 1
    altered.write_bytes(data)
    with pytest.raises(InvalidTag):
        office.decrypt(altered, tmp_path / "bad", key)
    altered.write_bytes(sealed.read_bytes()[:-20])
    with pytest.raises(ValueError, match="truncado"):
        office.decrypt(altered, tmp_path / "truncated", key)
    altered.write_bytes(b"TEST" + sealed.read_bytes()[4:])
    with pytest.raises(ValueError, match="Formato de respaldo"):
        office.decrypt(altered, tmp_path / "wrong-format", key)
    altered.write_bytes(sealed.read_bytes() + b"\x00")
    with pytest.raises(ValueError, match="Datos inesperados"):
        office.decrypt(altered, tmp_path / "trailing", key)


def test_backup_reader_accepts_an_authenticated_empty_block(tmp_path):
    key = AESGCM.generate_key(bit_length=256)
    cipher = AESGCM(key)
    nonce = bytes(8)
    header = b"AIB1" + nonce
    first = struct.pack(">I", 0)
    last = struct.pack(">I", 1)
    sealed = cipher.encrypt(nonce + first, b"", header + first)
    tag = cipher.encrypt(nonce + last, b"", header + b"END" + last + struct.pack(">Q", 0))
    source = tmp_path / "empty-block"
    source.write_bytes(header + struct.pack(">I", len(sealed)) + sealed + bytes(4) + tag)

    target = tmp_path / "empty-result"
    office.decrypt(source, target, key)
    assert target.read_bytes() == b""


def test_machine_protected_key_roundtrip(monkeypatch):
    native = office.ctypes.windll
    protection_flags = []

    def unprotect(*args):
        protection_flags.append(args[5])
        return native.crypt32.CryptUnprotectData(*args)

    monkeypatch.setattr(
        office.ctypes,
        "windll",
        SimpleNamespace(
            crypt32=SimpleNamespace(
                CryptProtectData=native.crypt32.CryptProtectData,
                CryptUnprotectData=unprotect,
            ),
            kernel32=native.kernel32,
        ),
    )
    key = AESGCM.generate_key(bit_length=256)
    protected = office.protect(key)
    assert protected != key
    assert office.protect(protected, decrypt=True) == key
    # Preserve the Windows API flags used to read existing office backups.
    assert protection_flags == [0]


def test_office_archive_extracts_and_verifies_synthetic_data(tmp_path):
    payload = tmp_path / "synthetic.dump"
    payload.write_bytes(b"sample dump")
    manifest = {"schema": "test-revision", "files": {"sample.dump": office.digest(payload)}}
    archive = tmp_path / "bundle.zip"
    with zipfile.ZipFile(archive, "w") as output:
        output.writestr("data-manifest.json", json.dumps(manifest))
        output.write(payload, "sample.dump")

    extracted = tmp_path / "extracted"
    office.safe_extract(archive, extracted)
    assert office.verify_bundle(extracted) == manifest
    (extracted / "sample.dump").write_bytes(b"incomplete copy")
    with pytest.raises(ValueError, match="Huella no valida: sample.dump"):
        office.verify_bundle(extracted)


def test_office_archive_checks_resolved_destination_before_extracting(tmp_path, monkeypatch):
    destination = tmp_path / "extracted"
    archive = tmp_path / "bundle.zip"
    with zipfile.ZipFile(archive, "w") as bundle:
        bundle.writestr("sample.dump", b"sample data")
    resolve = Path.resolve

    def resolved(path, *args, **kwargs):
        return resolve(
            tmp_path / "other" / "sample.dump" if path == destination / "sample.dump" else path,
            *args,
            **kwargs,
        )

    monkeypatch.setattr(Path, "resolve", resolved)
    with pytest.raises(ValueError, match="Archivo con ruta no permitida"):
        office.safe_extract(archive, destination)
    assert not destination.exists()


def test_office_bundle_rejects_links_even_within_the_backup_folder(tmp_path, monkeypatch):
    folder = tmp_path / "bundle"
    folder.mkdir()
    payload = folder / "original.dump"
    payload.write_bytes(b"test data")
    alias = folder / "alias.dump"
    try:
        alias.symlink_to(payload)
    except OSError:
        # Emulate the same path metadata when Windows denies link creation.
        resolve = Path.resolve
        is_symlink = Path.is_symlink
        monkeypatch.setattr(
            Path,
            "resolve",
            lambda path, *args, **kwargs: resolve(
                payload if path == alias else path, *args, **kwargs
            ),
        )
        monkeypatch.setattr(Path, "is_symlink", lambda path: path == alias or is_symlink(path))
    (folder / "data-manifest.json").write_text(
        json.dumps({"files": {alias.name: office.digest(payload)}}), encoding="utf-8"
    )

    with pytest.raises(ValueError, match="Ruta de respaldo no permitida"):
        office.verify_bundle(folder)


def test_office_export_writes_a_checksum_and_preserves_private_files(tmp_path, monkeypatch):
    staging = tmp_path / "staging"
    staging.mkdir()
    (staging / "database.dump").write_bytes(b"fixture dump")
    staged_bridge = staging / "shared" / "bridge"
    staged_bridge.mkdir(parents=True)
    (staged_bridge / "capture").write_bytes(b"staged capture")
    shared = tmp_path / "shared"
    (shared / "bridge").mkdir(parents=True)
    (shared / "bridge" / "example").write_bytes(b"shared bridge")
    (shared / "pki").mkdir(parents=True)
    (shared / "pki" / "example").write_bytes(b"fixture certificate")
    destination = tmp_path / "export.zip"
    calls = []
    monkeypatch.setattr(office, "pg_run", lambda *args: calls.append(args))
    monkeypatch.setattr(zipfile, "ZIP64_LIMIT", 64)

    manifest = office._write_export(
        "fixture", tmp_path, staging, destination, shared, {"counts": {}}
    )

    with zipfile.ZipFile(destination) as archive:
        assert set(archive.namelist()) == {
            "database.dump",
            "shared/bridge/capture",
            "shared/bridge/example",
            "shared/pki/example",
            "data-manifest.json",
        }
        assert json.loads(archive.read("data-manifest.json")) == manifest
        assert all(item.compress_type == zipfile.ZIP_STORED for item in archive.infolist())
    assert manifest["format"] == 1
    assert manifest["counts"] == {}
    assert manifest["files"]["shared/pki/example"] == office.digest(shared / "pki" / "example")
    assert (tmp_path / "export.zip.sha256").read_text("ascii") == office.digest(destination)
    assert calls == [(tmp_path, "pg_restore", "fixture", "--list", staging / "database.dump")]


def test_office_copies_published_sources_and_pending_imports(tmp_path, monkeypatch):
    sources = tmp_path / "runtime-sources"
    published = sources / "published"
    published.mkdir(parents=True)
    (published / "manifest.json").write_text("fixture manifest", encoding="utf-8")
    pending_id = UUID(int=42)
    pending = sources / f"import-{pending_id}"
    pending.mkdir()
    (pending / "payload").write_bytes(b"pending input")
    export = tmp_path / "export"
    verified = []
    monkeypatch.setattr(allin_imports, "load_and_verify_batch_manifest", verified.append)
    monkeypatch.setattr(
        config, "get_settings", lambda: SimpleNamespace(allin_source_batch_root=sources)
    )
    row = SimpleNamespace(id=UUID(int=17), batch_key="published", source_path=str(published))
    database = SimpleNamespace(
        execute=lambda _: [row], scalars=lambda _: [pending_id, UUID(int=43)]
    )

    recorded, waiting = office._copy_import_sources(database, export)

    assert recorded == [{"id": str(row.id), "batch_key": "published", "path": "sources/published"}]
    assert waiting == [pending.name]
    assert verified == [published, export / "sources" / "published"]
    assert (export / "sources" / "published" / "manifest.json").read_text() == "fixture manifest"
    assert (export / "sources" / pending.name / "payload").read_bytes() == b"pending input"


def test_office_copies_capture_with_verified_identity_and_checksum(tmp_path):
    source = tmp_path / "packet"
    source.mkdir()
    payload = source / "stock.xlsx"
    payload.write_bytes(b"synthetic snapshot")
    record = captures.CaptureManifest(
        source="stock",
        target_day=date(2025, 1, 2),
        captured_at="2025-01-02T09:00:00Z",
        receipt_id="synthetic receipt",
        file_name=payload.name,
        sha256=office.digest(payload),
        size_bytes=payload.stat().st_size,
        row_count=1,
        evidence={},
    )
    rows = [(UUID(int=6), record.identity, source, record.model_dump(mode="json"), None)]
    db = SimpleNamespace(execute=lambda _: rows)

    folder = tmp_path / "export"
    office._copy_capture_packets(db, folder)

    packet = folder / "shared" / "bridge" / "inbox" / record.identity
    assert (packet / payload.name).read_bytes() == payload.read_bytes()
    restored = captures.CaptureManifest.model_validate_json((packet / "capture.json").read_bytes())
    assert restored == record
    payload.write_bytes(b"damaged source")
    with pytest.raises(ValueError, match="captura referenciada fue alterada"):
        office._copy_capture_packets(db, folder)


def test_office_relocates_manual_stock_with_its_original_import(tmp_path):
    original = tmp_path / "original"
    original.mkdir()
    payload = original / "stock.xlsx"
    payload.write_bytes(b"synthetic manual upload")
    capture_id, job_id = UUID(int=1), UUID(int=2)
    record = {
        "file_name": payload.name,
        "sha256": office.digest(payload),
        "evidence": {"timestamp_basis": "operator_declared"},
    }
    folder = tmp_path / "export"
    database = SimpleNamespace(execute=lambda _: [(capture_id, "manual", original, record, job_id)])
    manual = office._copy_capture_packets(database, folder)
    job_name = f"import-{job_id}"
    assert office._copy_capture_packets(database, folder) == manual == {str(capture_id): job_name}
    assert not (folder / "shared").exists()

    target = tmp_path / "restored" / "sources"
    calls = []
    restored = SimpleNamespace(
        execute=lambda statement, params: calls.append((str(statement), params))
    )
    manifest = {"sources": [], "pending_sources": [job_name], "manual_stock_captures": manual}
    office._restore_import_sources(restored, folder, manifest, target)
    office._restore_manual_stock(restored, target, manifest)

    assert (target / job_name / payload.name).read_bytes() == payload.read_bytes()
    assert calls == [
        (
            "UPDATE source_captures SET packet_path=:path WHERE id=:id",
            {"path": str(target / job_name), "id": str(capture_id)},
        )
    ]


def test_office_recovers_bridge_and_private_files_into_fresh_destinations(tmp_path):
    extracted = tmp_path / "archive"
    shared = extracted / "shared"
    packet = shared / "bridge" / "inbox" / "capture-id"
    packet.mkdir(parents=True)
    (packet / "capture.json").write_text("{}", encoding="utf-8")
    (shared / "bridge" / "config.json").write_text(
        '{"shared_root":"old","keep":true}', encoding="utf-8-sig"
    )
    for name in ("config", "pki"):
        (shared / name).mkdir()
        (shared / name / "sample").write_text(name, encoding="utf-8")
    recovered = tmp_path / "recovered"
    for name in ("bridge", "pki", "recovery-config"):
        (recovered / name).mkdir(parents=True)
    calls = []

    def execute(statement, params=None):
        if params is None:
            return [("capture-row", "capture-id")]
        calls.append((str(statement), params))

    database = SimpleNamespace(execute=execute)
    office._restore_bridge(database, extracted, recovered)
    office._restore_private_folders(extracted, recovered)

    bridge = recovered / "bridge"
    assert calls == [
        (
            "UPDATE source_captures SET packet_path=:path WHERE id=:id",
            {"id": "capture-row", "path": str(bridge / "inbox" / "capture-id")},
        )
    ]
    assert json.loads((bridge / "config.json").read_text("utf-8")) == {
        "shared_root": str(bridge),
        "keep": True,
    }
    assert (recovered / "pki" / "sample").read_text("utf-8") == "pki"
    assert (recovered / "recovery-config" / "sample").read_text("utf-8") == "config"
    with pytest.raises(ValueError, match="bandeja de recuperacion no esta vacia"):
        office._restore_bridge(database, extracted, recovered)
    with pytest.raises(ValueError, match="destino privado de recuperacion no esta vacio"):
        office._restore_private_folders(extracted, recovered)


def test_office_cli_initializes_and_reimports_the_same_recovery_key(tmp_path, monkeypatch):
    root = tmp_path / "install"
    shared_config = root / "shared" / "config"
    shared_config.mkdir(parents=True)
    (shared_config / "backup.json").write_text(
        json.dumps({"onedrive_restricted_folder": str(tmp_path / "external")}), encoding="utf-8"
    )
    recovery = tmp_path / "recovery-key"
    monkeypatch.setattr(config, "get_settings", lambda: SimpleNamespace())
    base = ["--root", str(root), "--pg-bin", str(tmp_path)]
    monkeypatch.setattr(sys, "argv", ["office_data", "key-init", *base])
    with pytest.raises(ValueError, match="Guarda la clave de recuperacion"):
        office.main()
    request = [*base, "--recovery-file", str(recovery)]
    monkeypatch.setattr(sys, "argv", ["office_data", "key-init", *request])

    office.main()

    protected = shared_config / "backup-key.dpapi"
    key = urlsafe_b64decode(recovery.read_bytes())
    assert len(key) == 32
    assert office.protect(protected.read_bytes(), decrypt=True) == key
    with pytest.raises(ValueError, match="archivo de recuperacion ya existe"):
        office.main()
    encrypted = tmp_path / "fixture.aibenc"
    source = tmp_path / "plain"
    source.write_bytes(b"sample data")
    office.encrypt(source, encrypted, key)
    monkeypatch.setattr(sys, "argv", ["office_data", "decrypt", *request, "--file", str(encrypted)])
    office.main()
    recovered = encrypted.with_suffix(".recovered.zip")
    assert recovered.read_bytes() == source.read_bytes()
    assert recovered.with_suffix(".zip.sha256").read_text("ascii") == office.digest(source)
    protected.unlink()
    monkeypatch.setattr(sys, "argv", ["office_data", "key-import", *request])
    office.main()
    assert office.protect(protected.read_bytes(), decrypt=True) == key
    other_recovery = tmp_path / "unused-recovery-key"
    monkeypatch.setattr(
        sys, "argv", ["office_data", "key-init", *base, "--recovery-file", str(other_recovery)]
    )
    with pytest.raises(ValueError, match="archivo de recuperacion ya existe"):
        office.main()
    assert not other_recovery.exists()


def test_office_cli_requires_postgres_tools(monkeypatch, capsys):
    monkeypatch.setattr(sys, "argv", ["office_data", "backup"])
    with pytest.raises(SystemExit) as error:
        office.main()
    assert error.value.code == 2
    assert "required: --pg-bin" in capsys.readouterr().err


@pytest.mark.parametrize("command", ["export", "restore", "backup"])
def test_office_cli_routes_data_commands(command, tmp_path, monkeypatch, capsys):
    root = tmp_path / "install"
    directory = tmp_path / "pg-bin"
    archive = tmp_path / "data.zip"
    settings = SimpleNamespace(database_url="fixture-url", allin_source_batch_root=root / "sources")
    monkeypatch.setattr(config, "get_settings", lambda: settings)
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "office_data",
            command,
            "--root",
            str(root),
            "--pg-bin",
            str(directory),
            "--file",
            str(archive),
        ],
    )
    calls = []

    def record(handler):
        def invoked(*args):
            calls.append((handler, args))
            return {"completed": handler}

        return invoked

    monkeypatch.setattr(office, "export_data", record("export"))
    monkeypatch.setattr(office, "restore_data", record("restore"))
    monkeypatch.setattr(office, "backup", record("backup"))

    office.main()

    expected = {
        "export": ("fixture-url", directory, archive),
        "restore": ("fixture-url", directory, archive, root / "sources", root / "shared"),
        "backup": (root, directory, "fixture-url", "daily"),
    }
    assert calls == [(command, expected[command])]
    if command == "backup":
        assert json.loads(capsys.readouterr().out) == {"completed": "backup"}


def test_office_postgres_process_uses_a_private_environment_and_checked_output(
    tmp_path, monkeypatch
):
    monkeypatch.setenv("ALLIN_SYNTHETIC_ENV", "retained")
    calls = []

    def run(args, *, env, stdout, stderr):
        calls.append(args)
        assert env["ALLIN_SYNTHETIC_ENV"] == "retained"
        assert env["PGHOST"] == "localhost"
        assert env["PGPORT"] == "5432"
        assert env["PGDATABASE"] == "sample"
        assert env["PGUSER"] == "backup"
        assert env["PGPASSWORD"] == ""
        assert env["PGCONNECT_TIMEOUT"] == "10"
        assert stdout is not stderr
        stdout.write(b"sample listing")
        return SimpleNamespace(returncode=0 if len(calls) == 1 else 8)

    monkeypatch.setattr(office.subprocess, "run", run)
    url = "postgresql://backup@localhost/sample"
    dump = tmp_path / "database.dump"

    assert office.pg_run(tmp_path, "pg_restore", url, "--list", dump) == b"sample listing"
    with pytest.raises(RuntimeError, match="pg_restore.*codigo 8"):
        office.pg_run(tmp_path, "pg_restore", url, "--list", dump)
    assert calls == [[str(tmp_path / "pg_restore.exe"), "--list", str(dump)]] * 2


def test_office_restores_a_fresh_database_and_compares_counts(tmp_path, monkeypatch):
    source = tmp_path / "dump"
    source.write_bytes(b"synthetic dump")
    archive = tmp_path / "office.zip"
    manifest = {
        "files": {"database.dump": office.digest(source)},
        "counts": {"batches": 3},
        "sources": [],
    }
    with zipfile.ZipFile(archive, "w") as bundle:
        bundle.write(source, "database.dump")
        bundle.writestr("data-manifest.json", json.dumps(manifest))
    root = tmp_path / "configured" / "sources"
    happened = []

    def pg_restore(bin_dir, command, url, *arguments):
        assert bin_dir == tmp_path
        assert command == "pg_restore"
        assert arguments[:-1] == (
            "--exit-on-error",
            "--single-transaction",
            "--no-owner",
            "--no-acl",
            "--dbname",
            "fixture",
        )
        assert arguments[-1].read_bytes() == source.read_bytes()
        happened.append("restore")

    def scalar(query):
        assert str(query) == 'SELECT count(*) FROM "batches"'
        happened.append("counts")
        return 3

    connection = SimpleNamespace(scalar=scalar)
    engine = SimpleNamespace(
        connect=lambda: nullcontext(connection),
        begin=lambda: nullcontext(connection),
        dispose=lambda: happened.append("dispose"),
    )
    monkeypatch.setattr(office, "create_engine", lambda _: engine)
    monkeypatch.setattr(office, "inspect", lambda _: SimpleNamespace(get_table_names=list))
    monkeypatch.setattr(office, "pg_run", pg_restore)

    assert (
        office.restore_data("postgresql://localhost/fixture", tmp_path, archive, root, tmp_path)
        == manifest
    )
    assert root.is_dir()
    assert happened == ["restore", "counts", "dispose"]
    happened.clear()
    office.restore_data("postgresql://localhost/fixture", tmp_path, archive, root, tmp_path)
    assert happened == ["restore", "counts", "dispose"]


def test_office_dumps_the_same_snapshot_that_enumerated_files(tmp_path, monkeypatch):
    db = object()
    calls = []
    monkeypatch.setattr(office, "_prepare_export", lambda _: ("snapshot-id", [], {"counts": {}}))
    monkeypatch.setattr(office, "_copy_import_sources", lambda *_: ([], ["pending"]))
    monkeypatch.setattr(office, "pg_run", lambda *args: calls.append(args))

    assert office._dump_snapshot(db, "fixture", tmp_path, tmp_path) == {
        "counts": {},
        "sources": [],
        "pending_sources": ["pending"],
    }
    assert calls == [
        (
            tmp_path,
            "pg_dump",
            "fixture",
            "--format=custom",
            "--no-owner",
            "--no-acl",
            "--snapshot",
            "snapshot-id",
            "--file",
            tmp_path / "database.dump",
        )
    ]


def test_office_restore_keeps_pending_inputs_and_rebases_published_batch(tmp_path):
    extracted = tmp_path / "archive"
    source_root = tmp_path / "office" / "batches"
    for name in ("published", "awaiting-import"):
        folder = extracted / "sources" / name
        folder.mkdir(parents=True)
        (folder / "manifest.json").write_text(name, encoding="utf-8")
    changes = []

    class ImportBatches:
        def execute(self, statement, params):
            assert str(statement) == "UPDATE import_batches SET source_path=:path WHERE id=:id"
            changes.append(params)

    manifest = {
        "sources": [{"id": "known", "batch_key": "published", "path": "sources/published"}],
        "pending_sources": ["awaiting-import"],
    }
    office._restore_import_sources(ImportBatches(), extracted, manifest, source_root)

    for name in ("published", "awaiting-import"):
        assert (source_root / name / "manifest.json").read_text("utf-8") == name
    assert changes == [{"path": str(source_root / "published"), "id": "known"}]


@pytest.mark.parametrize(
    ("sources", "pending", "error"),
    [
        (
            [{"id": "known", "batch_key": "nested/source", "path": "sources/recorded"}],
            [],
            "Ruta de fuente no permitida",
        ),
        (
            [{"id": "known", "batch_key": "existing", "path": "sources/recorded"}],
            [],
            "El destino de fuentes no esta vacio",
        ),
        ([], ["existing"], "Carpeta de trabajo no permitida"),
    ],
)
def test_office_restore_refuses_conflicting_source_folders(tmp_path, sources, pending, error):
    extracted = tmp_path / "archive"
    target = tmp_path / "office" / "batches"
    existing = target / "existing"
    existing.mkdir(parents=True)
    (existing / "existing.json").write_text("conservar", encoding="utf-8")
    (extracted / "sources" / "recorded").mkdir(parents=True)

    class ImportBatches:
        def execute(self, *_):
            pytest.fail("La restauración de fuentes no debía actualizar la base")

    with pytest.raises(ValueError, match=error):
        office._restore_import_sources(
            ImportBatches(),
            extracted,
            {"sources": sources, "pending_sources": pending},
            target,
        )

    assert list(target.iterdir()) == [existing]
    assert (existing / "existing.json").read_text("utf-8") == "conservar"


@pytest.fixture
def backup_workspace(tmp_path, monkeypatch):
    class BackupClock:
        @staticmethod
        def now(timezone):
            return datetime(2026, 11, 25, 18, 30, tzinfo=timezone)

    config = tmp_path / "shared" / "config"
    config.mkdir(parents=True)
    local = tmp_path / "shared" / "backups"
    local.mkdir()
    external = tmp_path / "external"
    key = AESGCM.generate_key(bit_length=256)
    (config / "backup-key.dpapi").write_bytes(office.protect(key))
    (config / "backup.json").write_text(
        json.dumps({"onedrive_restricted_folder": str(external)}), encoding="utf-8"
    )

    def export_fixture(_url, _bin_dir, destination, shared):
        assert shared == config.parent
        destination.write_bytes(b"sample export")
        return {"schema": "test-revision"}

    monkeypatch.setattr(office, "datetime", BackupClock)
    monkeypatch.setattr(office, "export_data", export_fixture)
    return local, external, key


def test_verified_backup_replicates_and_keeps_the_latest_daily_and_preupdate_copies(
    tmp_path, backup_workspace
):
    local, external, key = backup_workspace
    external.mkdir()
    previous_dates = [date(2026, 11, 25) - timedelta(days=days) for days in range(32, 0, -1)]
    for folder in (local, external):
        for day in previous_dates:
            for reason in ("daily", "preupdate"):
                (folder / f"{day:%Y%m%d}T183000Z-{reason}.aibenc").touch()
        (folder / "manual.aibenc").touch()

    report = office.backup(tmp_path, tmp_path, "synthetic")

    name = "20261125T183000Z-daily.aibenc"
    assert report == {
        "local": "encrypted_verified",
        "external": "copied_sync_unconfirmed",
        "sha256": office.digest(local / name),
        "schema": "test-revision",
        "name": name,
    }
    assert json.loads((local / "last-backup.json").read_text(encoding="utf-8")) == report
    assert (external / name).read_bytes() == (local / name).read_bytes()
    recovered = tmp_path / "recovered"
    office.decrypt(local / name, recovered, key)
    assert recovered.read_bytes() == b"sample export"
    assert sorted(path.name[:8] for path in local.glob("*-daily.aibenc")) == [
        f"202611{day:02}" for day in range(19, 26)
    ]
    assert sorted(path.name[:8] for path in external.glob("*-daily.aibenc")) == [
        *(day.strftime("%Y%m%d") for day in previous_dates[-29:]),
        "20261125",
    ]
    for folder in (local, external):
        assert sorted(path.name[:8] for path in folder.glob("*-preupdate.aibenc")) == [
            "20261122",
            "20261123",
            "20261124",
        ]
        assert (folder / "manual.aibenc").is_file()
        assert not list(folder.glob("*.zip"))
        assert not list(folder.glob("*.pending"))


def test_backup_preserves_its_verified_local_copy_when_external_folder_is_missing(
    tmp_path, backup_workspace
):
    local, external, key = backup_workspace
    with pytest.raises(ValueError, match="copia local conservada"):
        office.backup(tmp_path, tmp_path, "synthetic")

    name = "20261125T183000Z-daily.aibenc"
    assert [path.name for path in local.iterdir()] == [name]
    recovered = tmp_path / "recovered"
    office.decrypt(local / name, recovered, key)
    assert recovered.read_bytes() == b"sample export"
    assert not external.exists()


@pytest.mark.parametrize("operation", ["export_data", "decrypt"])
def test_backup_reports_the_original_failure_before_the_temporary_file_exists(
    tmp_path, backup_workspace, monkeypatch, operation
):
    local, external, _ = backup_workspace

    def interrupted(*_args):
        raise RuntimeError("synthetic backup interrupted")

    monkeypatch.setattr(office, operation, interrupted)
    with pytest.raises(RuntimeError, match="synthetic backup interrupted"):
        office.backup(tmp_path, tmp_path, "synthetic")

    assert not list(local.glob("*.zip"))
    assert not (local / "last-backup.json").exists()
    assert not external.exists()


def test_office_backup_reports_missing_configuration_in_a_new_work_directory(tmp_path):
    root = tmp_path / "install"
    with pytest.raises(FileNotFoundError) as missing:
        office.backup(root, tmp_path, "synthetic")
    assert Path(missing.value.filename) == root / "shared" / "config" / "backup.json"
    assert (root / "shared" / "backups").is_dir()
