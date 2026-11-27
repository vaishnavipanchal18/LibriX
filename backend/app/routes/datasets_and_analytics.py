"""Dataset management, ingestion/replay controls, analytics, Kafka monitoring, and report exports."""

from __future__ import annotations

import csv
import io
import threading
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from pydantic import BaseModel, Field
from sqlalchemy import desc, func, select
from sqlalchemy.orm import Session

from backend.app.config import get_settings
from backend.app.database import SessionLocal, get_db
from backend.app.models.analytics import (
    BookDemand,
    BranchMetric,
    CategoryMetric,
    DailyMetric,
    HourlyMetric,
    InstitutionalStatistic,
    MonthlyMetric,
    PatronUsageMetric,
)
from backend.app.models.operations import Book, BookCopy, Loan, Reservation, User
from backend.app.models.streaming import (
    DatasetSource,
    IngestionJob,
    OutboxEvent,
    ProcessingCheckpoint,
    RawEvent,
    RejectedEvent,
    ReplayJob,
)
from backend.app.security.deps import record_audit_log, require_roles
from data_engineering.validation.quality_inspector import inspect_csv_quality
from streaming.replay_engine.replay_service import (
    request_replay_stop,
    run_ingestion_job_sync,
    run_replay_job_sync,
)
from streaming.topic_config.topics import build_kafka_base_config, get_topic_names

router = APIRouter(prefix="/api", tags=["Analytics, Datasets & Kafka"])


class IngestionJobCreate(BaseModel):
    dataset_source_id: int
    mode: str = Field(default="HISTORICAL", pattern="^(HISTORICAL|LIVE|SIMULATION)$")
    chunk_size: int = Field(default=5000, ge=100, le=50000)
    row_limit: int | None = Field(default=2000, ge=1, le=500000)


class ReplayStartRequest(BaseModel):
    dataset_source_id: int
    mode: str = Field(default="HISTORICAL", pattern="^(HISTORICAL|SIMULATION)$")
    target_rate_per_sec: int = Field(default=500, ge=10, le=5000)
    row_limit: int | None = Field(default=1000, ge=1, le=200000)
    date_from: str | None = None
    date_to: str | None = None


@router.get("/datasets")
def list_datasets(db: Session = Depends(get_db)) -> list[dict]:
    rows = db.scalars(select(DatasetSource).order_by(DatasetSource.id.asc())).all()
    return [
        {
            "id": d.id,
            "dataset_key": d.dataset_key,
            "name": d.name,
            "publisher": d.publisher,
            "source_url": d.source_url,
            "license": d.license,
            "reporting_period": d.reporting_period,
            "filename": d.filename,
            "file_size_bytes": d.file_size_bytes,
            "sha256_checksum": d.sha256_checksum,
            "verified_row_count": d.verified_row_count,
            "schema_summary": d.schema_summary,
            "data_quality_summary": d.data_quality_summary,
            "limitations": d.limitations,
        }
        for d in rows
    ]


@router.get("/datasets/{dataset_id}")
def get_dataset_detail(dataset_id: int, db: Session = Depends(get_db)) -> dict:
    ds = db.get(DatasetSource, dataset_id)
    if not ds:
        raise HTTPException(status_code=404, detail="Dataset not found")
    return {
        "id": ds.id,
        "dataset_key": ds.dataset_key,
        "name": ds.name,
        "publisher": ds.publisher,
        "source_url": ds.source_url,
        "license": ds.license,
        "reporting_period": ds.reporting_period,
        "filename": ds.filename,
        "file_size_bytes": ds.file_size_bytes,
        "sha256_checksum": ds.sha256_checksum,
        "verified_row_count": ds.verified_row_count,
        "schema_summary": ds.schema_summary,
        "data_quality_summary": ds.data_quality_summary,
        "limitations": ds.limitations,
    }


@router.post("/datasets/{dataset_id}/inspect")
def inspect_dataset_quality(
    dataset_id: int,
    actor: User = Depends(require_roles("Admin")),
    db: Session = Depends(get_db),
) -> dict:
    ds = db.get(DatasetSource, dataset_id)
    if not ds:
        raise HTTPException(status_code=404, detail="Dataset not found")
    path = get_settings().dataset_dir_path / ds.filename
    if not path.exists():
        raise HTTPException(status_code=404, detail=f"Raw file missing: {ds.filename}")
    report = inspect_csv_quality(path, chunk_size=25000, max_chunks=5)
    ds.data_quality_summary = report
    ds.last_inspected_at = datetime.now(timezone.utc)
    record_audit_log(db, actor.id, "DATASET_INSPECTED", entity_type="dataset_source", entity_id=str(ds.id))
    db.commit()
    return report


