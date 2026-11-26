from concurrent.futures import Future
from datetime import date
from shutil import copyfile

import pytest
from allin_imports import PILOT_SOURCE_FILENAMES, PREVENTIVOS_SOURCE_SPECS, prepared_rows, upload
from allin_imports.upload import inspect_sources
from openpyxl import Workbook
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.table import Table


def test_preventivos_uses_seven_xlsx_files_and_ten_logical_sources() -> None:
    assert len(PILOT_SOURCE_FILENAMES) == 7
    assert len(PREVENTIVOS_SOURCE_SPECS) == 10
    assert all(name.endswith(".xlsx") for name in PILOT_SOURCE_FILENAMES)
    assert len({source.table_name for source in PREVENTIVOS_SOURCE_SPECS}) == 10


@pytest.mark.parametrize(
    ("movement_date", "quantity"), [(True, 1), (date(2026, 11, 12), "Infinity")]
)
def test_excel_review_reports_invalid_movement_before_confirmation(
    tmp_path, movement_date, quantity
):
    _write_source_table(
        tmp_path,
        "Salidas",
        [
            (movement_date, "OT1", "A.N", "Producto", quantity, "888"),
            (date(2026, 11, 11), "OT2", "A.N", "Producto", "-1", "888"),
        ],
    )

    report = inspect_sources(tmp_path, {}, reused_tables=_reuse_other_reviews("Salidas"))

    assert report["errors"] == [
        "Salidas: 1 filas incompletas o invalidas. Revisar filas de Excel: 2. "
        "Comprueba fechas, padrones y valores guardados (no solo formulas)."
    ]
    report_table = next(table for table in report["tables"] if table["source"] == "Salidas")
    assert report_table["last_valid_date"] == "2026-11-11"


def test_excel_review_preserves_fleet_row_count_and_samples_duplicate_padrones(tmp_path):
    padrones = [800, " 800 ", "800", "800", "800", "800", "800", "801"]
    _write_source_table(
        tmp_path, "Flota", [(padron, "PLACA", "OPERATIVO", "Familia") for padron in padrones]
    )

    report = inspect_sources(tmp_path, {"Flota": 9}, reused_tables=_reuse_other_reviews("Flota"))

    assert "Revisar filas de Excel: 3, 4, 5, 6, 7." in report["errors"][0]
    assert "disminuye de 9 a 8 filas" in report["warnings"][0]
    table = next(table for table in report["tables"] if table["source"] == "Flota")
    assert (table["row_count"], table["invalid_rows"], table["last_valid_date"]) == (8, 6, None)


def _write_source_table(folder, alias, rows, *, extra_columns=()):
    spec = next(spec for spec in PREVENTIVOS_SOURCE_SPECS if spec.alias == alias)
    columns = (*spec.required_columns, *extra_columns)
    workbook = Workbook()
    sheet = workbook.active
    sheet.append(columns)
    for row in rows:
        sheet.append(row)
    end_column = get_column_letter(len(columns))
    sheet.add_table(Table(displayName=spec.table_name, ref=f"A1:{end_column}{len(rows) + 1}"))
    workbook.save(folder / spec.file_name)
    workbook.close()
    return spec


def _reuse_other_reviews(*pending_aliases):
    return {
        spec.alias: {"source": spec.alias}
        for spec in PREVENTIVOS_SOURCE_SPECS
        if spec.alias not in pending_aliases
    }


@pytest.mark.parametrize("alias", ["Kilometraje", "HistoricoPreventivo"])
def test_review_requires_both_source_fields_and_reports_last_valid_date(tmp_path, alias):
    latest, earlier = date(2026, 11, 25), date(2026, 11, 24)
    rows = (
        [(latest, None, 100), (latest, "800", "invalido"), (earlier, "800", 100)]
        if alias == "Kilometraje"
        else [(None, latest, "MP1"), ("800", latest, None), ("800", earlier, "MP1")]
    )
    spec = _write_source_table(tmp_path, alias, rows)
    report = inspect_sources(tmp_path, {alias: 3}, reused_tables=_reuse_other_reviews(alias))

    assert report["errors"] == [
        f"{alias}: 2 filas incompletas o invalidas. Revisar filas de Excel: 2, 3. "
        "Comprueba fechas, padrones y valores guardados (no solo formulas)."
    ]
    assert report["warnings"] == []
    assert "sites" not in report
    table = next(table for table in report["tables"] if table["source"] == alias)
    assert table == {
        "source": alias,
        "file_name": spec.file_name,
        "row_count": 3,
        "previous_row_count": 3,
        "invalid_rows": 2,
        "last_date": latest.isoformat(),
        "last_valid_date": earlier.isoformat(),
    }


