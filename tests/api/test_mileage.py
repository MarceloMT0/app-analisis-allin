from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from uuid import uuid4

from allin_persistence import CalculationRun, ImportBatch, ImportedOdometerReading, ImportedVehicle
from test_compatibility_api import db as db
from test_compatibility_api import request

BASE = "/analisis/kilometraje"


def add_publication(session, batch_id, published_at):
    run = CalculationRun(
        batch_id=batch_id,
        calculation_type="preventive_status",
        status="published",
        rules_version="test",
        operations_cutoff_at=published_at,
        published_at=published_at,
    )
    session.add(run)
    session.flush()
    return run.id


def add_reading(session, batch_id, padron, day, distance, row_number):
    session.add(
        ImportedOdometerReading(
            batch_id=batch_id,
            padron=padron,
            reading_date=date(2026, 10, day),
            distance_km=Decimal(distance),
            source_row_number=row_number,
        )
    )


def test_mileage_filters_and_daily_history(db):
    factory, _, batch = db
    with factory() as session:
        calculation = add_publication(session, batch, datetime.now(UTC))
        for padron in range(800, 831):
            session.add(
                ImportedVehicle(
                    batch_id=batch,
                    padron=str(padron),
                    family="VW" if padron < 820 else "AG",
                    source_row_number=padron,
                )
            )
        for day in range(1, 12):
            add_reading(session, batch, "805", day, "100.125", day + 10)
        session.add(ImportedVehicle(batch_id=batch, padron="999", family="", source_row_number=999))
        add_reading(session, batch, "805", 11, "-125.250", 22)
        add_reading(session, batch, "814", 10, "0", 23)
        add_reading(session, batch, "820", 11, "17", 24)
        session.commit()

    pinned = {"calculation_id": str(calculation)}
    result = request("GET", BASE, params=pinned)
    assert result.status_code == 200, result.text
    first = result.json()
    assert first["total"] == 39
    assert first["families"] == ["AG", "MISMA FAMILIA", "VW"]
    assert len(first["items"]) == 25
    assert len(request("GET", BASE, params={**pinned, "offset": 25}).json()["items"]) == 14
    empty_page = request("GET", BASE, params={**pinned, "query": "ausente"}).json()
    assert empty_page["total"] == 0 and empty_page["items"] == []
    negative = request(
        "GET", BASE, params={**pinned, "query": "8*5", "observation": "negative"}
    ).json()
    assert negative["total"] == 1
    assert negative["items"][0]["distance_km"] == -25.125
    assert negative["items"][0]["accumulated_km"] == 976.125
    previous = request("GET", BASE, params={**pinned, "observation": "behind"}).json()
    assert previous["latest_reading_date"] == "2026-10-11"
    assert [(row["padron"], row["accumulated_km"]) for row in previous["items"]] == [("814", 0)]
    assert request("GET", BASE, params={**pinned, "observation": "missing"}).json()["total"] == 36
    exact_day = request(
        "GET",
        BASE,
        params={**pinned, "date_from": "2026-10-11", "date_to": "2026-10-11", "family": "AG"},
    ).json()
    assert [row["padron"] for row in exact_day["items"]] == ["820"]

    detail = request("GET", f"{BASE}/805", params=pinned).json()
    assert detail["total"] == 11
    assert detail["accumulated_km"] == 976.125
    assert detail["items"][0]["source_rows"] == [
        {"row_number": 21, "distance_km": 100.125},
        {"row_number": 22, "distance_km": -125.250},
    ]
    older = request("GET", f"{BASE}/805", params={**pinned, "offset": 10}).json()
    assert older["items"][0]["accumulated_km"] == 100.125
    assert older["accumulated_km"] == detail["accumulated_km"]
    empty = request("GET", f"{BASE}/806", params=pinned).json()
    assert empty["items"] == [] and empty["accumulated_km"] is None


def test_mileage_keeps_pinned_batch_and_validates_inputs(db):
    factory, _, batch = db
    now = datetime.now(UTC)
    with factory() as session:
        old = add_publication(session, batch, now)
        add_reading(session, batch, "1", 10, "150", 3)
        other = ImportBatch(
            id=uuid4(),
            batch_key="NEW",
            source_path="private",
            status="published",
            source_created_at=now,
            published_at=now + timedelta(days=1),
            manifest={},
        )
        session.add(other)
        session.flush()
        new = add_publication(session, other.id, other.published_at)
        session.add(
            ImportedVehicle(batch_id=other.id, padron="1", family="OTRO LOTE", source_row_number=2)
        )
        add_reading(session, other.id, "1", 11, "500", 3)
        session.commit()

    assert request("GET", BASE).json()["calculation_id"] == str(new)
    pinned = {"calculation_id": str(old)}
    original = request("GET", BASE, params=pinned).json()
    assert original["items"][0]["accumulated_km"] == 150
    assert original["families"] == ["MISMA FAMILIA"]
    assert request("GET", f"{BASE}/1", params=pinned).json()["accumulated_km"] == 150
    assert request("GET", f"{BASE}/missing", params=pinned).status_code == 404
    assert request("GET", BASE, params={"calculation_id": str(uuid4())}).status_code == 404
    assert request("GET", BASE, params={"calculation_id": "bad"}).status_code == 422
    assert (
        request(
            "GET", BASE, params={"date_from": "2026-10-12", "date_to": "2026-10-11"}
        ).status_code
        == 422
    )
