"""File transport and structural validation, never preventive business rules."""

import logging
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from concurrent.futures.process import BrokenProcessPool
from contextlib import ExitStack, nullcontext
from dataclasses import dataclass, field
from datetime import date
from math import isfinite
from multiprocessing import get_context
from pathlib import Path
from tempfile import TemporaryDirectory
from uuid import UUID
from zipfile import BadZipFile, ZipFile

from allin_contracts.sites import MISSING_SITE, SITE_WAREHOUSES, site_key, site_options
from allin_core import normalize_identifier, parse_decimal, parse_excel_date
from allin_core.erp_events import num as erp_quantity

from allin_imports.excel_tables import open_excel_table, open_workbook
from allin_imports.prepared_rows import index_path, prepare_rows, prepared_path
from allin_imports.source_specs import PREVENTIVOS_SOURCE_SPECS

MAX_FILE_BYTES = 64 * 1024 * 1024
MAX_UNCOMPRESSED_BYTES = 1024 * 1024 * 1024
DAILY_REVIEW_SOURCES = {"Salidas", "Kilometraje"}
logger = logging.getLogger("allin.worker.performance")


def job_directory(root: Path, job_id: UUID) -> Path:
    root = root.resolve()
    candidate = root / f"import-{job_id}"
    if candidate.resolve().parent != root or candidate.is_symlink():
        raise ValueError("La carpeta de importacion no es segura.")
    return candidate


def validate_archive(path: Path) -> None:
    if path.is_symlink() or path.stat().st_size > MAX_FILE_BYTES:
        raise ValueError("Archivo no permitido o superior a 64 MB.")
    try:
        with ZipFile(path) as archive:
            entries = archive.infolist()
            if (
                len(entries) > 10_000
                or sum(item.file_size for item in entries) > MAX_UNCOMPRESSED_BYTES
            ):
                raise ValueError("El Excel supera el limite de contenido descomprimido.")
            if any(item.flag_bits & 1 for item in entries):
                raise ValueError("No se admiten archivos cifrados.")
            if any("vbaproject" in item.filename.lower() for item in entries):
                raise ValueError("Solo XLSX sin macros; no se admiten XLSM renombrados.")
            if "xl/workbook.xml" not in archive.namelist():
                raise ValueError("El archivo no es un libro XLSX.")
    except BadZipFile as exc:
        raise ValueError("El archivo no es un XLSX valido. Guardalo de nuevo desde Excel.") from exc


def inspect_sources(
    batch_dir: Path,
    previous_counts: dict[str, int],
    *,
    fingerprints=None,
    prepared_hashes=None,
    reused_tables=None,
    reused_sites=None,
    parallel_daily=False,
) -> dict:
    """Bounded-memory scan of table rows and valid dates, with no workbook writes."""
    reused_tables = reused_tables or {}
    pending = tuple(spec for spec in PREVENTIVOS_SOURCE_SPECS if spec.alias not in reused_tables)
    if (
        parallel_daily
        and prepared_hashes is not None
        and {spec.alias for spec in pending} == DAILY_REVIEW_SOURCES
        and len({spec.file_name for spec in pending}) == len(pending) == 2
    ):
        report = _inspect_daily_pair(
            batch_dir, pending, previous_counts, fingerprints, prepared_hashes, reused_tables
        )
        if report is not None:
            return report
    return _inspect_sources(
        batch_dir,
        PREVENTIVOS_SOURCE_SPECS,
        previous_counts,
        fingerprints=fingerprints,
        prepared_hashes=prepared_hashes,
        prepared_dir=batch_dir,
        reused_tables=reused_tables,
        reused_sites=reused_sites,
    )


def _inspect_one_source(batch_dir, prepared_dir, spec, previous_counts, fingerprints):
    hashes = {}
    report = _inspect_sources(
        batch_dir,
        (spec,),
        previous_counts,
        fingerprints=fingerprints,
        prepared_hashes=hashes,
        prepared_dir=prepared_dir,
    )
    return report, hashes


def _inspect_daily_pair(
    batch_dir, specs, previous_counts, fingerprints, prepared_hashes, reused_tables
):
    # Use spawn so a review process never inherits the worker's sessions or locks.
    with TemporaryDirectory(dir=batch_dir, prefix=".review-") as temporary:
        prepared_dir = Path(temporary)
        try:
            with ExitStack() as processes:
                try:
                    pool = processes.enter_context(
                        ProcessPoolExecutor(max_workers=2, mp_context=get_context("spawn"))
                    )
                    tasks = [
                        pool.submit(
                            _inspect_one_source,
                            batch_dir,
                            prepared_dir,
                            spec,
                            previous_counts,
                            fingerprints,
                        )
                        for spec in specs
                    ]
                except OSError:
                    logger.warning("excel_review parallel startup failed; using sequential review")
                    return None
                reports = [task.result() for task in tasks]
        except BrokenProcessPool:
            logger.warning("excel_review parallel process failed; using sequential review")
            return None

        tables = {
            alias: {**table, "previous_row_count": previous_counts.get(alias)}
            for alias, table in reused_tables.items()
        }
        report = {"tables": [], "errors": [], "warnings": []}
        hashes = {}
        for child, child_hashes in reports:
            table = child["tables"][0]
            tables[table["source"]] = table
            report["errors"].extend(child["errors"])
            report["warnings"].extend(child["warnings"])
            if "sites" in child:
                report["sites"] = child["sites"]
            hashes.update(child_hashes)
        # Publish the prepared files only after both readers have finished.
        for spec in specs:
            for path_for in (prepared_path, index_path):
                path_for(prepared_dir, spec).replace(path_for(batch_dir, spec))
        prepared_hashes.update(hashes)
        report["tables"] = [tables[spec.alias] for spec in PREVENTIVOS_SOURCE_SPECS]
        return report


