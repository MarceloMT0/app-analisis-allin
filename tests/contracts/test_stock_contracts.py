from datetime import UTC, datetime, timedelta, timezone

import pytest
from allin_contracts.stock import StockScope, StockUploadMetadata
from pydantic import ValidationError


@pytest.mark.parametrize(
    "kind,warehouse,expected",
    [
        ("all", "", None),
        ("all", "D001", "Todos los depósitos"),
        ("warehouse", "   ", "Indica el depósito"),
        ("warehouse", "D001", None),
        ("partial", "D001", None),
    ],
)
def test_stock_scope_requires_a_depot_only_for_a_complete_depot_declaration(
    kind, warehouse, expected
):
    if expected is None:
        assert StockScope(kind=kind, warehouse=warehouse).warehouse == warehouse
    else:
        with pytest.raises(ValidationError, match=expected):
            StockScope(kind=kind, warehouse=warehouse)


LIMA_CAPTURE = datetime(2026, 1, 1, 12, tzinfo=timezone(timedelta(hours=-5)))


def test_stock_capture_accepts_real_lima_instant_and_defaults_to_complete_scope():
    metadata = StockUploadMetadata(captured_at=LIMA_CAPTURE)
    assert metadata.captured_at == LIMA_CAPTURE
    assert metadata.scope.kind == "all"


@pytest.mark.parametrize(
    "timestamp,zone,message",
    [
        (LIMA_CAPTURE.replace(tzinfo=None), "America/Lima", "sin fechas futuras"),
        (LIMA_CAPTURE, "Unknown/City", "Zona horaria no válida"),
        (LIMA_CAPTURE.astimezone(UTC), "America/Lima", "no coinciden"),
        (datetime.min.replace(tzinfo=UTC), "America/Lima", "fuera del intervalo"),
    ],
)
def test_stock_capture_validates_the_time_zone_and_its_offset(timestamp, zone, message):
    with pytest.raises(ValidationError, match=message):
        StockUploadMetadata(captured_at=timestamp, timezone=zone)


def test_stock_capture_rejects_a_future_timestamp():
    with pytest.raises(ValidationError, match="sin fechas futuras"):
        StockUploadMetadata(captured_at=datetime.now(UTC) + timedelta(hours=1), timezone="UTC")