@router.post("/ingestion/jobs", status_code=201)
def start_ingestion_job(
    req: IngestionJobCreate,
    actor: User = Depends(require_roles("Admin")),
    db: Session = Depends(get_db),
) -> dict:
    ds = db.get(DatasetSource, req.dataset_source_id)
    if not ds:
        raise HTTPException(status_code=404, detail="Dataset not found")
    job = IngestionJob(
        dataset_source_id=ds.id,
        mode=req.mode,
        status="pending",
        chunk_size=req.chunk_size,
        row_limit=req.row_limit,
        created_by=actor.id,
    )
    db.add(job)
    db.flush()
    record_audit_log(db, actor.id, "INGESTION_STARTED", entity_type="ingestion_job", entity_id=str(job.id))
    db.commit()

    t = threading.Thread(target=run_ingestion_job_sync, args=(job.id, SessionLocal), daemon=True)
    t.start()
    return {"id": job.id, "status": job.status, "dataset_key": ds.dataset_key}


@router.get("/ingestion/jobs")
def list_ingestion_jobs(
    _: User = Depends(require_roles("Admin")),
    db: Session = Depends(get_db),
) -> list[dict]:
    jobs = db.scalars(select(IngestionJob).order_by(IngestionJob.created_at.desc()).limit(30)).all()
    return [
        {
            "id": j.id,
            "dataset_source_id": j.dataset_source_id,
            "mode": j.mode,
            "status": j.status,
            "processed_rows": j.processed_rows,
            "rejected_rows": j.rejected_rows,
            "error_message": j.error_message,
            "created_at": j.created_at,
            "completed_at": j.completed_at,
        }
        for j in jobs
    ]


@router.get("/ingestion/jobs/{job_id}")
def get_ingestion_job(
    job_id: int,
    _: User = Depends(require_roles("Admin")),
    db: Session = Depends(get_db),
) -> dict:
    j = db.get(IngestionJob, job_id)
    if not j:
        raise HTTPException(status_code=404, detail="Ingestion job not found")
    return {
        "id": j.id,
        "dataset_source_id": j.dataset_source_id,
        "mode": j.mode,
        "status": j.status,
        "processed_rows": j.processed_rows,
        "rejected_rows": j.rejected_rows,
        "error_message": j.error_message,
        "started_at": j.started_at,
        "completed_at": j.completed_at,
    }


@router.post("/replay/start", status_code=201)
def start_replay(
    req: ReplayStartRequest,
    actor: User = Depends(require_roles("Admin")),
    db: Session = Depends(get_db),
) -> dict:
    ds = db.get(DatasetSource, req.dataset_source_id)
    if not ds:
        raise HTTPException(status_code=404, detail="Dataset not found")
    job = ReplayJob(
        dataset_source_id=ds.id,
        topic=get_topic_names()["historical"],
        mode=req.mode,
        status="pending",
        target_rate_per_sec=req.target_rate_per_sec,
        row_limit=req.row_limit,
        date_from=req.date_from,
        date_to=req.date_to,
        created_by=actor.id,
    )
    db.add(job)
    db.flush()
    record_audit_log(db, actor.id, "REPLAY_STARTED", entity_type="replay_job", entity_id=str(job.id))
    db.commit()

    t = threading.Thread(target=run_replay_job_sync, args=(job.id, SessionLocal), daemon=True)
    t.start()
    return {"id": job.id, "status": job.status, "topic": job.topic}


