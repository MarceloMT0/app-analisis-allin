"""Office accounts, immutable captures and stock; independent of calculation rules."""

from datetime import date, datetime
from decimal import Decimal
from uuid import UUID, uuid4

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Integer,
    Numeric,
    String,
    Text,
    Uuid,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column

from allin_persistence.models import BIGINT_ID, JSON_DOCUMENT, Base


class LocalAccount(Base):
    __tablename__ = "local_accounts"
    __table_args__ = (CheckConstraint("role IN ('admin', 'viewer')", name="ck_account_role"),)
    actor_id: Mapped[UUID] = mapped_column(ForeignKey("actors.id"), primary_key=True)
    username: Mapped[str] = mapped_column(String(80), unique=True)
    password_hash: Mapped[str] = mapped_column(Text)
    role: Mapped[str] = mapped_column(String(12))
    active: Mapped[bool] = mapped_column(Boolean, default=True)
    failures: Mapped[int] = mapped_column(Integer, default=0)
    locked_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class LoginSession(Base):
    __tablename__ = "login_sessions"
    token_hash: Mapped[str] = mapped_column(String(64), primary_key=True)
    actor_id: Mapped[UUID] = mapped_column(ForeignKey("local_accounts.actor_id"), index=True)
    csrf_token: Mapped[str] = mapped_column(String(64))
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)


class SourceCapture(Base):
    __tablename__ = "source_captures"
    __table_args__ = (
        CheckConstraint("source IN ('kilometraje', 'salidas', 'stock')", name="ck_capture_source"),
    )
    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    identity: Mapped[str] = mapped_column(String(64), unique=True)
    source: Mapped[str] = mapped_column(String(20), index=True)
    target_day: Mapped[date] = mapped_column(Date, index=True)
    captured_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    status: Mapped[str] = mapped_column(String(30), index=True, default="verified")
    manifest: Mapped[dict] = mapped_column(JSON_DOCUMENT)
    packet_path: Mapped[str] = mapped_column(Text)
    job_id: Mapped[UUID | None] = mapped_column(ForeignKey("excel_import_jobs.id"), index=True)
    error: Mapped[str | None] = mapped_column(Text)
    loaded_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class StockSnapshot(Base):
    __tablename__ = "stock_snapshots"
    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    capture_id: Mapped[UUID] = mapped_column(ForeignKey("source_captures.id"), unique=True)
    captured_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    row_count: Mapped[int] = mapped_column(Integer)
    original_sha256: Mapped[str] = mapped_column(String(64))
    headers: Mapped[list] = mapped_column(JSON_DOCUMENT)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class StockRow(Base):
    __tablename__ = "stock_rows"
    snapshot_id: Mapped[UUID] = mapped_column(ForeignKey("stock_snapshots.id"), primary_key=True)
    row_number: Mapped[int] = mapped_column(BIGINT_ID, primary_key=True)
    quantity: Mapped[Decimal] = mapped_column(Numeric())
    payload: Mapped[dict] = mapped_column(JSON_DOCUMENT)
