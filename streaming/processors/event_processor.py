"""Idempotent stream event validator, dead-letter router, and analytics aggregator."""

from __future__ import annotations

import json
import logging
import time
from datetime import datetime, timezone
from typing import Any

from pydantic import ValidationError
from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.app.metrics import (
    KAFKA_DEAD_LETTER_TOTAL,
    KAFKA_EVENT_PROCESSING_LATENCY,
    KAFKA_EVENTS_PROCESSED,
)
from backend.app.models.analytics import (
    BookDemand,
    CategoryMetric,
    DailyMetric,
    HourlyMetric,
    MonthlyMetric,
)
from backend.app.models.streaming import (
    ProcessedEvent,
    ProcessingCheckpoint,
    RawEvent,
    RejectedEvent,
)
from streaming.schemas.event_schema import LibraryEvent
from streaming.topic_config.topics import get_topic_names

logger = logging.getLogger("librix.stream.processor")


def _upsert_hourly(db: Session, evt: LibraryEvent) -> None:
    metric_hour = evt.event_time.astimezone(timezone.utc).replace(minute=0, second=0, microsecond=0)
    dataset_id = evt.dataset_id or "live"
    lib_id = evt.library_id or "LIB-001"

    row = db.get(
        HourlyMetric,
        (metric_hour, evt.source, dataset_id, lib_id, evt.event_type),
    )
    if row:
        row.event_count += 1
        row.total_quantity += evt.quantity
    else:
        db.add(
            HourlyMetric(
                metric_hour=metric_hour,
                source_mode=evt.source,
                dataset_id=dataset_id,
                library_id=lib_id,
                event_type=evt.event_type,
                event_count=1,
                total_quantity=evt.quantity,
            )
        )


def _upsert_daily(db: Session, evt: LibraryEvent) -> None:
    metric_date = evt.event_time.astimezone(timezone.utc).date()
    dataset_id = evt.dataset_id or "live"
    lib_id = evt.library_id or "LIB-001"

    row = db.get(
        DailyMetric,
        (metric_date, evt.source, dataset_id, lib_id, evt.event_type),
    )
    if row:
        row.event_count += 1
        row.total_quantity += evt.quantity
    else:
        db.add(
            DailyMetric(
                metric_date=metric_date,
                source_mode=evt.source,
                dataset_id=dataset_id,
                library_id=lib_id,
                event_type=evt.event_type,
                event_count=1,
                total_quantity=evt.quantity,
            )
        )


def _upsert_monthly(db: Session, evt: LibraryEvent) -> None:
    ym = evt.event_time.astimezone(timezone.utc).strftime("%Y-%m")
    dataset_id = evt.dataset_id or "live"
    mat_type = (evt.material_type or "BOOK").upper()[:64]

    row = db.get(MonthlyMetric, (ym, evt.source, dataset_id, mat_type))
    if row:
        row.event_count += 1
        row.total_quantity += evt.quantity
    else:
        db.add(
            MonthlyMetric(
                year_month=ym,
                source_mode=evt.source,
                dataset_id=dataset_id,
                material_type=mat_type,
                event_count=1,
                total_quantity=evt.quantity,
            )
        )


def _upsert_book_demand(db: Session, evt: LibraryEvent) -> None:
    if not evt.title and not evt.book_id:
        return
    book_key = (evt.book_id or evt.title or "unknown")[:255]
    dataset_id = evt.dataset_id or "live"
    title = (evt.title or evt.book_id or "Unknown Title")[:500]

    row = db.get(BookDemand, (book_key, evt.source, dataset_id))
    if row:
        row.total_checkouts += evt.quantity
        row.event_count += 1
        row.last_activity_at = evt.event_time
    else:
        db.add(
            BookDemand(
                book_key=book_key,
                source_mode=evt.source,
                dataset_id=dataset_id,
                title=title,
                author=(evt.author or "")[:255] or None,
                category=(evt.category or "General")[:255],
                material_type=(evt.material_type or "BOOK")[:64],
                total_checkouts=evt.quantity,
                event_count=1,
                last_activity_at=evt.event_time,
            )
        )


def _upsert_category(db: Session, evt: LibraryEvent) -> None:
    category = (evt.category or "General").strip()[:255] or "General"
    ym = evt.event_time.astimezone(timezone.utc).strftime("%Y-%m")
    dataset_id = evt.dataset_id or "live"

    row = db.get(CategoryMetric, (category, ym, evt.source, dataset_id))
    if row:
        row.total_quantity += evt.quantity
        row.event_count += 1
    else:
        db.add(
            CategoryMetric(
                category=category,
                year_month=ym,
                source_mode=evt.source,
                dataset_id=dataset_id,
                total_quantity=evt.quantity,
                event_count=1,
            )
        )


