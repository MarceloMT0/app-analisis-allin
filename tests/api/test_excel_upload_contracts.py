from hashlib import sha256
from pathlib import Path
from types import SimpleNamespace
from uuid import UUID, uuid4

import pytest
from allin_api.routes import excel_imports
from allin_imports.source_specs import PILOT_SOURCE_FILENAMES
from allin_imports.upload import job_directory
from allin_persistence import ExcelImportJob
from sqlalchemy.orm import Session
from test_compatibility_api import db as db
from test_compatibility_api import request

PREFIX = "/preventivos/importaciones/excel"
STOCK_METADATA = {"captured_at": "2026-09-03T12:00:00-05:00", "timezone": "America/Lima"}
SOURCE, NEXT_SOURCE = PILOT_SOURCE_FILENAMES[:2]


@pytest.fixture
def uploads(db, tmp_path, monkeypatch):
    root = tmp_path / "uploads"
    monkeypatch.setattr(
        excel_imports, "get_settings", lambda: SimpleNamespace(allin_source_batch_root=root)
    )
    return db[0], root


def create(selected, **extra):
    return request("POST", PREFIX, json={"selected_files": selected, **extra})


def test_initial_upload_needs_the_full_set_and_the_two_catalogs_stay_separate(uploads, monkeypatch):
    monkeypatch.setattr(excel_imports, "_base", lambda session: None)
    for selected, extra in (
        ([SOURCE], {}),
        ([SOURCE, SOURCE], {}),
        (["stock.xlsx"], {}),
        ([SOURCE], {"stock_metadata": STOCK_METADATA}),
        (["stock.xlsx", SOURCE], {"stock_metadata": STOCK_METADATA}),
        (["unknown.xlsx"], {}),
    ):
        assert create(selected, **extra).status_code == 422
    sources = create(PILOT_SOURCE_FILENAMES)
    assert sources.status_code == 201, sources.text
    assert sources.json()["kind"] == "sources"
    assert request("POST", f"{PREFIX}/{sources.json()['id']}/descartar").status_code == 200
    stock = create(["stock.xlsx"], stock_metadata=STOCK_METADATA)
    assert stock.status_code == 201, stock.text
    assert stock.json()["kind"] == "stock"
    for kind, names, created in (
        ("sources", PILOT_SOURCE_FILENAMES, sources),
        ("stock", ["stock.xlsx"], stock),
    ):
        response = request("GET", PREFIX, params={"kind": kind})
        assert response.status_code == 200, response.text
        assert response.json()["file_names"] == list(names)
        assert [job["id"] for job in response.json()["jobs"]] == [created.json()["id"]]


def test_new_upload_locks_the_actor_and_blocks_another_open_upload(uploads, monkeypatch):
    original = Session.refresh
    locks = []

    def refresh(session, instance, **kwargs):
        locks.append(kwargs.get("with_for_update"))
        return original(session, instance, **kwargs)

    monkeypatch.setattr(Session, "refresh", refresh)
    first = create([SOURCE])
    assert first.status_code == 201, first.text
    assert create([NEXT_SOURCE]).status_code == 409
    assert locks == [True, True]


def test_initial_upload_selection_still_validates_names_and_duplicates_with_a_base(uploads):
    assert create([SOURCE, SOURCE]).status_code == 422
    assert create([SOURCE, "unknown.xlsx"]).status_code == 422
    accepted = create([SOURCE])
    assert accepted.status_code == 201, accepted.text


def test_new_upload_never_reuses_an_existing_folder(uploads, monkeypatch):
    factory, root = uploads
    orphan = root / "orphan"
    orphan.mkdir(parents=True)
    (orphan / "metadata.txt").write_text("keep", encoding="utf-8")
    monkeypatch.setattr(excel_imports, "job_directory", lambda *_: orphan)
    with pytest.raises(FileExistsError):
        create([SOURCE])
    assert (orphan / "metadata.txt").read_text(encoding="utf-8") == "keep"
    with factory() as session:
        assert session.query(ExcelImportJob).count() == 0


def test_upload_size_boundaries_and_selection_preserve_the_last_good_file(uploads, monkeypatch):
    _, root = uploads
    monkeypatch.setattr(excel_imports, "MAX_FILE_BYTES", 3)
    created = create([SOURCE])
    assert created.status_code == 201, created.text
    identity = UUID(created.json()["id"])
    url = f"{PREFIX}/{identity}/archivos"
    assert request("PUT", f"{url}/{NEXT_SOURCE}", content=b"X").status_code == 422
    assert request("PUT", f"{url}/{SOURCE}", content=b"").status_code == 422
    one = request("PUT", f"{url}/{SOURCE}", content=b"X")
    assert one.status_code == 200, one.text
    three = request("PUT", f"{url}/{SOURCE}", content=b"XYZ")
    assert three.status_code == 200, three.text
    assert three.json()["uploaded_files"] == [SOURCE]
    assert request("PUT", f"{url}/{SOURCE}", content=b"WXYZ").status_code == 413
    folder = job_directory(root, identity)
    assert (folder / SOURCE).read_bytes() == b"XYZ"
    assert not (folder / f"{SOURCE}.part").exists()
    with uploads[0]() as session:
        job = session.get(ExcelImportJob, identity)
        assert job.uploaded_files[SOURCE] == {"sha256": sha256(b"XYZ").hexdigest(), "size_bytes": 3}


@pytest.mark.parametrize("suffix", ["", ".part"])
def test_upload_rejects_a_destination_or_partial_symlink(uploads, monkeypatch, suffix):
    created = create([SOURCE])
    assert created.status_code == 201, created.text
    name = SOURCE + suffix
    original = Path.is_symlink
    monkeypatch.setattr(Path, "is_symlink", lambda path: path.name == name or original(path))
    response = request("PUT", f"{PREFIX}/{created.json()['id']}/archivos/{SOURCE}", content=b"X")
    assert response.status_code == 422, response.text
    assert response.json()["detail"] == "Ruta de archivo no permitida."


def test_stock_confirmation_keeps_the_capture_scope_when_the_source_batch_advances(
    uploads, monkeypatch
):
    factory, _ = uploads
    stock = create(["stock.xlsx"], stock_metadata=STOCK_METADATA)
    assert stock.status_code == 201, stock.text
    identity = UUID(stock.json()["id"])
    with factory.begin() as session:
        job = session.get(ExcelImportJob, identity)
        job.status = "ready"
        job.report = {**job.report, "warnings": ["Fecha fuera del corte"]}
    monkeypatch.setattr(excel_imports, "_base", lambda session: SimpleNamespace(id=uuid4()))
    path = f"{PREFIX}/{identity}/confirmar"
    for payload in ({"accept_warnings": True}, {"capture_confirmed": True}):
        rejected = request("POST", path, json=payload)
        assert rejected.status_code == 422, rejected.text
    approved = request("POST", path, json={"capture_confirmed": True, "accept_warnings": True})
    assert approved.status_code == 200, approved.text
    assert approved.json()["status"] == "approved"