@dataclass(slots=True)
class _SourceReview:
    count: int = 0
    invalid: int = 0
    samples: list[int] = field(default_factory=list)
    last_date: date | None = None
    last_valid_date: date | None = None
    site_counts: Counter[str] = field(default_factory=Counter)

    def record(self, row_number, day, valid):
        self.count += 1
        if day is not None:
            self.last_date = max(self.last_date, day) if self.last_date else day
        if not valid:
            self.invalid += 1
            if len(self.samples) < 5:
                self.samples.append(row_number)
        elif day is not None:
            self.last_valid_date = max(self.last_valid_date, day) if self.last_valid_date else day


def _fleet_padron_validator():
    seen = set()

    def valid(values):
        padron = normalize_identifier(values.get("PADRON"))
        first = bool(padron) and padron not in seen
        seen.add(padron)
        return first

    return valid


def _valid_odometer_row(values):
    return bool(normalize_identifier(values.get("PADRON"))) and (
        parse_decimal(values.get("RECORRIDO")) is not None
    )


def _valid_maintenance_row(values):
    return bool(normalize_identifier(values.get("PADRON"))) and bool(
        normalize_identifier(values.get("TIPO_PREVENTIVO"))
    )


def _valid_output_row(values):
    return isfinite(erp_quantity(values.get("Cantidad")))


_DATED_SOURCE_REVIEWS = {
    "Kilometraje": ("FECHA", _valid_odometer_row),
    "Salidas": ("Fecha Movimiento", _valid_output_row),
    "HistoricoPreventivo": ("FECHA_PREVENTIVO", _valid_maintenance_row),
}


def _collect_source_review(alias, rows):
    date_column, check = _DATED_SOURCE_REVIEWS.get(alias, (None, None))
    if alias == "Flota":
        check = _fleet_padron_validator()
    review = _SourceReview()
    count_sites = alias == "Salidas"
    for row in rows:
        day = parse_excel_date(row.values.get(date_column)) if date_column else None
        if count_sites:
            review.site_counts[site_key(row.values.get("Sede"))] += 1
        has_date = date_column is None or day is not None
        valid = has_date and (check is None or check(row.values))
        review.record(row.source_row_number, day, valid)
    return review


def _review_table_file(path, workbook, spec, prepared_dir, prepared_hashes, fingerprints):
    with open_excel_table(path, spec.table_name, workbook=workbook) as (headers, rows):
        missing = sorted(set(spec.required_columns) - set(headers))
        if missing:
            raise ValueError(f"{spec.file_name}: faltan columnas {', '.join(missing)}.")
        sink = (
            prepare_rows(
                prepared_dir, spec, fingerprints[spec.file_name], prepared_hashes, headers, rows
            )
            if prepared_hashes is not None
            else nullcontext(rows)
        )
        with sink as reviewed:
            return _collect_source_review(spec.alias, reviewed), headers


def _add_review_result(report, spec, review, previous_count, headers):
    if not review.count:
        report["errors"].append(f"{spec.alias}: la tabla esta vacia.")
    if review.invalid:
        report["errors"].append(
            f"{spec.alias}: {review.invalid} filas incompletas o invalidas. "
            f"Revisar filas de Excel: {', '.join(map(str, review.samples))}. "
            "Comprueba fechas, padrones y valores guardados (no solo formulas)."
        )
    if spec.alias == "Salidas":
        counts = review.site_counts
        report["sites"] = dict(
            column_present="Sede" in headers,
            sites=site_options(counts),
            missing_rows=counts.get(MISSING_SITE, 0),
            unmapped_sites=sorted(set(counts) - set(SITE_WAREHOUSES) - {MISSING_SITE}),
        )
    if previous_count is not None and review.count < previous_count:
        report["warnings"].append(
            f"{spec.alias}: disminuye de {previous_count} a {review.count} filas. "
            "Este Excel debe contener la base completa, no solo las filas nuevas."
        )
    report["tables"].append(
        {
            "source": spec.alias,
            "file_name": spec.file_name,
            "row_count": review.count,
            "previous_row_count": previous_count,
            "invalid_rows": review.invalid,
            "last_date": review.last_date.isoformat() if review.last_date else None,
            "last_valid_date": review.last_valid_date.isoformat()
            if review.last_valid_date
            else None,
        }
    )


def _inspect_sources(
    batch_dir,
    specs,
    previous_counts,
    *,
    fingerprints,
    prepared_hashes,
    prepared_dir,
    reused_tables=None,
    reused_sites=None,
):
    report: dict = {"tables": [], "errors": [], "warnings": []}
    reused_tables = reused_tables or {}
    for file_name in dict.fromkeys(
        spec.file_name for spec in specs if spec.alias not in reused_tables
    ):
        validate_archive(batch_dir / file_name)

    previous_file = None
    with ExitStack() as stack:
        for spec in specs:
            previous_count = previous_counts.get(spec.alias)
            if spec.alias in reused_tables:
                report["tables"].append(
                    {**reused_tables[spec.alias], "previous_row_count": previous_count}
                )
                if spec.alias == "Salidas" and reused_sites is not None:
                    report["sites"] = reused_sites
                continue
            path = batch_dir / spec.file_name
            if spec.file_name != previous_file:
                stack.close()
                workbook = stack.enter_context(open_workbook(path))
                previous_file = spec.file_name
            review, headers = _review_table_file(
                path, workbook, spec, prepared_dir, prepared_hashes, fingerprints
            )
            _add_review_result(report, spec, review, previous_count, headers)
    return report
