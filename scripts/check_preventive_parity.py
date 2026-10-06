from __future__ import annotations

import argparse
import json
from datetime import date, datetime
from decimal import Decimal
from pathlib import Path
from typing import Any

from allin_api.config import get_settings
from allin_core import normalize_identifier
from allin_persistence import (
    CalculationRun,
    DerivedPreventiveStatus,
    build_engine,
    build_session_factory,
)
from openpyxl import load_workbook
from sqlalchemy import select

FIELD_MAP = {
    "FAMILIA_BUS": "family",
    "KM_TOTAL": "current_odometer_km",
    "MP_ESPERADO": "next_maintenance_type",
    "FRECUENCIA_MP_ESPERADO": "interval_km",
    "KM_RESTANTE_MP": "remaining_km",
    "ULTIMO_MP": "last_maintenance_type",
    "FECHA_ULTIMO_MP": "last_maintenance_date",
    "ESTADO": "base_state",
    "KM_ULTIMO_MP": "last_maintenance_odometer_km",
    "FECHA_KM_ULTIMO_MP": "odometer_anchor_date",
    "FUENTE_KM_ULTIMO_MP": "odometer_anchor_source",
    "INTERVALO_SIGUIENTE_MP": "interval_km",
    "KM_OBJETIVO_MP": "target_odometer_km",
    "FECHA_CRUCE_MP": "crossing_date",
}


def _normalized(value: Any) -> Any:
    if value is None or value == "":
        return ""
    if isinstance(value, datetime):
        return value.date().isoformat()
    if isinstance(value, date):
        return value.isoformat()
    if isinstance(value, (int, float, Decimal)) and not isinstance(value, bool):
        return round(float(value), 3)
    return str(value).strip()


def _excel_rows(workbook_path: Path) -> dict[str, dict[str, Any]]:
    workbook = load_workbook(workbook_path, read_only=True, data_only=True)
    try:
        worksheet = workbook["Preventivo"]
        rows = worksheet.iter_rows(values_only=True)
        headers = [normalize_identifier(value) for value in next(rows)]
        result = {}
        for values in rows:
            row = dict(zip(headers, values, strict=True))
            padron = normalize_identifier(row.get("PADRON"))
            if padron:
                result[padron] = row
        return result
    finally:
        workbook.close()


def check_parity(workbook_path: Path) -> dict[str, Any]:
    settings = get_settings()
    engine = build_engine(settings.database_url)
    session_factory = build_session_factory(engine)
    excel_rows = _excel_rows(workbook_path)

    with session_factory() as session:
        run = session.scalar(
            select(CalculationRun)
            .where(
                CalculationRun.calculation_type == "preventive_status",
                CalculationRun.status == "published",
            )
            .order_by(CalculationRun.published_at.desc())
            .limit(1)
        )
        if run is None:
            raise ValueError("No existe un calculo preventivo publicado.")
        calculated_rows = {
            row.padron: row
            for row in session.scalars(
                select(DerivedPreventiveStatus).where(
                    DerivedPreventiveStatus.calculation_run_id == run.id
                )
            )
        }

        differences: list[dict[str, Any]] = []
        for padron in sorted(set(excel_rows) & set(calculated_rows)):
            excel_row = excel_rows[padron]
            calculated = calculated_rows[padron]
            for excel_field, calculated_field in FIELD_MAP.items():
                expected = _normalized(excel_row.get(excel_field))
                actual = _normalized(getattr(calculated, calculated_field))
                if expected != actual:
                    differences.append(
                        {
                            "padron": padron,
                            "field": excel_field,
                            "excel": expected,
                            "app": actual,
                        }
                    )
            expected_alert = _normalized(excel_row.get("ALERTA"))
            actual_alert = " | ".join(issue["message"] for issue in calculated.issues)
            if expected_alert != actual_alert:
                differences.append(
                    {
                        "padron": padron,
                        "field": "ALERTA",
                        "excel": expected_alert,
                        "app": actual_alert,
                    }
                )

        report = {
            "workbook": str(workbook_path),
            "calculation_run_id": str(run.id),
            "excel_rows": len(excel_rows),
            "app_rows": len(calculated_rows),
            "missing_in_app": sorted(set(excel_rows) - set(calculated_rows)),
            "missing_in_excel": sorted(set(calculated_rows) - set(excel_rows)),
            "difference_count": len(differences),
            "differences": differences[:100],
            "truncated": len(differences) > 100,
        }
    engine.dispose()
    return report


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Compara el calculo preventivo publicado con el XLSM de referencia."
    )
    parser.add_argument("workbook", type=Path)
    arguments = parser.parse_args()
    report = check_parity(arguments.workbook.resolve(strict=True))
    print(json.dumps(report, indent=2, ensure_ascii=False))
    if report["difference_count"] or report["missing_in_app"] or report["missing_in_excel"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
