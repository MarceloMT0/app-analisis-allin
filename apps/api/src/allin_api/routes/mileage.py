"""Consult the normalized daily mileage of the fleet in an immutable import batch."""

from collections import defaultdict
from datetime import date
from typing import Annotated
from uuid import UUID

from allin_contracts.mileage import (
    MileageDay,
    MileageHistory,
    MileageObservation,
    MileagePage,
    MileageSourceRow,
    MileageVehicle,
)
from allin_imports.source_specs import PREVENTIVOS_SOURCE_SPECS
from allin_persistence import ImportedOdometerReading, ImportedVehicle
from allin_persistence.text_search import search_fields_condition
from fastapi import APIRouter, Depends, HTTPException, Path, Query
from pydantic import Field
from sqlalchemy import case, func, select
from sqlalchemy.orm import Session

from allin_api.database import get_session
from allin_api.published_cache import cached_publication_read
from allin_api.published_context import preventive_publication

router = APIRouter(prefix="/analisis/kilometraje", tags=["analisis"])
DatabaseSession = Annotated[Session, Depends(get_session)]
SOURCE = next(spec for spec in PREVENTIVOS_SOURCE_SPECS if spec.alias == "Kilometraje")


def _vehicle_mileage(session, batch_id):
    vehicle = ImportedVehicle
    reading = ImportedOdometerReading
    # The existing (batch, padron, date) index resolves the last day of each vehicle.
    latest = (
        select(
            vehicle.padron,
            vehicle.family,
            select(reading.reading_date)
            .where(reading.batch_id == batch_id, reading.padron == vehicle.padron)
            .order_by(reading.reading_date.desc())
            .limit(1)
            .scalar_subquery()
            .label("reading_date"),
        )
        .where(vehicle.batch_id == batch_id)
        .cte("latest_mileage")
    )
    latest_reading_date = session.scalar(select(func.max(latest.c.reading_date)))
    daily_distance = (
        select(func.sum(reading.distance_km))
        .where(
            reading.batch_id == batch_id,
            reading.padron == latest.c.padron,
            reading.reading_date == latest.c.reading_date,
        )
        .scalar_subquery()
    )
    observation_cases = [
        (latest.c.reading_date.is_(None), "missing"),
        (daily_distance < 0, "negative"),
    ]
    if latest_reading_date is not None:
        observation_cases.append((latest.c.reading_date < latest_reading_date, "behind"))
    summaries = select(
        latest,
        daily_distance.label("distance_km"),
        case(*observation_cases, else_="current").label("observation"),
    )
    return summaries, latest_reading_date


def _filter_mileage(summaries, query, family, date_from, date_to):
    latest = summaries.selected_columns
    if query.strip():
        summaries = summaries.where(search_fields_condition([latest.padron], query))
    if family:
        summaries = summaries.where(latest.family.in_(family))
    if date_from:
        summaries = summaries.where(latest.reading_date >= date_from)
    if date_to:
        summaries = summaries.where(latest.reading_date <= date_to)
    return summaries


