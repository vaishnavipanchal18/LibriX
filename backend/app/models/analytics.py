"""Analytical aggregated tables (schema='analytics')."""

from __future__ import annotations

from datetime import date, datetime, timezone

from sqlalchemy import (
    JSON,
    BigInteger,
    CheckConstraint,
    Date,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from backend.app.database import Base

JSON_TYPE = JSON().with_variant(JSONB(), "postgresql")
BIGINT_PK = BigInteger().with_variant(Integer, "sqlite")


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class HourlyMetric(Base):
    __tablename__ = "hourly_metrics"
    __table_args__ = (
        CheckConstraint("source_mode IN ('HISTORICAL', 'LIVE', 'SIMULATION')", name="hm_source_mode"),
        {"schema": "analytics"},
    )

    metric_hour: Mapped[datetime] = mapped_column(DateTime(timezone=True), primary_key=True)
    source_mode: Mapped[str] = mapped_column(String(32), primary_key=True)
    dataset_id: Mapped[str] = mapped_column(String(100), primary_key=True, default="live")
    library_id: Mapped[str] = mapped_column(String(64), primary_key=True, default="LIB-001")
    event_type: Mapped[str] = mapped_column(String(80), primary_key=True)
    event_count: Mapped[int] = mapped_column(BigInteger, default=0, nullable=False)
    total_quantity: Mapped[int] = mapped_column(BigInteger, default=0, nullable=False)


class DailyMetric(Base):
    __tablename__ = "daily_metrics"
    __table_args__ = (
        CheckConstraint("source_mode IN ('HISTORICAL', 'LIVE', 'SIMULATION')", name="dm_source_mode"),
        Index("ix_daily_metrics_date", "metric_date", "source_mode"),
        {"schema": "analytics"},
    )

    metric_date: Mapped[date] = mapped_column(Date, primary_key=True)
    source_mode: Mapped[str] = mapped_column(String(32), primary_key=True)
    dataset_id: Mapped[str] = mapped_column(String(100), primary_key=True, default="live")
    library_id: Mapped[str] = mapped_column(String(64), primary_key=True, default="LIB-001")
    event_type: Mapped[str] = mapped_column(String(80), primary_key=True)
    event_count: Mapped[int] = mapped_column(BigInteger, default=0, nullable=False)
    total_quantity: Mapped[int] = mapped_column(BigInteger, default=0, nullable=False)


class MonthlyMetric(Base):
    __tablename__ = "monthly_metrics"
    __table_args__ = (
        CheckConstraint("source_mode IN ('HISTORICAL', 'LIVE', 'SIMULATION')", name="mm_source_mode"),
        Index("ix_monthly_metrics_ym", "year_month", "source_mode"),
        {"schema": "analytics"},
    )

    year_month: Mapped[str] = mapped_column(String(7), primary_key=True)
    source_mode: Mapped[str] = mapped_column(String(32), primary_key=True)
    dataset_id: Mapped[str] = mapped_column(String(100), primary_key=True, default="live")
    material_type: Mapped[str] = mapped_column(String(64), primary_key=True, default="ALL")
    event_count: Mapped[int] = mapped_column(BigInteger, default=0, nullable=False)
    total_quantity: Mapped[int] = mapped_column(BigInteger, default=0, nullable=False)


class BookDemand(Base):
    __tablename__ = "book_demand"
    __table_args__ = (
        CheckConstraint("source_mode IN ('HISTORICAL', 'LIVE', 'SIMULATION')", name="bd_source_mode"),
        Index("ix_book_demand_top", "source_mode", "total_checkouts"),
        {"schema": "analytics"},
    )

    book_key: Mapped[str] = mapped_column(String(255), primary_key=True)
    source_mode: Mapped[str] = mapped_column(String(32), primary_key=True)
    dataset_id: Mapped[str] = mapped_column(String(100), primary_key=True, default="live")
    title: Mapped[str] = mapped_column(String(500), nullable=False)
    author: Mapped[str | None] = mapped_column(String(255))
    category: Mapped[str | None] = mapped_column(String(255))
    material_type: Mapped[str | None] = mapped_column(String(64))
    total_checkouts: Mapped[int] = mapped_column(BigInteger, default=0, nullable=False)
    event_count: Mapped[int] = mapped_column(BigInteger, default=0, nullable=False)
    last_activity_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class CategoryMetric(Base):
    __tablename__ = "category_metrics"
    __table_args__ = (
        CheckConstraint("source_mode IN ('HISTORICAL', 'LIVE', 'SIMULATION')", name="cm_source_mode"),
        {"schema": "analytics"},
    )

    category: Mapped[str] = mapped_column(String(255), primary_key=True)
    year_month: Mapped[str] = mapped_column(String(7), primary_key=True)
    source_mode: Mapped[str] = mapped_column(String(32), primary_key=True)
    dataset_id: Mapped[str] = mapped_column(String(100), primary_key=True, default="live")
    total_quantity: Mapped[int] = mapped_column(BigInteger, default=0, nullable=False)
    event_count: Mapped[int] = mapped_column(BigInteger, default=0, nullable=False)


class BranchMetric(Base):
    __tablename__ = "branch_metrics"
    __table_args__ = (
        CheckConstraint("source_mode IN ('HISTORICAL', 'LIVE', 'SIMULATION')", name="bm_source_mode"),
        {"schema": "analytics"},
    )

    branch_name: Mapped[str] = mapped_column(String(200), primary_key=True)
    source_mode: Mapped[str] = mapped_column(String(32), primary_key=True)
    dataset_id: Mapped[str] = mapped_column(String(100), primary_key=True)
    patron_count: Mapped[int] = mapped_column(BigInteger, default=0, nullable=False)
    total_checkouts: Mapped[int] = mapped_column(BigInteger, default=0, nullable=False)
    total_renewals: Mapped[int] = mapped_column(BigInteger, default=0, nullable=False)


class PatronUsageMetric(Base):
    __tablename__ = "patron_usage_metrics"
    __table_args__ = {"schema": "analytics"}

    patron_type: Mapped[str] = mapped_column(String(150), primary_key=True)
    age_range: Mapped[str] = mapped_column(String(80), primary_key=True, default="Unknown")
    dataset_id: Mapped[str] = mapped_column(String(100), primary_key=True)
    patron_count: Mapped[int] = mapped_column(BigInteger, default=0, nullable=False)
    total_checkouts: Mapped[int] = mapped_column(BigInteger, default=0, nullable=False)
    total_renewals: Mapped[int] = mapped_column(BigInteger, default=0, nullable=False)


class InstitutionalStatistic(Base):
    __tablename__ = "institutional_statistics"
    __table_args__ = (
        Index("ix_inst_stats_country_year", "country", "reporting_year"),
        {"schema": "analytics"},
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    dataset_id: Mapped[str] = mapped_column(String(100), nullable=False)
    country: Mapped[str] = mapped_column(String(64), nullable=False)
    region_or_state: Mapped[str] = mapped_column(String(150), nullable=False)
    reporting_year: Mapped[str] = mapped_column(String(32), nullable=False)
    institution_name: Mapped[str | None] = mapped_column(String(255))
    library_count: Mapped[int | None] = mapped_column(Integer)
    visits: Mapped[int | None] = mapped_column(BigInteger)
    circulation: Mapped[int | None] = mapped_column(BigInteger)
    collection_size: Mapped[int | None] = mapped_column(BigInteger)
    metrics_json: Mapped[dict | None] = mapped_column(JSON_TYPE)


class BenchmarkRun(Base):
    __tablename__ = "benchmark_runs"
    __table_args__ = {"schema": "analytics"}

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    run_name: Mapped[str] = mapped_column(String(150), nullable=False)
    workload_type: Mapped[str] = mapped_column(String(64), nullable=False)
    source_mode: Mapped[str] = mapped_column(String(32), default="SIMULATION", nullable=False)
    target_events: Mapped[int] = mapped_column(BigInteger, nullable=False)
    target_rate_per_sec: Mapped[int] = mapped_column(Integer, nullable=False)
    partitions: Mapped[int] = mapped_column(Integer, default=3, nullable=False)
    consumer_count: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    batch_size: Mapped[int] = mapped_column(Integer, default=500, nullable=False)
    status: Mapped[str] = mapped_column(String(32), default="pending", nullable=False)
    published_events: Mapped[int] = mapped_column(BigInteger, default=0, nullable=False)
    processed_events: Mapped[int] = mapped_column(BigInteger, default=0, nullable=False)
    published_eps: Mapped[float | None] = mapped_column(Float)
    processed_eps: Mapped[float | None] = mapped_column(Float)
    p50_latency_ms: Mapped[float | None] = mapped_column(Float)
    p95_latency_ms: Mapped[float | None] = mapped_column(Float)
    p99_latency_ms: Mapped[float | None] = mapped_column(Float)
    error_count: Mapped[int] = mapped_column(BigInteger, default=0, nullable=False)
    duplicate_count: Mapped[int] = mapped_column(BigInteger, default=0, nullable=False)
    duration_seconds: Mapped[float | None] = mapped_column(Float)
    hardware_info: Mapped[dict | None] = mapped_column(JSON_TYPE)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class BenchmarkMeasurement(Base):
    __tablename__ = "benchmark_measurements"
    __table_args__ = {"schema": "analytics"}

    id: Mapped[int] = mapped_column(BIGINT_PK, primary_key=True, autoincrement=True)
    benchmark_run_id: Mapped[int] = mapped_column(
        ForeignKey("analytics.benchmark_runs.id", ondelete="CASCADE"), nullable=False
    )
    measured_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    elapsed_seconds: Mapped[float] = mapped_column(Float, nullable=False)
    published_count: Mapped[int] = mapped_column(BigInteger, nullable=False)
    processed_count: Mapped[int] = mapped_column(BigInteger, nullable=False)
    consumer_lag: Mapped[int] = mapped_column(BigInteger, default=0, nullable=False)
    throughput_eps: Mapped[float] = mapped_column(Float, nullable=False)
    p95_latency_ms: Mapped[float | None] = mapped_column(Float)
