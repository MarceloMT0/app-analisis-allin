"""File transport and structural validation, never preventive business rules."""

from pathlib import Path
from uuid import UUID
from zipfile import BadZipFile, ZipFile

from allin_core import normalize_identifier, parse_decimal, parse_excel_date

from allin_imports.excel_tables import open_excel_table
from allin_imports.source_specs import PREVENTIVOS_SOURCE_SPECS

MAX_FILE_BYTES = 64 * 1024 * 1024
MAX_UNCOMPRESSED_BYTES = 1024 * 1024 * 1024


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


def inspect_sources(batch_dir: Path, previous_counts: dict[str, int]) -> dict:
    """Bounded-memory scan of table rows and valid dates, with no workbook writes."""
    report: dict = {"tables": [], "errors": [], "warnings": []}
    for file_name in dict.fromkeys(spec.file_name for spec in PREVENTIVOS_SOURCE_SPECS):
        validate_archive(batch_dir / file_name)
    for spec in PREVENTIVOS_SOURCE_SPECS:
        count = invalid = 0
        last_date = last_valid_date = None
        samples: list[int] = []
        seen_padrones: set[str] = set()
        date_column = {
            "Kilometraje": "FECHA",
            "Salidas": "Fecha Movimiento",
            "HistoricoPreventivo": "FECHA_PREVENTIVO",
        }.get(spec.alias)
        with open_excel_table(batch_dir / spec.file_name, spec.table_name) as (headers, rows):
            missing = sorted(set(spec.required_columns) - set(headers))
            if missing:
                raise ValueError(f"{spec.file_name}: faltan columnas {', '.join(missing)}.")
            for row in rows:
                count += 1
                values = row.values
                valid = True
                day = None
                if date_column:
                    try:
                        day = parse_excel_date(values.get(date_column))
                    except (ValueError, OverflowError, TypeError):
                        day = None
                    valid = day is not None
                    if day is not None:
                        last_date = max(last_date, day) if last_date else day
                if spec.alias in {"Kilometraje", "Flota", "HistoricoPreventivo"}:
                    padron = normalize_identifier(values.get("PADRON"))
                    valid = valid and bool(padron)
                    if spec.alias == "Flota":
                        valid = valid and padron not in seen_padrones
                        seen_padrones.add(padron)
                if spec.alias == "Kilometraje":
                    distance = parse_decimal(values.get("RECORRIDO"))
                    valid = valid and distance is not None and distance.is_finite()
                if spec.alias == "HistoricoPreventivo":
                    valid = valid and bool(normalize_identifier(values.get("TIPO_PREVENTIVO")))
                if valid and day is not None:
                    last_valid_date = max(last_valid_date, day) if last_valid_date else day
                if not valid:
                    invalid += 1
                    if len(samples) < 5:
                        samples.append(row.source_row_number)
        if not count:
            report["errors"].append(f"{spec.alias}: la tabla esta vacia.")
        if invalid:
            report["errors"].append(
                f"{spec.alias}: {invalid} filas incompletas o invalidas. "
                f"Revisar filas de Excel: {', '.join(map(str, samples))}. "
                "Comprueba fechas, padrones y valores guardados (no solo formulas)."
            )
        previous_count = previous_counts.get(spec.alias)
        if previous_count is not None and count < previous_count:
            report["warnings"].append(
                f"{spec.alias}: disminuye de {previous_count} a {count} filas. "
                "Este Excel debe contener la base completa, no solo las filas nuevas."
            )
        report["tables"].append(
            {
                "source": spec.alias,
                "file_name": spec.file_name,
                "row_count": count,
                "previous_row_count": previous_count,
                "invalid_rows": invalid,
                "last_date": last_date.isoformat() if last_date else None,
                "last_valid_date": last_valid_date.isoformat() if last_valid_date else None,
            }
        )
    return report
