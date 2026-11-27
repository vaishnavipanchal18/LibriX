"""Resumable, rate-controlled historical dataset replay and ingestion service."""

from __future__ import annotations

import logging
import threading
import time
from datetime import datetime, timezone

from sqlalchemy.orm import sessionmaker

from backend.app.config import get_settings
from backend.app.models.streaming import DatasetSource, IngestionJob, ReplayJob
from data_engineering.adapters.official_adapters import (
    ingest_imls_pls_files,
    ingest_india_library_stats,
    ingest_sf_library_usage,
    iter_princeton_events,
    iter_seattle_monthly_events,
    iter_seattle_physical_events,
)
from streaming.processors.event_processor import process_raw_message
from streaming.producers.kafka_producer import LibriXKafkaProducer
from streaming.topic_config.topics import get_topic_names

logger = logging.getLogger("librix.replay")

_ACTIVE_STOP_FLAGS: dict[int, threading.Event] = {}


def request_replay_stop(job_id: int) -> None:
    if job_id in _ACTIVE_STOP_FLAGS:
        _ACTIVE_STOP_FLAGS[job_id].set()


def run_ingestion_job_sync(job_id: int, session_factory: sessionmaker) -> None:
    """Execute a chunked dataset ingestion job into PostgreSQL analytics."""
    settings = get_settings()
    raw_dir = settings.dataset_dir_path

    with session_factory() as db:
        job = db.get(IngestionJob, job_id)
        if not job:
            return
        ds = db.get(DatasetSource, job.dataset_source_id)
        if not ds:
            job.status = "failed"
            job.error_message = "DatasetSource not found"
            db.commit()
            return

        job.status = "running"
        job.started_at = datetime.now(timezone.utc)
        db.commit()

        key = ds.dataset_key
        csv_path = raw_dir / ds.filename

    try:
        if key == "sf_library_usage":
            with session_factory() as db:
                res = ingest_sf_library_usage(db, csv_path, chunk_size=25000)
                job = db.get(IngestionJob, job_id)
                job.processed_rows = res["rows_processed"]
                job.total_rows = res["rows_processed"]
                job.status = "completed"
                job.completed_at = datetime.now(timezone.utc)
                db.commit()
            return

        if key.startswith("imls_pls_"):
            with session_factory() as db:
                res = ingest_imls_pls_files(db, raw_dir)
                job = db.get(IngestionJob, job_id)
                job.processed_rows = res["state_year_rows"]
                job.total_rows = res["state_year_rows"]
                job.status = "completed"
                job.completed_at = datetime.now(timezone.utc)
                db.commit()
            return

        if key == "india_statewise_public_libraries":
            with session_factory() as db:
                res = ingest_india_library_stats(db, csv_path)
                job = db.get(IngestionJob, job_id)
                job.processed_rows = res["states_loaded"]
                job.total_rows = res["states_loaded"]
                job.status = "completed"
                job.completed_at = datetime.now(timezone.utc)
                db.commit()
            return

        # Event-based datasets: iterate in chunks & process idempotently
        if key == "seattle_checkouts_monthly":
            iterator = iter_seattle_monthly_events(csv_path, chunk_size=5000, row_limit=job.row_limit)
        elif key == "seattle_physical_checkouts":
            iterator = iter_seattle_physical_events(csv_path, chunk_size=5000, row_limit=job.row_limit)
        elif key == "princeton_events":
            iterator = iter_princeton_events(csv_path, chunk_size=5000, row_limit=job.row_limit)
        else:
            raise ValueError(f"No event ingestion adapter for dataset_key={key}")

        processed = 0
        for row_idx, evt in iterator:
            with session_factory() as db:
                cur_job = db.get(IngestionJob, job_id)
                if cur_job and cur_job.status == "cancelled":
                    break
                process_raw_message(
                    db=db,
                    raw_bytes=evt.model_dump_json().encode("utf-8"),
                    consumer_group="librix-direct-ingest",
                    topic="direct.ingest",
                )
                processed += 1
                if processed % 250 == 0 and cur_job:
                    cur_job.processed_rows = processed
                    cur_job.last_processed_offset = row_idx
                    db.commit()

        with session_factory() as db:
            cur_job = db.get(IngestionJob, job_id)
            if cur_job:
                cur_job.processed_rows = processed
                if cur_job.status != "cancelled":
                    cur_job.status = "completed"
                cur_job.completed_at = datetime.now(timezone.utc)
                db.commit()

    except Exception as exc:
        logger.exception("Ingestion job %s failed: %s", job_id, exc)
        with session_factory() as db:
            cur_job = db.get(IngestionJob, job_id)
            if cur_job:
                cur_job.status = "failed"
                cur_job.error_message = str(exc)[:500]
                cur_job.completed_at = datetime.now(timezone.utc)
                db.commit()


