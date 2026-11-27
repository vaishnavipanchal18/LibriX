"""Confluent Kafka producer with delivery acks, batching, compression, and metrics."""

from __future__ import annotations

import json
import logging
from typing import Any

from confluent_kafka import KafkaException, Producer

from backend.app.metrics import KAFKA_EVENTS_PRODUCED, KAFKA_PRODUCER_FAILURES
from streaming.topic_config.topics import build_kafka_base_config

logger = logging.getLogger("librix.kafka.producer")


class LibriXKafkaProducer:
    """Thread-safe wrapper around confluent_kafka.Producer."""

    def __init__(self, batch_size: int = 32768, linger_ms: int = 10) -> None:
        conf = build_kafka_base_config()
        conf.update(
            {
                "acks": "all",
                "enable.idempotence": True,
                "retries": 3,
                "linger.ms": linger_ms,
                "batch.size": batch_size,
                "compression.type": "snappy",
                "socket.timeout.ms": 5000,
                "message.timeout.ms": 10000,
            }
        )
        self._producer = Producer(conf)

    def publish(
        self,
        topic: str,
        key: str,
        payload: dict[str, Any],
        on_delivery_error: list[str] | None = None,
    ) -> None:
        """Enqueue a JSON event for delivery to Kafka."""
        encoded = json.dumps(payload, default=str).encode("utf-8")
        event_type = str(payload.get("event_type", "UNKNOWN"))

        def _callback(err, msg) -> None:
            if err is not None:
                KAFKA_PRODUCER_FAILURES.labels(topic=topic).inc()
                logger.error("Kafka delivery failed for topic=%s key=%s: %s", topic, key, err)
                if on_delivery_error is not None:
                    on_delivery_error.append(str(err))
            else:
                KAFKA_EVENTS_PRODUCED.labels(topic=topic, event_type=event_type).inc()

        try:
            self._producer.produce(
                topic=topic,
                key=key.encode("utf-8"),
                value=encoded,
                on_delivery=_callback,
            )
            self._producer.poll(0)
        except (BufferError, KafkaException) as exc:
            KAFKA_PRODUCER_FAILURES.labels(topic=topic).inc()
            raise RuntimeError(f"Kafka produce error: {exc}") from exc

    def flush(self, timeout: float = 5.0) -> int:
        """Flush buffered messages and return remaining unacknowledged count."""
        return self._producer.flush(timeout)
