"""Confluent Kafka consumer with manual offset commits and consumer lag measurement."""

from __future__ import annotations

import logging
from typing import Any

from confluent_kafka import Consumer, KafkaError, TopicPartition
from sqlalchemy.orm import sessionmaker

from backend.app.config import get_settings
from backend.app.metrics import KAFKA_CONSUMER_LAG
from streaming.processors.event_processor import process_raw_message
from streaming.producers.kafka_producer import LibriXKafkaProducer
from streaming.topic_config.topics import build_kafka_base_config, get_topic_names

logger = logging.getLogger("librix.kafka.consumer")


class LibriXKafkaConsumer:
    """At-least-once Kafka consumer with idempotent PostgreSQL persistence."""

    def __init__(
        self,
        session_factory: sessionmaker,
        group_id: str | None = None,
        topics: list[str] | None = None,
        dlq_producer: LibriXKafkaProducer | None = None,
    ) -> None:
        settings = get_settings()
        self.group_id = group_id or settings.kafka_consumer_group
        self.session_factory = session_factory
        self.dlq_producer = dlq_producer

        topic_map = get_topic_names()
        self.topics = topics or [
            topic_map["circulation"],
            topic_map["reservations"],
            topic_map["search"],
            topic_map["inventory"],
            topic_map["historical"],
        ]

        conf = build_kafka_base_config()
        conf.update(
            {
                "group.id": self.group_id,
                "enable.auto.commit": False,
                "auto.offset.reset": "earliest",
                "session.timeout.ms": 30000,
                "max.poll.interval.ms": 300000,
            }
        )
        self._consumer = Consumer(conf)
        self._subscribed = False

    def subscribe(self) -> None:
        if not self._subscribed:
            self._consumer.subscribe(self.topics)
            self._subscribed = True

    def poll_and_process(self, timeout: float = 0.5, max_batch: int = 50) -> int:
        """Poll up to max_batch messages, process idempotently, and commit offsets."""
        self.subscribe()
        processed = 0
        for _ in range(max_batch):
            msg = self._consumer.poll(timeout=timeout if processed == 0 else 0.02)
            if msg is None:
                break
            if msg.error():
                if msg.error().code() == KafkaError._PARTITION_EOF:
                    continue
                logger.warning("Kafka consumer error: %s", msg.error())
                continue

            with self.session_factory() as db:
                ok, status = process_raw_message(
                    db=db,
                    raw_bytes=msg.value() or b"",
                    consumer_group=self.group_id,
                    topic=msg.topic(),
                    partition=msg.partition(),
                    offset=msg.offset(),
                    dlq_producer=self.dlq_producer,
                )
            if ok or status == "rejected_to_dlq":
                self._consumer.commit(message=msg, asynchronous=False)
                processed += 1
        return processed

    def measure_lag(self) -> list[dict[str, Any]]:
        """Measure consumer lag across assigned partitions."""
        lag_rows: list[dict[str, Any]] = []
        try:
            assigned = self._consumer.assignment()
            if not assigned:
                return lag_rows
            committed = self._consumer.committed(assigned, timeout=2.0)
            for tp in committed:
                low, high = self._consumer.get_watermark_offsets(
                    TopicPartition(tp.topic, tp.partition), timeout=2.0, cached=False
                )
                current = max(tp.offset, low) if tp.offset >= 0 else low
                lag = max(0, high - current)
                KAFKA_CONSUMER_LAG.labels(topic=tp.topic, partition=str(tp.partition)).set(lag)
                lag_rows.append(
                    {
                        "topic": tp.topic,
                        "partition": tp.partition,
                        "committed_offset": tp.offset,
                        "high_watermark": high,
                        "lag": lag,
                    }
                )
        except Exception as exc:
            logger.debug("Lag measurement skipped: %s", exc)
        return lag_rows

    def close(self) -> None:
        try:
            self._consumer.close()
        except Exception:
            pass