def _record_rejection(
    db: Session,
    raw_bytes: bytes,
    reason: str,
    dlq_producer: Any | None = None,
) -> None:
    KAFKA_DEAD_LETTER_TOTAL.inc()
    try:
        raw_obj = json.loads(raw_bytes.decode("utf-8", errors="replace"))
        if not isinstance(raw_obj, dict):
            raw_obj = {"raw": str(raw_obj)}
    except Exception:
        raw_obj = {"raw_text": raw_bytes.decode("utf-8", errors="replace")[:2000]}

    routed = False
    if dlq_producer is not None:
        try:
            dlq_topic = get_topic_names()["dead_letter"]
            dlq_payload = {
                "failed_at": datetime.now(timezone.utc).isoformat(),
                "reason": reason,
                "original_payload": raw_obj,
            }
            dlq_producer.publish(
                topic=dlq_topic,
                key=str(raw_obj.get("event_id", "invalid")),
                payload=dlq_payload,
            )
            dlq_producer.flush(timeout=2.0)
            routed = True
        except Exception as exc:
            logger.error("Failed to route message to DLQ: %s", exc)

    db.add(
        RejectedEvent(
            event_id=str(raw_obj.get("event_id", ""))[:128] or None,
            source_mode=str(raw_obj.get("source", ""))[:32] or None,
            dataset_id=str(raw_obj.get("dataset_id", ""))[:100] or None,
            reason=reason[:1000],
            raw_payload=raw_obj,
            routed_to_dlq=routed,
        )
    )
    db.commit()


def process_raw_message(
    db: Session,
    raw_bytes: bytes,
    consumer_group: str,
    topic: str,
    partition: int | None = None,
    offset: int | None = None,
    dlq_producer: Any | None = None,
) -> tuple[bool, str]:
    """
    Validate, deduplicate, and aggregate one Kafka message into PostgreSQL.
    Returns (success_or_skipped, status_code).
    """
    start = time.perf_counter()

    try:
        payload_dict = json.loads(raw_bytes.decode("utf-8"))
        if not isinstance(payload_dict, dict):
            raise ValueError("Payload must be a JSON object")
        evt = LibraryEvent.model_validate(payload_dict)
    except (UnicodeDecodeError, json.JSONDecodeError, ValidationError, ValueError) as exc:
        _record_rejection(db, raw_bytes, f"Schema validation failed: {exc}", dlq_producer)
        return False, "rejected_to_dlq"

    # Idempotency check: prevent double counting on at-least-once redelivery
    already_done = db.get(ProcessedEvent, (evt.event_id, consumer_group))
    if already_done is not None:
        return True, "duplicate_skipped"

    if not db.scalar(select(RawEvent.id).where(RawEvent.event_id == evt.event_id)):
        db.add(
            RawEvent(
                event_id=evt.event_id,
                schema_version=evt.schema_version,
                event_type=evt.event_type,
                event_time=evt.event_time,
                ingested_at=evt.ingested_at,
                source_mode=evt.source,
                dataset_id=evt.dataset_id,
                library_id=evt.library_id,
                book_id=evt.book_id,
                member_id=evt.member_id,
                category=evt.category,
                quantity=evt.quantity,
                kafka_topic=topic,
                kafka_partition=partition,
                kafka_offset=offset,
                payload=payload_dict,
            )
        )

    db.add(
        ProcessedEvent(
            event_id=evt.event_id,
            consumer_group=consumer_group,
            topic=topic,
            kafka_partition=partition,
            kafka_offset=offset,
        )
    )

    # Aggregate into analytical tables
    _upsert_hourly(db, evt)
    _upsert_daily(db, evt)
    _upsert_monthly(db, evt)
    _upsert_book_demand(db, evt)
    _upsert_category(db, evt)

    if partition is not None and offset is not None:
        cp_key = f"{consumer_group}:{topic}:{partition}"
        cp = db.get(ProcessingCheckpoint, cp_key)
        if cp:
            cp.last_offset = offset
        else:
            db.add(
                ProcessingCheckpoint(
                    checkpoint_key=cp_key,
                    consumer_group=consumer_group,
                    topic=topic,
                    kafka_partition=partition,
                    last_offset=offset,
                )
            )

    db.commit()

    elapsed = time.perf_counter() - start
    KAFKA_EVENTS_PROCESSED.labels(event_type=evt.event_type, source_mode=evt.source).inc()
    KAFKA_EVENT_PROCESSING_LATENCY.labels(event_type=evt.event_type).observe(elapsed)
    return True, "processed"
