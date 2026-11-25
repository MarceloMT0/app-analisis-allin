"""Independent stock capture metadata; scope is an explicit operator declaration."""

from datetime import UTC, datetime, timedelta
from typing import Literal
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from pydantic import BaseModel, ConfigDict, Field, model_validator


class StockScope(BaseModel):
    model_config = ConfigDict(extra="forbid")
    kind: Literal["all", "warehouse", "partial"] = "all"
    warehouse: str = Field("", max_length=200)

    @model_validator(mode="after")
    def valid(self):
        if self.kind == "warehouse" and not self.warehouse.strip():
            raise ValueError("Indica el depósito completo.")
        if self.kind == "all" and self.warehouse:
            raise ValueError("Todos los depósitos no admite un depósito específico.")
        return self


class StockUploadMetadata(BaseModel):
    model_config = ConfigDict(extra="forbid")
    captured_at: datetime
    timezone: str = Field("America/Lima", max_length=100)
    scope: StockScope = Field(default_factory=StockScope)

    @model_validator(mode="after")
    def valid(self):
        if self.captured_at.tzinfo is None or self.captured_at > datetime.now(UTC) + timedelta(
            minutes=5
        ):
            raise ValueError("Indica fecha y hora reales con zona horaria, sin fechas futuras.")
        try:
            zone = ZoneInfo(self.timezone)
        except (ZoneInfoNotFoundError, ValueError):
            raise ValueError("Zona horaria no válida.") from None
        try:
            zone_offset = self.captured_at.astimezone(zone).utcoffset()
        except OverflowError:
            raise ValueError("La captura está fuera del intervalo admitido para su zona.") from None
        if self.captured_at.utcoffset() != zone_offset:
            raise ValueError("La zona horaria y el desplazamiento de la captura no coinciden.")
        return self
