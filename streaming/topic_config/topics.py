"""Kafka topic configuration and security config builder (local KRaft & Aiven cloud)."""

from __future__ import annotations

import logging
from typing import Any

from confluent_kafka.admin import AdminClient, NewTopic

from backend.app.config import get_settings

logger = logging.getLogger("librix.kafka.topics")


def get_topic_names() -> dict[str, str]:
    """Return configured topic names using KAFKA_TOPIC_PREFIX."""
    prefix = get_settings().kafka_topic_prefix
    return {
        "circulation": f"{prefix}.circulation.v1",
        "reservations": f"{prefix}.reservations.v1",
        "search": f"{prefix}.search.v1",
        "inventory": f"{prefix}.inventory.v1",
        "historical": f"{prefix}.historical.v1",
        "dead_letter": f"{prefix}.dead-letter.v1",
    }


def build_kafka_base_config() -> dict[str, Any]:
    """Build librdkafka base config for PLAINTEXT (local) or SSL/SASL_SSL (Aiven)."""
    settings = get_settings()
    conf: dict[str, Any] = {
        "bootstrap.servers": settings.kafka_bootstrap_servers,
        "security.protocol": settings.kafka_security_protocol,
    }
    if settings.kafka_sasl_mechanism:
        conf["sasl.mechanism"] = settings.kafka_sasl_mechanism
    if settings.kafka_sasl_username:
        conf["sasl.username"] = settings.kafka_sasl_username
    if settings.kafka_sasl_password:
        conf["sasl.password"] = settings.kafka_sasl_password
    if settings.kafka_ssl_ca_path:
        conf["ssl.ca.location"] = settings.kafka_ssl_ca_path
    if settings.kafka_ssl_cert_path:
        conf["ssl.certificate.location"] = settings.kafka_ssl_cert_path
    if settings.kafka_ssl_key_path:
        conf["ssl.key.location"] = settings.kafka_ssl_key_path
    return conf


def ensure_topics(partitions: int | None = None) -> dict[str, str]:
    """Ensure all required LibriX Kafka topics exist on the broker."""
    settings = get_settings()
    topics = get_topic_names()
    num_partitions = partitions or settings.kafka_default_partitions
    if settings.deployment_mode == "cloud":
        num_partitions = min(num_partitions, 1)

    admin = AdminClient(build_kafka_base_config())
    existing = set(admin.list_topics(timeout=5).topics.keys())
    to_create = []
    for key, topic_name in topics.items():
        if topic_name not in existing:
            p_count = 1 if key == "dead_letter" else num_partitions
            to_create.append(NewTopic(topic_name, num_partitions=p_count, replication_factor=1))

    if to_create:
        futures = admin.create_topics(to_create)
        for topic_name, fut in futures.items():
            try:
                fut.result()
                logger.info("Created Kafka topic %s", topic_name)
            except Exception as exc:
                logger.warning("Topic %s creation notice: %s", topic_name, exc)
    return topics
