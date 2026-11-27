"""Standalone stream worker runner (and embedded cloud worker loop)."""

from __future__ import annotations

import logging
import signal
import time

from backend.app.database import SessionLocal
from backend.app.metrics import WORKER_HEALTH
from streaming.consumers.kafka_consumer import LibriXKafkaConsumer
from streaming.outbox.publisher import publish_pending_outbox_batch
from streaming.producers.kafka_producer import LibriXKafkaProducer
from streaming.topic_config.topics import ensure_topics

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger("librix.worker")

_RUNNING = True


def _handle_signal(signum, frame) -> None:
    global _RUNNING
    logger.info("Received signal %s; shutting down stream worker gracefully...", signum)
    _RUNNING = False


def run_worker_forever() -> None:
    """Main loop for standalone Docker worker container."""
    signal.signal(signal.SIGINT, _handle_signal)
    signal.signal(signal.SIGTERM, _handle_signal)

    producer = LibriXKafkaProducer()
    consumer = LibriXKafkaConsumer(session_factory=SessionLocal, dlq_producer=producer)

    topics_ready = False
    while _RUNNING and not topics_ready:
        try:
            ensure_topics()
            topics_ready = True
        except Exception as exc:
            WORKER_HEALTH.set(0)
            logger.warning("Waiting for Kafka broker readiness: %s", exc)
            time.sleep(3)

    logger.info("LibriX Kafka stream worker started.")
    WORKER_HEALTH.set(1)
    tick = 0

    try:
        while _RUNNING:
            try:
                with SessionLocal() as db:
                    publish_pending_outbox_batch(db, producer, batch_size=100)
                processed = consumer.poll_and_process(timeout=0.5, max_batch=100)
                tick += 1
                if tick % 20 == 0:
                    consumer.measure_lag()
                WORKER_HEALTH.set(1)
                if processed == 0:
                    time.sleep(0.25)
            except Exception as exc:
                WORKER_HEALTH.set(0)
                logger.error("Worker iteration error: %s", exc)
                time.sleep(2)
    finally:
        WORKER_HEALTH.set(0)
        consumer.close()
        producer.flush(3.0)
        logger.info("LibriX Kafka stream worker stopped.")


if __name__ == "__main__":
    run_worker_forever()