@pytest.mark.parametrize("missing_site", [False, True])
def test_review_reports_observed_output_sites_and_ignores_a_previous_site_summary(
    tmp_path, missing_site
):
    day = date(2026, 11, 25)
    _write_source_table(
        tmp_path,
        "Salidas",
        [
            (day, f"OT{i}", "A.N", "Pieza", 1, "800", site)
            for i, site in enumerate(
                [" Cogorno  ", "SIN MAPEO", None if missing_site else "COGORNO"]
            )
        ],
        extra_columns=("Sede",),
    )
    previous = {
        "column_present": False,
        "sites": [{"value": "ANTERIOR", "label": "ANTERIOR"}],
        "missing_rows": 9,
        "unmapped_sites": ["ANTERIOR"],
    }
    report = inspect_sources(
        tmp_path, {}, reused_tables=_reuse_other_reviews("Salidas"), reused_sites=previous
    )

    assert report["errors"] == []
    options = [
        {"value": "COGORNO", "label": "COGORNO"},
        {"value": "SIN MAPEO", "label": "SIN MAPEO"},
    ]
    if missing_site:
        options.append({"value": "__none__", "label": "Sin sede"})
    assert report["sites"] == {
        "column_present": True,
        "sites": options,
        "missing_rows": int(missing_site),
        "unmapped_sites": ["SIN MAPEO"],
    }


def test_review_reuses_site_summary_only_when_supplied_for_a_reused_review(tmp_path):
    previous = {
        "column_present": True,
        "sites": [{"value": "COGORNO", "label": "COGORNO"}],
        "missing_rows": 0,
        "unmapped_sites": [],
    }
    reused = _reuse_other_reviews()
    report = inspect_sources(tmp_path, {"Salidas": 2}, reused_tables=reused, reused_sites=previous)
    assert report["sites"] == previous
    assert next(table for table in report["tables"] if table["source"] == "Salidas") == {
        "source": "Salidas",
        "previous_row_count": 2,
    }
    assert "sites" not in inspect_sources(tmp_path, {}, reused_tables=reused)


def test_review_prepares_only_the_requested_daily_pair_in_parallel(tmp_path, monkeypatch):
    sequential, parallel = (tmp_path / folder for folder in ("sequential", "parallel"))
    sequential.mkdir()
    parallel.mkdir()
    day = date(2026, 11, 25)
    km = _write_source_table(sequential, "Kilometraje", [(day, "800", 100)])
    sales = _write_source_table(
        sequential,
        "Salidas",
        [(day, "OT1", "A.N", "Pieza", 1, "800", "COGORNO")],
        extra_columns=("Sede",),
    )
    history = _write_source_table(sequential, "HistoricoPreventivo", [("800", day, "MP1")])
    fingerprints = {
        spec.file_name: prepared_rows.digest(sequential / spec.file_name)
        for spec in (km, sales, history)
    }
    for spec in (km, sales):
        copyfile(sequential / spec.file_name, parallel / spec.file_name)
    submitted = []

    class InlineReviewPool:
        def __init__(self, max_workers, mp_context):
            assert max_workers == 2
            assert mp_context.get_start_method() == "spawn"

        def __enter__(self):
            return self

        def __exit__(self, *_):
            pass

        def submit(self, review, folder, prepared, spec, counts, hashes):
            submitted.append(spec.alias)
            task = Future()
            task.set_result(review(folder, prepared, spec, counts, hashes))
            return task

    monkeypatch.setattr(upload, "ProcessPoolExecutor", InlineReviewPool)
    reused = _reuse_other_reviews("Kilometraje", "Salidas")
    previous_counts = {"Flota": 1, "Kilometraje": 2, "Salidas": 5}
    expected_hashes = {}
    expected = inspect_sources(
        sequential,
        previous_counts,
        fingerprints=fingerprints,
        prepared_hashes=expected_hashes,
        reused_tables=reused,
    )
    assert submitted == []
    assert (
        inspect_sources(sequential, previous_counts, reused_tables=reused, parallel_daily=True)
        == expected
    )
    assert submitted == []

    actual_hashes = {}
    actual = inspect_sources(
        parallel,
        previous_counts,
        fingerprints=fingerprints,
        prepared_hashes=actual_hashes,
        reused_tables=reused,
        parallel_daily=True,
    )
    assert submitted == ["Kilometraje", "Salidas"]
    assert actual == expected
    assert actual["sites"]["sites"] == [{"value": "COGORNO", "label": "COGORNO"}]
    assert [table["source"] for table in actual["tables"]] == [
        spec.alias for spec in PREVENTIVOS_SOURCE_SPECS
    ]
    assert actual_hashes.keys() == expected_hashes.keys() == {"Kilometraje", "Salidas"}
    for spec in (km, sales):
        assert prepared_rows.prepared_path(parallel, spec).is_file()
        assert prepared_rows.index_path(parallel, spec).is_file()
    assert not list(parallel.glob(".review-*"))

    inspect_sources(
        sequential,
        previous_counts,
        fingerprints=fingerprints,
        prepared_hashes={},
        reused_tables=_reuse_other_reviews("Kilometraje", "HistoricoPreventivo"),
        parallel_daily=True,
    )
    assert submitted == ["Kilometraje", "Salidas"]