@router.post("/replay/{job_id}/stop")
def stop_replay(
    job_id: int,
    actor: User = Depends(require_roles("Admin")),
    db: Session = Depends(get_db),
) -> dict:
    job = db.get(ReplayJob, job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Replay job not found")
    job.status = "stopped"
    request_replay_stop(job_id)
    record_audit_log(db, actor.id, "REPLAY_STOPPED", entity_type="replay_job", entity_id=str(job.id))
    db.commit()
    return {"id": job.id, "status": job.status}


@router.get("/replay/{job_id}/status")
def get_replay_status(
    job_id: int,
    _: User = Depends(require_roles("Admin")),
    db: Session = Depends(get_db),
) -> dict:
    job = db.get(ReplayJob, job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Replay job not found")
    return {
        "id": job.id,
        "dataset_source_id": job.dataset_source_id,
        "topic": job.topic,
        "mode": job.mode,
        "status": job.status,
        "target_rate_per_sec": job.target_rate_per_sec,
        "events_published": job.events_published,
        "events_failed": job.events_failed,
        "last_row_index": job.last_row_index,
        "started_at": job.started_at,
        "completed_at": job.completed_at,
    }


@router.get("/analytics/overview")
def analytics_overview(
    mode: str | None = Query(default=None, pattern="^(HISTORICAL|LIVE|SIMULATION)$"),
    db: Session = Depends(get_db),
) -> dict:
    """Return actual operational and streaming/analytical KPIs."""
    raw_stmt = select(func.count(RawEvent.id))
    qty_stmt = select(func.coalesce(func.sum(RawEvent.quantity), 0))
    if mode:
        raw_stmt = raw_stmt.where(RawEvent.source_mode == mode)
        qty_stmt = qty_stmt.where(RawEvent.source_mode == mode)

    return {
        "mode_filter": mode or "ALL",
        "operational": {
            "total_books": db.scalar(select(func.count(Book.id)).where(Book.is_archived.is_(False))) or 0,
            "total_copies": db.scalar(select(func.count(BookCopy.id))) or 0,
            "available_copies": db.scalar(select(func.count(BookCopy.id)).where(BookCopy.status == "available")) or 0,
            "active_loans": db.scalar(select(func.count(Loan.id)).where(Loan.status.in_(["active", "overdue"]))) or 0,
            "overdue_loans": db.scalar(
                select(func.count(Loan.id)).where(Loan.status.in_(["active", "overdue"]), Loan.due_date < datetime.now(timezone.utc))
            )
            or 0,
            "pending_reservations": db.scalar(select(func.count(Reservation.id)).where(Reservation.status == "pending")) or 0,
            "registered_members": db.scalar(select(func.count(User.id))) or 0,
        },
        "streaming": {
            "processed_events": db.scalar(raw_stmt) or 0,
            "total_checkout_quantity": int(db.scalar(qty_stmt) or 0),
            "pending_outbox": db.scalar(select(func.count(OutboxEvent.id)).where(OutboxEvent.publish_status == "pending")) or 0,
            "rejected_events": db.scalar(select(func.count(RejectedEvent.id))) or 0,
            "datasets_registered": db.scalar(select(func.count(DatasetSource.id))) or 0,
        },
    }


@router.get("/analytics/trends")
def analytics_trends(
    mode: str = Query(default="HISTORICAL", pattern="^(HISTORICAL|LIVE|SIMULATION)$"),
    granularity: str = Query(default="monthly", pattern="^(daily|monthly)$"),
    dataset_id: str | None = None,
    db: Session = Depends(get_db),
) -> dict:
    if granularity == "daily":
        stmt = select(DailyMetric).where(DailyMetric.source_mode == mode)
        if dataset_id:
            stmt = stmt.where(DailyMetric.dataset_id == dataset_id)
        rows = db.scalars(stmt.order_by(DailyMetric.metric_date.asc()).limit(180)).all()
        return {
            "mode": mode,
            "granularity": "daily",
            "series": [
                {
                    "period": r.metric_date.isoformat(),
                    "event_type": r.event_type,
                    "event_count": r.event_count,
                    "total_quantity": r.total_quantity,
                }
                for r in rows
            ],
        }

    stmt = select(MonthlyMetric).where(MonthlyMetric.source_mode == mode)
    if dataset_id:
        stmt = stmt.where(MonthlyMetric.dataset_id == dataset_id)
    rows = db.scalars(stmt.order_by(MonthlyMetric.year_month.asc()).limit(240)).all()
    return {
        "mode": mode,
        "granularity": "monthly",
        "series": [
            {
                "period": r.year_month,
                "material_type": r.material_type,
                "event_count": r.event_count,
                "total_quantity": r.total_quantity,
            }
            for r in rows
        ],
    }


@router.get("/analytics/popular-books")
def analytics_popular_books(
    mode: str = Query(default="HISTORICAL", pattern="^(HISTORICAL|LIVE|SIMULATION)$"),
    limit: int = Query(default=15, ge=1, le=100),
    db: Session = Depends(get_db),
) -> list[dict]:
    rows = db.scalars(
        select(BookDemand)
        .where(BookDemand.source_mode == mode)
        .order_by(desc(BookDemand.total_checkouts))
        .limit(limit)
    ).all()
    return [
        {
            "book_key": r.book_key,
            "title": r.title,
            "author": r.author,
            "category": r.category,
            "material_type": r.material_type,
            "total_checkouts": r.total_checkouts,
            "event_count": r.event_count,
            "dataset_id": r.dataset_id,
        }
        for r in rows
    ]


@router.get("/analytics/categories")
def analytics_categories(
    mode: str = Query(default="HISTORICAL", pattern="^(HISTORICAL|LIVE|SIMULATION)$"),
    limit: int = Query(default=15, ge=1, le=50),
    db: Session = Depends(get_db),
) -> list[dict]:
    rows = db.execute(
        select(
            CategoryMetric.category,
            func.sum(CategoryMetric.total_quantity).label("total_quantity"),
            func.sum(CategoryMetric.event_count).label("event_count"),
        )
        .where(CategoryMetric.source_mode == mode)
        .group_by(CategoryMetric.category)
        .order_by(desc("total_quantity"))
        .limit(limit)
    ).all()
    return [
        {"category": r.category, "total_quantity": int(r.total_quantity), "event_count": int(r.event_count)}
        for r in rows
    ]


@router.get("/analytics/heatmap")
def analytics_heatmap(
    mode: str = Query(default="HISTORICAL", pattern="^(HISTORICAL|LIVE|SIMULATION)$"),
    db: Session = Depends(get_db),
) -> list[dict]:
    rows = db.scalars(
        select(HourlyMetric)
        .where(HourlyMetric.source_mode == mode)
        .order_by(HourlyMetric.metric_hour.desc())
        .limit(500)
    ).all()
    return [
        {
            "hour": r.metric_hour.isoformat(),
            "event_type": r.event_type,
            "event_count": r.event_count,
            "total_quantity": r.total_quantity,
        }
        for r in rows
    ]


@router.get("/analytics/institutions")
def analytics_institutions(
    country: str | None = None,
    year: str | None = None,
    db: Session = Depends(get_db),
) -> list[dict]:
    stmt = select(InstitutionalStatistic)
    if country:
        stmt = stmt.where(func.lower(InstitutionalStatistic.country) == country.lower())
    if year:
        stmt = stmt.where(InstitutionalStatistic.reporting_year == year)
    rows = db.scalars(stmt.order_by(InstitutionalStatistic.reporting_year.desc(), InstitutionalStatistic.library_count.desc().nullslast()).limit(300)).all()
    return [
        {
            "id": r.id,
            "dataset_id": r.dataset_id,
            "country": r.country,
            "region_or_state": r.region_or_state,
            "reporting_year": r.reporting_year,
            "institution_name": r.institution_name,
            "library_count": r.library_count,
            "visits": r.visits,
            "circulation": r.circulation,
            "collection_size": r.collection_size,
            "metrics_json": r.metrics_json,
        }
        for r in rows
    ]


@router.get("/analytics/branches")
def analytics_branches(db: Session = Depends(get_db)) -> dict:
    branches = db.scalars(select(BranchMetric).order_by(desc(BranchMetric.total_checkouts)).limit(40)).all()
    patrons = db.scalars(select(PatronUsageMetric).order_by(desc(PatronUsageMetric.total_checkouts)).limit(40)).all()
    return {
        "branches": [
            {
                "branch_name": b.branch_name,
                "patron_count": b.patron_count,
                "total_checkouts": b.total_checkouts,
                "total_renewals": b.total_renewals,
            }
            for b in branches
        ],
        "patron_segments": [
            {
                "patron_type": p.patron_type,
                "age_range": p.age_range,
                "patron_count": p.patron_count,
                "total_checkouts": p.total_checkouts,
                "total_renewals": p.total_renewals,
            }
            for p in patrons
        ],
    }


@router.get("/kafka/health")
def kafka_health() -> dict:
    try:
        from confluent_kafka.admin import AdminClient

        admin = AdminClient(build_kafka_base_config())
        meta = admin.list_topics(timeout=2.0)
        return {
            "connected": True,
            "broker_count": len(meta.brokers),
            "topic_count": len(meta.topics),
        }
    except Exception as exc:
        return {"connected": False, "broker_count": 0, "topic_count": 0, "error": str(exc)}


@router.get("/kafka/topics")
def kafka_topics() -> dict:
    configured = get_topic_names()
    live_topics = {}
    try:
        from confluent_kafka.admin import AdminClient

        admin = AdminClient(build_kafka_base_config())
        meta = admin.list_topics(timeout=2.0)
        for t_name, t_meta in meta.topics.items():
            if not t_name.startswith("__"):
                live_topics[t_name] = {"partitions": len(t_meta.partitions)}
    except Exception:
        pass
    return {"configured_topics": configured, "broker_topics": live_topics}


@router.get("/kafka/metrics")
def kafka_metrics(db: Session = Depends(get_db)) -> dict:
    return {
        "raw_events_total": db.scalar(select(func.count(RawEvent.id))) or 0,
        "outbox_pending": db.scalar(select(func.count(OutboxEvent.id)).where(OutboxEvent.publish_status == "pending")) or 0,
        "outbox_published": db.scalar(select(func.count(OutboxEvent.id)).where(OutboxEvent.publish_status == "published")) or 0,
        "outbox_failed": db.scalar(select(func.count(OutboxEvent.id)).where(OutboxEvent.publish_status == "failed")) or 0,
        "rejected_total": db.scalar(select(func.count(RejectedEvent.id))) or 0,
        "recent_events": [
            {
                "event_id": r.event_id,
                "event_type": r.event_type,
                "topic": r.kafka_topic,
                "partition": r.kafka_partition,
                "offset": r.kafka_offset,
                "source_mode": r.source_mode,
                "quantity": r.quantity,
                "event_time": r.event_time.isoformat(),
                "ingested_at": r.ingested_at.isoformat(),
            }
            for r in db.scalars(select(RawEvent).order_by(RawEvent.ingested_at.desc()).limit(25)).all()
        ],
    }


@router.get("/kafka/consumer-lag")
def kafka_consumer_lag(db: Session = Depends(get_db)) -> list[dict]:
    checkpoints = db.scalars(select(ProcessingCheckpoint).order_by(ProcessingCheckpoint.updated_at.desc())).all()
    return [
        {
            "checkpoint_key": c.checkpoint_key,
            "consumer_group": c.consumer_group,
            "topic": c.topic,
            "partition": c.kafka_partition,
            "last_offset": c.last_offset,
            "updated_at": c.updated_at.isoformat(),
        }
        for c in checkpoints
    ]


@router.get("/kafka/dead-letter")
def kafka_dead_letter(
    limit: int = Query(default=50, ge=1, le=200),
    _: User = Depends(require_roles("Admin")),
    db: Session = Depends(get_db),
) -> list[dict]:
    rows = db.scalars(select(RejectedEvent).order_by(RejectedEvent.created_at.desc()).limit(limit)).all()
    return [
        {
            "id": r.id,
            "event_id": r.event_id,
            "source_mode": r.source_mode,
            "dataset_id": r.dataset_id,
            "reason": r.reason,
            "routed_to_dlq": r.routed_to_dlq,
            "created_at": r.created_at.isoformat(),
        }
        for r in rows
    ]


def _sanitize_csv_cell(val: object) -> str:
    """Prevent CSV/spreadsheet formula injection (OWASP)."""
    s = "" if val is None else str(val)
    if s and s[0] in ("=", "+", "-", "@", "\t", "\r"):
        return "'" + s
    return s


@router.get("/reports/export.csv")
def export_analytics_csv(
    mode: str = Query(default="HISTORICAL", pattern="^(HISTORICAL|LIVE|SIMULATION)$"),
    _: User = Depends(require_roles("Admin", "Librarian")),
    db: Session = Depends(get_db),
) -> Response:
    rows = db.scalars(
        select(BookDemand).where(BookDemand.source_mode == mode).order_by(desc(BookDemand.total_checkouts)).limit(500)
    ).all()
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(["book_key", "title", "author", "category", "material_type", "total_checkouts", "source_mode", "dataset_id"])
    for r in rows:
        writer.writerow(
            [
                _sanitize_csv_cell(r.book_key),
                _sanitize_csv_cell(r.title),
                _sanitize_csv_cell(r.author),
                _sanitize_csv_cell(r.category),
                _sanitize_csv_cell(r.material_type),
                r.total_checkouts,
                r.source_mode,
                _sanitize_csv_cell(r.dataset_id),
            ]
        )
    return Response(
        content=buf.getvalue(),
        media_type="text/csv",
        headers={"Content-Disposition": f'attachment; filename="librix_report_{mode.lower()}.csv"'},
    )
