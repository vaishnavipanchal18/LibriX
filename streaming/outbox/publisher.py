"""Transactional Outbox Publisher reading pending events from PostgreSQL and publishing to Kafka."""

from __future__ import annotations

import logging
from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.app.models.streaming import OutboxEvent
from streaming.producers.kafka_producer import LibriXKafkaProducer

logger = logging.getLogger("librix.outbox.publisher")


def publish_pending_outbox_batch(
    db: Session,
    producer: LibriXKafkaProducer,
    batch_size: int = 100,
) -> dict[str, int]:
    """
    Poll pending outbox events and publish them to Kafka.
    If Kafka is unreachable, events stay 'pending' with incremented retry_count
    so committed operational loans are never lost.
    """
    pending = db.scalars(
        select(OutboxEvent)
        .where(OutboxEvent.publish_status == "pending")
        .order_by(OutboxEvent.created_at.asc())
        .limit(batch_size)
    ).all()

    if not pending:
        return {"polled": 0, "published": 0, "failed": 0}

    published_count = 0
    failed_count = 0

    for evt in pending:
        errors: list[str] = []
        try:
            producer.publish(
                topic=evt.topic,
                key=evt.partition_key,
                payload=evt.payload,
                on_delivery_error=errors,
            )
            remaining = producer.flush(timeout=3.0)
            if errors or remaining > 0:
                raise RuntimeError(errors[0] if errors else "Kafka delivery timeout")
            evt.publish_status = "published"
            evt.published_at = datetime.now(timezone.utc)
            evt.last_error = None
            published_count += 1
        except Exception as exc:
            evt.retry_count += 1
            evt.last_error = str(exc)[:500]
            if evt.retry_count >= 25:
                evt.publish_status = "failed"
            failed_count += 1
            logger.warning("Outbox publish retry=%s event_id=%s error=%s", evt.retry_count, evt.event_id, exc)

    db.commit()
    return {"polled": len(pending), "published": published_count, "failed": failed_count}