@router.get("", response_model=MileagePage)
@cached_publication_read
def mileage_page(
    session: DatabaseSession,
    calculation_id: UUID | None = None,
    query: Annotated[str, Query(max_length=100)] = "",
    family: Annotated[
        list[Annotated[str, Field(max_length=200)]] | None, Query(max_length=100)
    ] = None,
    observation: MileageObservation | None = None,
    date_from: date | None = None,
    date_to: date | None = None,
    offset: Annotated[int, Query(ge=0)] = 0,
    limit: Annotated[int, Query(ge=1, le=100)] = 25,
) -> MileagePage:
    if date_from and date_to and date_from > date_to:
        raise HTTPException(422, "La fecha inicial no puede ser posterior a la fecha final.")
    batch, run = preventive_publication(session, calculation_id)
    vehicle = ImportedVehicle
    reading = ImportedOdometerReading
    summaries, latest_reading_date = _vehicle_mileage(session, batch.id)
    summaries = _filter_mileage(summaries, query, family, date_from, date_to)
    filtered = summaries.subquery()
    selection = select(filtered)
    if observation:
        selection = selection.where(filtered.c.observation == observation)
    total = session.scalar(select(func.count()).select_from(selection.subquery())) or 0
    rows = (
        session.execute(
            selection.order_by(func.length(filtered.c.padron), filtered.c.padron)
            .offset(offset)
            .limit(limit)
        )
        .mappings()
        .all()
    )
    padrones = [row["padron"] for row in rows if row["reading_date"] is not None]
    # Compute accumulated mileage only for the requested page, in one query.
    totals = (
        dict(
            session.execute(
                select(reading.padron, func.sum(reading.distance_km))
                .where(reading.batch_id == batch.id, reading.padron.in_(padrones))
                .group_by(reading.padron)
            ).all()
        )
        if padrones
        else {}
    )
    families = list(
        session.scalars(
            select(vehicle.family)
            .where(vehicle.batch_id == batch.id, vehicle.family.is_not(None), vehicle.family != "")
            .distinct()
            .order_by(vehicle.family)
        )
    )
    return MileagePage(
        calculation_id=run.id,
        latest_reading_date=latest_reading_date,
        items=[MileageVehicle(**row, accumulated_km=totals.get(row["padron"])) for row in rows],
        families=families,
        total=total,
        offset=offset,
        limit=limit,
    )


@router.get("/{padron}", response_model=MileageHistory)
def mileage_history(
    session: DatabaseSession,
    padron: Annotated[str, Path(min_length=1, max_length=50)],
    calculation_id: UUID,
    offset: Annotated[int, Query(ge=0)] = 0,
    limit: Annotated[int, Query(ge=1, le=50)] = 10,
) -> MileageHistory:
    batch, run = preventive_publication(session, calculation_id)
    vehicle = session.scalar(
        select(ImportedVehicle).where(
            ImportedVehicle.batch_id == batch.id, ImportedVehicle.padron == padron
        )
    )
    if vehicle is None:
        raise HTTPException(404, "El padrón no pertenece a esta publicación.")
    reading = ImportedOdometerReading
    scope = (reading.batch_id == batch.id, reading.padron == padron)
    daily = (
        select(reading.reading_date, func.sum(reading.distance_km).label("distance_km"))
        .where(*scope)
        .group_by(reading.reading_date)
        .subquery()
    )
    total, latest, accumulated = session.execute(
        select(func.count(), func.max(daily.c.reading_date), func.sum(daily.c.distance_km))
    ).one()
    rows = (
        session.execute(
            select(
                daily,
                func.sum(daily.c.distance_km)
                .over(order_by=daily.c.reading_date)
                .label("accumulated_km"),
            )
            .order_by(daily.c.reading_date.desc())
            .offset(offset)
            .limit(limit)
        )
        .mappings()
        .all()
    )
    sources = defaultdict(list)
    if rows:
        for reading_date, row_number, distance_km in session.execute(
            select(reading.reading_date, reading.source_row_number, reading.distance_km)
            .where(*scope, reading.reading_date.in_([row["reading_date"] for row in rows]))
            .order_by(reading.reading_date, reading.source_row_number)
        ):
            sources[reading_date].append(
                MileageSourceRow(row_number=row_number, distance_km=distance_km)
            )
    return MileageHistory(
        calculation_id=run.id,
        batch_key=batch.batch_key,
        source_file=SOURCE.file_name,
        source_table=SOURCE.table_name,
        padron=padron,
        family=vehicle.family,
        latest_reading_date=latest,
        accumulated_km=accumulated,
        items=[MileageDay(**row, source_rows=sources[row["reading_date"]]) for row in rows],
        total=total,
        offset=offset,
        limit=limit,
    )
