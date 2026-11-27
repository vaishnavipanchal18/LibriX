"""Phase 3 tests: Kafka vertical slice, outbox resilience, idempotency, and DLQ routing."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import sessionmaker

from backend.app.database import Base, build_engine
from backend.app.models.analytics import BookDemand, DailyMetric
from backend.app.models.streaming import OutboxEvent, ProcessedEvent, RawEvent, RejectedEvent
from streaming.outbox.publisher import publish_pending_outbox_batch
from streaming.processors.event_processor import process_raw_message
from streaming.schemas.event_schema import LibraryEvent, deterministic_event_id


class _FakeProducer:
    def __init__(self, should_fail: bool = False) -> None:
        self.should_fail = should_fail
        self.messages: list[tuple[str, str, dict]] = []

    def publish(self, topic: str, key: str, payload: dict, on_delivery_error=None) -> None:
        if self.should_fail:
            if on_delivery_error is not None:
                on_delivery_error.append("Simulated broker offline")
            return
        self.messages.append((topic, key, payload))

    def flush(self, timeout: float = 5.0) -> int:
        return 1 if self.should_fail else 0


def test_event_schema_and_deterministic_id() -> None:
    id1 = deterministic_event_id("seattle_monthly", 2024, 1, "Book Title")
    id2 = deterministic_event_id("seattle_monthly", 2024, 1, "Book Title")
    id3 = deterministic_event_id("seattle_monthly", 2024, 2, "Book Title")
    assert id1 == id2
    assert id1 != id3

    evt = LibraryEvent(
        event_id=id1,
        event_type="AGGREGATED_CHECKOUT",
        event_time=datetime(2024, 1, 1, tzinfo=timezone.utc),
        quantity=42,
        source="historical",
        dataset_id="seattle_checkouts_monthly",
    )
    assert evt.source == "HISTORICAL"
    assert evt.quantity == 42


def test_outbox_resilience_and_idempotent_consumer(tmp_path: Path) -> None:
    eng = build_engine(f"sqlite:///{tmp_path / 'phase3.db'}")
    Base.metadata.create_all(bind=eng)
    Session = sessionmaker(bind=eng, autocommit=False, autoflush=False)

    evt_payload = LibraryEvent(
        event_id="evt-live-borrow-0001",
        event_type="BOOK_BORROWED",
        event_time=datetime(2026, 11, 27, 10, 30, tzinfo=timezone.utc),
        library_id="LIB-001",
        book_id="BOOK-1",
        title="Designing Data-Intensive Applications",
        author="Martin Kleppmann",
        member_id="STU-0001",
        category="Distributed Systems",
        quantity=1,
        source="LIVE",
    ).model_dump(mode="json")

    with Session() as db:
        db.add(
            OutboxEvent(
                event_id="evt-live-borrow-0001",
                topic="library.circulation.v1",
                partition_key="BOOK-1",
                event_type="BOOK_BORROWED",
                payload=evt_payload,
            )
        )
        db.commit()

        # 1. Broker outage: outbox must stay pending with retry_count incremented
        failing_producer = _FakeProducer(should_fail=True)
        res_fail = publish_pending_outbox_batch(db, failing_producer)
        assert res_fail["published"] == 0
        assert res_fail["failed"] == 1
        row = db.scalar(select(OutboxEvent).where(OutboxEvent.event_id == "evt-live-borrow-0001"))
        assert row.publish_status == "pending"
        assert row.retry_count == 1

        # 2. Broker recovers: outbox publishes successfully
        ok_producer = _FakeProducer(should_fail=False)
        res_ok = publish_pending_outbox_batch(db, ok_producer)
        assert res_ok["published"] == 1
        assert len(ok_producer.messages) == 1
        db.refresh(row)
        assert row.publish_status == "published"

        # 3. Consumer processes the event
        raw_bytes = json.dumps(ok_producer.messages[0][2]).encode("utf-8")
        ok1, status1 = process_raw_message(
            db, raw_bytes, consumer_group="librix-analytics", topic="library.circulation.v1", partition=0, offset=0
        )
        assert ok1 and status1 == "processed"

        # 4. Duplicate redelivery must NOT double-count metrics
        ok2, status2 = process_raw_message(
            db, raw_bytes, consumer_group="librix-analytics", topic="library.circulation.v1", partition=0, offset=0
        )
        assert ok2 and status2 == "duplicate_skipped"

        assert len(db.scalars(select(RawEvent)).all()) == 1
        assert len(db.scalars(select(ProcessedEvent)).all()) == 1
        daily = db.scalar(select(DailyMetric))
        assert daily.event_count == 1
        assert daily.total_quantity == 1

        # 5. Aggregate historical record preserves quantity (checkout_count=42)
        agg_payload = LibraryEvent(
            event_id="evt-hist-agg-0042",
            event_type="AGGREGATED_CHECKOUT",
            event_time=datetime(2024, 5, 1, tzinfo=timezone.utc),
            book_id="hist-seattle-42",
            title="The Midnight Library",
            category="Fiction",
            quantity=42,
            source="HISTORICAL",
            dataset_id="seattle_checkouts_monthly",
        ).model_dump(mode="json")
        ok3, status3 = process_raw_message(
            db,
            json.dumps(agg_payload).encode("utf-8"),
            consumer_group="librix-analytics",
            topic="library.historical.v1",
            partition=1,
            offset=5,
        )
        assert ok3 and status3 == "processed"
        demand = db.scalar(select(BookDemand).where(BookDemand.book_key == "hist-seattle-42"))
        assert demand.total_checkouts == 42
        assert demand.event_count == 1

        # 6. Invalid message routes to RejectedEvent and DLQ
        dlq_prod = _FakeProducer()
        ok_bad, status_bad = process_raw_message(
            db,
            b'{"event_type": "NOT_A_VALID_TYPE", "quantity": -5}',
            consumer_group="librix-analytics",
            topic="library.circulation.v1",
            dlq_producer=dlq_prod,
        )
        assert not ok_bad and status_bad == "rejected_to_dlq"
        assert len(dlq_prod.messages) == 1
        rejected = db.scalars(select(RejectedEvent)).all()
        assert len(rejected) == 1
        assert rejected[0].routed_to_dlq is True