def run_replay_job_sync(job_id: int, session_factory: sessionmaker) -> None:
    """Stream historical events into Kafka topic library.historical.v1 at target_rate_per_sec."""
    settings = get_settings()
    raw_dir = settings.dataset_dir_path
    stop_flag = threading.Event()
    _ACTIVE_STOP_FLAGS[job_id] = stop_flag

    with session_factory() as db:
        job = db.get(ReplayJob, job_id)
        if not job:
            return
        ds = db.get(DatasetSource, job.dataset_source_id)
        if not ds:
            job.status = "failed"
            db.commit()
            return
        job.status = "running"
        job.started_at = datetime.now(timezone.utc)
        db.commit()
        key = ds.dataset_key
        csv_path = raw_dir / ds.filename
        row_limit = job.row_limit or 1000
        rate = max(10, job.target_rate_per_sec)
        date_from = job.date_from
        date_to = job.date_to
        topic = job.topic or get_topic_names()["historical"]

    try:
        producer = LibriXKafkaProducer(batch_size=32768, linger_ms=10)
        if key == "seattle_checkouts_monthly":
            iterator = iter_seattle_monthly_events(csv_path, row_limit=row_limit, date_from=date_from, date_to=date_to)
        elif key == "seattle_physical_checkouts":
            iterator = iter_seattle_physical_events(csv_path, row_limit=row_limit, date_from=date_from, date_to=date_to)
        elif key == "princeton_events":
            iterator = iter_princeton_events(csv_path, row_limit=row_limit)
        else:
            raise ValueError(f"Dataset {key} is a tabular/survey dataset, not an event stream")

        published = 0
        failed = 0
        window_start = time.monotonic()

        for row_idx, evt in iterator:
            if stop_flag.is_set():
                break
            errs: list[str] = []
            try:
                producer.publish(topic, key=evt.book_id or evt.event_id, payload=evt.model_dump(mode="json"), on_delivery_error=errs)
                published += 1
            except Exception:
                failed += 1

            # Simple rate limiter
            if published % max(1, rate // 10) == 0:
                producer.flush(2.0)
                elapsed = time.monotonic() - window_start
                expected = published / rate
                if expected > elapsed:
                    time.sleep(min(0.5, expected - elapsed))

                with session_factory() as db:
                    cur = db.get(ReplayJob, job_id)
                    if cur:
                        if cur.status == "stopped":
                            stop_flag.set()
                            break
                        cur.events_published = published
                        cur.events_failed = failed
                        cur.last_row_index = row_idx
                        db.commit()

        producer.flush(5.0)
        with session_factory() as db:
            cur = db.get(ReplayJob, job_id)
            if cur:
                cur.events_published = published
                cur.events_failed = failed
                if stop_flag.is_set() or cur.status == "stopped":
                    cur.status = "stopped"
                else:
                    cur.status = "completed"
                cur.completed_at = datetime.now(timezone.utc)
                db.commit()

    except Exception as exc:
        logger.exception("Replay job %s failed: %s", job_id, exc)
        with session_factory() as db:
            cur = db.get(ReplayJob, job_id)
            if cur:
                cur.status = "failed"
                cur.completed_at = datetime.now(timezone.utc)
                db.commit()
    finally:
        _ACTIVE_STOP_FLAGS.pop(job_id, None)
