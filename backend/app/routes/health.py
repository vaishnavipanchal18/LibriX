"""Health, readiness, and Prometheus metrics endpoints."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Response
from prometheus_client import CONTENT_TYPE_LATEST, generate_latest
from sqlalchemy import text
from sqlalchemy.orm import Session

from backend.app.config import get_settings
from backend.app.database import get_db

router = APIRouter(tags=["Health & Metrics"])


@router.get("/health/live")
def health_live() -> dict:
    """Liveness probe (does not depend on external DB or Kafka)."""
    settings = get_settings()
    return {
        "status": "ok",
        "service": settings.app_name,
        "deployment_mode": settings.deployment_mode,
    }


@router.get("/health/ready")
def health_ready(db: Session = Depends(get_db)) -> dict:
    """Readiness probe checking PostgreSQL and Kafka broker independently."""
    db_ok = False
    db_error = None
    try:
        db.execute(text("SELECT 1"))
        db_ok = True
    except Exception as exc:
        db_error = str(exc)

    kafka_ok = False
    kafka_error = None
    try:
        from confluent_kafka.admin import AdminClient

        from streaming.topic_config.topics import build_kafka_base_config

        admin = AdminClient(build_kafka_base_config())
        meta = admin.list_topics(timeout=2.0)
        kafka_ok = len(meta.brokers) > 0
    except Exception as exc:
        kafka_error = str(exc)

    return {
        "status": "ready" if db_ok else "degraded",
        "database": {"connected": db_ok, "error": db_error},
        "kafka": {"connected": kafka_ok, "error": kafka_error},
        "note": "Operational library transactions remain valid via PostgreSQL Outbox even if Kafka is temporarily unavailable.",
    }


@router.get("/metrics")
def prometheus_metrics() -> Response:
    """Expose Prometheus metrics for local scraping."""
    return Response(content=generate_latest(), media_type=CONTENT_TYPE_LATEST)
