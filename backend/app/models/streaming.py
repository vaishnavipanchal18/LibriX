"""Streaming, ingestion, replay, and outbox models (schema='streaming')."""

from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import (
    JSON,
    BigInteger,
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from backend.app.database import Base

JSON_TYPE = JSON().with_variant(JSONB(), "postgresql")
BIGINT_PK = BigInteger().with_variant(Integer, "sqlite")


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class DatasetSource(Base):
    __tablename__ = "dataset_sources"
    __table_args__ = {"schema": "streaming"}

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    dataset_key: Mapped[str] = mapped_column(String(100), unique=True, nullable=False)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    publisher: Mapped[str] = mapped_column(String(255), nullable=False)
    source_url: Mapped[str] = mapped_column(Text, nullable=False)
    license: Mapped[str] = mapped_column(String(200), nullable=False)
    reporting_period: Mapped[str | None] = mapped_column(String(120))
    filename: Mapped[str] = mapped_column(String(255), nullable=False)
    file_size_bytes: Mapped[int | None] = mapped_column(BigInteger)
    sha256_checksum: Mapped[str | None] = mapped_column(String(64))
    verified_row_count: Mapped[int | None] = mapped_column(BigInteger)
    schema_summary: Mapped[dict | None] = mapped_column(JSON_TYPE)
    data_quality_summary: Mapped[dict | None] = mapped_column(JSON_TYPE)
    limitations: Mapped[str | None] = mapped_column(Text)
    last_inspected_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class IngestionJob(Base):
    __tablename__ = "ingestion_jobs"
    __table_args__ = (
        CheckConstraint("mode IN ('HISTORICAL', 'LIVE', 'SIMULATION')", name="ingest_mode"),
        CheckConstraint(
            "status IN ('pending', 'running', 'paused', 'completed', 'cancelled', 'failed')",
            name="ingest_status",
        ),
        {"schema": "streaming"},
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    dataset_source_id: Mapped[int] = mapped_column(
        ForeignKey("streaming.dataset_sources.id", ondelete="CASCADE"), nullable=False
    )
    mode: Mapped[str] = mapped_column(String(32), default="HISTORICAL", nullable=False)
    status: Mapped[str] = mapped_column(String(32), default="pending", nullable=False)
    chunk_size: Mapped[int] = mapped_column(Integer, default=5000, nullable=False)
    row_limit: Mapped[int | None] = mapped_column(Integer)
    total_rows: Mapped[int] = mapped_column(BigInteger, default=0, nullable=False)
    processed_rows: Mapped[int] = mapped_column(BigInteger, default=0, nullable=False)
    rejected_rows: Mapped[int] = mapped_column(BigInteger, default=0, nullable=False)
    last_processed_offset: Mapped[int] = mapped_column(BigInteger, default=0, nullable=False)
    error_message: Mapped[str | None] = mapped_column(Text)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_by: Mapped[int | None] = mapped_column(ForeignKey("operations.users.id"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class ReplayJob(Base):
    __tablename__ = "replay_jobs"
    __table_args__ = (
        CheckConstraint("mode IN ('HISTORICAL', 'SIMULATION')", name="replay_mode"),
        CheckConstraint(
            "status IN ('pending', 'running', 'paused', 'completed', 'stopped', 'failed')",
            name="replay_status",
        ),
        {"schema": "streaming"},
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    dataset_source_id: Mapped[int] = mapped_column(
        ForeignKey("streaming.dataset_sources.id", ondelete="CASCADE"), nullable=False
    )
    topic: Mapped[str] = mapped_column(String(120), default="library.historical.v1", nullable=False)
    mode: Mapped[str] = mapped_column(String(32), default="HISTORICAL", nullable=False)
    status: Mapped[str] = mapped_column(String(32), default="pending", nullable=False)
    target_rate_per_sec: Mapped[int] = mapped_column(Integer, default=500, nullable=False)
    row_limit: Mapped[int | None] = mapped_column(Integer)
    date_from: Mapped[str | None] = mapped_column(String(32))
    date_to: Mapped[str | None] = mapped_column(String(32))
    events_published: Mapped[int] = mapped_column(BigInteger, default=0, nullable=False)
    events_failed: Mapped[int] = mapped_column(BigInteger, default=0, nullable=False)
    last_row_index: Mapped[int] = mapped_column(BigInteger, default=0, nullable=False)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_by: Mapped[int | None] = mapped_column(ForeignKey("operations.users.id"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class OutboxEvent(Base):
    __tablename__ = "outbox_events"
    __table_args__ = (
        CheckConstraint("publish_status IN ('pending', 'published', 'failed')", name="outbox_status"),
        Index("ix_outbox_pending", "publish_status", "created_at"),
        {"schema": "streaming"},
    )

    id: Mapped[int] = mapped_column(BIGINT_PK, primary_key=True, autoincrement=True)
    event_id: Mapped[str] = mapped_column(String(128), unique=True, nullable=False)
    topic: Mapped[str] = mapped_column(String(120), nullable=False)
    partition_key: Mapped[str] = mapped_column(String(128), nullable=False)
    event_type: Mapped[str] = mapped_column(String(80), nullable=False)
    payload: Mapped[dict] = mapped_column(JSON_TYPE, nullable=False)
    publish_status: Mapped[str] = mapped_column(String(32), default="pending", nullable=False)
    retry_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    last_error: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class RawEvent(Base):
    __tablename__ = "raw_events"
    __table_args__ = (
        CheckConstraint("source_mode IN ('HISTORICAL', 'LIVE', 'SIMULATION')", name="raw_source_mode"),
        Index("ix_raw_events_time", "event_time"),
        Index("ix_raw_events_mode_type", "source_mode", "event_type"),
        {"schema": "streaming"},
    )

    id: Mapped[int] = mapped_column(BIGINT_PK, primary_key=True, autoincrement=True)
    event_id: Mapped[str] = mapped_column(String(128), unique=True, nullable=False)
    schema_version: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    event_type: Mapped[str] = mapped_column(String(80), nullable=False)
    event_time: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    ingested_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    source_mode: Mapped[str] = mapped_column(String(32), nullable=False)
    dataset_id: Mapped[str | None] = mapped_column(String(100))
    library_id: Mapped[str | None] = mapped_column(String(64))
    book_id: Mapped[str | None] = mapped_column(String(128))
    member_id: Mapped[str | None] = mapped_column(String(128))
    category: Mapped[str | None] = mapped_column(String(255))
    quantity: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    kafka_topic: Mapped[str | None] = mapped_column(String(120))
    kafka_partition: Mapped[int | None] = mapped_column(Integer)
    kafka_offset: Mapped[int | None] = mapped_column(BigInteger)
    payload: Mapped[dict] = mapped_column(JSON_TYPE, nullable=False)


class ProcessedEvent(Base):
    __tablename__ = "processed_events"
    __table_args__ = {"schema": "streaming"}

    event_id: Mapped[str] = mapped_column(String(128), primary_key=True)
    consumer_group: Mapped[str] = mapped_column(String(120), primary_key=True)
    topic: Mapped[str] = mapped_column(String(120), nullable=False)
    kafka_partition: Mapped[int | None] = mapped_column(Integer)
    kafka_offset: Mapped[int | None] = mapped_column(BigInteger)
    processed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class RejectedEvent(Base):
    __tablename__ = "rejected_events"
    __table_args__ = {"schema": "streaming"}

    id: Mapped[int] = mapped_column(BIGINT_PK, primary_key=True, autoincrement=True)
    event_id: Mapped[str | None] = mapped_column(String(128))
    source_mode: Mapped[str | None] = mapped_column(String(32))
    dataset_id: Mapped[str | None] = mapped_column(String(100))
    reason: Mapped[str] = mapped_column(Text, nullable=False)
    raw_payload: Mapped[dict | None] = mapped_column(JSON_TYPE)
    routed_to_dlq: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class ProcessingCheckpoint(Base):
    __tablename__ = "processing_checkpoints"
    __table_args__ = {"schema": "streaming"}

    checkpoint_key: Mapped[str] = mapped_column(String(150), primary_key=True)
    consumer_group: Mapped[str] = mapped_column(String(120), nullable=False)
    topic: Mapped[str] = mapped_column(String(120), nullable=False)
    kafka_partition: Mapped[int] = mapped_column(Integer, nullable=False)
    last_offset: Mapped[int] = mapped_column(BigInteger, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)
