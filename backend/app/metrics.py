"""Prometheus observability metrics for LibriX API and Kafka pipelines."""

from __future__ import annotations

from prometheus_client import Counter, Gauge, Histogram

HTTP_REQUESTS_TOTAL = Counter(
    "librix_http_requests_total",
    "Total HTTP requests served by LibriX API",
    ["method", "path", "status"],
)

HTTP_REQUEST_DURATION = Histogram(
    "librix_http_request_duration_seconds",
    "HTTP request latency in seconds",
    ["method", "path"],
    buckets=(0.005, 0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1.0, 2.5, 5.0),
)

KAFKA_EVENTS_PRODUCED = Counter(
    "librix_kafka_events_produced_total",
    "Total Kafka events successfully produced",
    ["topic", "event_type"],
)

KAFKA_PRODUCER_FAILURES = Counter(
    "librix_kafka_producer_failures_total",
    "Total Kafka producer delivery failures",
    ["topic"],
)

KAFKA_EVENTS_PROCESSED = Counter(
    "librix_kafka_events_processed_total",
    "Total Kafka events processed into PostgreSQL analytics",
    ["event_type", "source_mode"],
)

KAFKA_EVENT_PROCESSING_LATENCY = Histogram(
    "librix_kafka_event_processing_seconds",
    "Stream consumer processing latency per event",
    ["event_type"],
)

KAFKA_DEAD_LETTER_TOTAL = Counter(
    "librix_kafka_dead_letter_total",
    "Total invalid or failed events routed to dead-letter topic",
)

KAFKA_CONSUMER_LAG = Gauge(
    "librix_kafka_consumer_lag",
    "Estimated Kafka consumer lag across subscribed partitions",
    ["topic", "partition"],
)

WORKER_HEALTH = Gauge(
    "librix_worker_healthy",
    "1 when stream worker loop is healthy, 0 otherwise",
)
