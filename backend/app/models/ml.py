"""Machine Learning registry, training runs, predictions, and recommendations (schema='ml')."""

from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import (
    JSON,
    BigInteger,
    Boolean,
    CheckConstraint,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from backend.app.database import Base

JSON_TYPE = JSON().with_variant(JSONB(), "postgresql")
BIGINT_PK = BigInteger().with_variant(Integer, "sqlite")


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class MLModel(Base):
    __tablename__ = "ml_models"
    __table_args__ = (
        UniqueConstraint("model_name", "version", name="uq_ml_model_name_version"),
        {"schema": "ml"},
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    model_name: Mapped[str] = mapped_column(String(150), nullable=False)
    task_type: Mapped[str] = mapped_column(String(80), nullable=False)
    algorithm: Mapped[str] = mapped_column(String(120), nullable=False)
    version: Mapped[str] = mapped_column(String(64), nullable=False)
    dataset_source: Mapped[str] = mapped_column(String(150), nullable=False)
    split_strategy: Mapped[str] = mapped_column(String(120), nullable=False)
    train_ratio: Mapped[float] = mapped_column(Float, default=0.75, nullable=False)
    test_ratio: Mapped[float] = mapped_column(Float, default=0.25, nullable=False)
    random_seed: Mapped[int | None] = mapped_column(Integer)
    artifact_path: Mapped[str | None] = mapped_column(Text)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class MLTrainingRun(Base):
    __tablename__ = "ml_training_runs"
    __table_args__ = {"schema": "ml"}

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    model_id: Mapped[int] = mapped_column(ForeignKey("ml.ml_models.id", ondelete="CASCADE"), nullable=False)
    train_record_count: Mapped[int] = mapped_column(Integer, nullable=False)
    test_record_count: Mapped[int] = mapped_column(Integer, nullable=False)
    train_period: Mapped[str | None] = mapped_column(String(120))
    test_period: Mapped[str | None] = mapped_column(String(120))
    hyperparameters: Mapped[dict | None] = mapped_column(JSON_TYPE)
    features_used: Mapped[list | dict | None] = mapped_column(JSON_TYPE)
    status: Mapped[str] = mapped_column(String(32), default="completed", nullable=False)
    trained_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class MLEvaluationMetric(Base):
    __tablename__ = "ml_evaluation_metrics"
    __table_args__ = {"schema": "ml"}

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    training_run_id: Mapped[int] = mapped_column(
        ForeignKey("ml.ml_training_runs.id", ondelete="CASCADE"), nullable=False
    )
    metric_name: Mapped[str] = mapped_column(String(64), nullable=False)
    metric_value: Mapped[float] = mapped_column(Float, nullable=False)
    split_name: Mapped[str] = mapped_column(String(32), default="test_25", nullable=False)


class Prediction(Base):
    __tablename__ = "predictions"
    __table_args__ = (
        CheckConstraint("prediction_kind IN ('test_eval', 'future_forecast')", name="pred_kind"),
        Index("ix_predictions_model_kind", "model_id", "prediction_kind", "forecast_date"),
        {"schema": "ml"},
    )

    id: Mapped[int] = mapped_column(BIGINT_PK, primary_key=True, autoincrement=True)
    model_id: Mapped[int] = mapped_column(ForeignKey("ml.ml_models.id", ondelete="CASCADE"), nullable=False)
    series_key: Mapped[str] = mapped_column(String(150), nullable=False)
    forecast_date: Mapped[str] = mapped_column(String(32), nullable=False)
    actual_value: Mapped[float | None] = mapped_column(Float)
    predicted_value: Mapped[float] = mapped_column(Float, nullable=False)
    lower_bound: Mapped[float | None] = mapped_column(Float)
    upper_bound: Mapped[float | None] = mapped_column(Float)
    prediction_kind: Mapped[str] = mapped_column(String(32), nullable=False)
    horizon_months: Mapped[int | None] = mapped_column(Integer)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class Recommendation(Base):
    __tablename__ = "recommendations"
    __table_args__ = (
        CheckConstraint("rec_type IN ('similar_book', 'purchase_order', 'popular_fallback')", name="rec_type"),
        {"schema": "ml"},
    )

    id: Mapped[int] = mapped_column(BIGINT_PK, primary_key=True, autoincrement=True)
    rec_type: Mapped[str] = mapped_column(String(64), nullable=False)
    book_id: Mapped[int | None] = mapped_column(ForeignKey("operations.books.id", ondelete="CASCADE"))
    target_book_id: Mapped[int | None] = mapped_column(ForeignKey("operations.books.id", ondelete="CASCADE"))
    score: Mapped[float] = mapped_column(Float, nullable=False)
    reason: Mapped[str] = mapped_column(Text, nullable=False)
    metadata_json: Mapped[dict | None] = mapped_column("metadata", JSON_TYPE)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class DetectedAnomaly(Base):
    __tablename__ = "detected_anomalies"
    __table_args__ = (
        Index("ix_anomalies_period", "period", "split_name"),
        {"schema": "ml"},
    )

    id: Mapped[int] = mapped_column(BIGINT_PK, primary_key=True, autoincrement=True)
    model_id: Mapped[int | None] = mapped_column(ForeignKey("ml.ml_models.id", ondelete="SET NULL"))
    series_key: Mapped[str] = mapped_column(String(150), nullable=False)
    period: Mapped[str] = mapped_column(String(32), nullable=False)
    observed_value: Mapped[float] = mapped_column(Float, nullable=False)
    expected_value: Mapped[float | None] = mapped_column(Float)
    anomaly_score: Mapped[float] = mapped_column(Float, nullable=False)
    split_name: Mapped[str] = mapped_column(String(32), default="test_25", nullable=False)
    is_injected_test: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    explanation: Mapped[str | None] = mapped_column(Text)
    detected_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
