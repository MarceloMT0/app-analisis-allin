import importlib.util
import json
import zipfile
from datetime import date, datetime, timedelta
from pathlib import Path

import pytest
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


def test_machine_protected_key_roundtrip():
    key = AESGCM.generate_key(bit_length=256)
    protected = office.protect(key)
    assert protected != key
    assert office.protect(protected, decrypt=True) == key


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
