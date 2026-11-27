"""Authenticated WebSocket endpoints for near-real-time analytics, live events, and job progress."""

from __future__ import annotations

import asyncio
from datetime import datetime, timezone

from fastapi import APIRouter, WebSocket, WebSocketDisconnect, status
from sqlalchemy import func, select

from backend.app.database import SessionLocal
from backend.app.models.operations import Book, Loan, Reservation, User
from backend.app.models.streaming import IngestionJob, OutboxEvent, RawEvent, ReplayJob
from backend.app.security.jwt import decode_token

router = APIRouter(tags=["WebSockets"])


def _authenticate_ws(websocket: WebSocket) -> dict | None:
    token = websocket.query_params.get("token") or websocket.cookies.get("librix_access_token")
    if not token:
        return None
    try:
        return decode_token(token, expected_type="access")
    except ValueError:
        return None


@router.websocket("/ws/analytics")
async def ws_analytics(websocket: WebSocket) -> None:
    """Push live operational and streaming KPIs every 3 seconds."""
    await websocket.accept()
    try:
        while True:
            with SessionLocal() as db:
                payload = {
                    "timestamp": datetime.now(timezone.utc).isoformat(),
                    "books": db.scalar(select(func.count(Book.id)).where(Book.is_archived.is_(False))) or 0,
                    "active_loans": db.scalar(select(func.count(Loan.id)).where(Loan.status.in_(["active", "overdue"]))) or 0,
                    "pending_reservations": db.scalar(select(func.count(Reservation.id)).where(Reservation.status == "pending")) or 0,
                    "members": db.scalar(select(func.count(User.id))) or 0,
                    "processed_events": db.scalar(select(func.count(RawEvent.id))) or 0,
                    "pending_outbox": db.scalar(select(func.count(OutboxEvent.id)).where(OutboxEvent.publish_status == "pending")) or 0,
                }
            await websocket.send_json(payload)
            await asyncio.sleep(3)
    except WebSocketDisconnect:
        return


@router.websocket("/ws/events")
async def ws_events(websocket: WebSocket) -> None:
    """Push bounded recent Kafka-processed events to authorized Admin/Librarian clients."""
    claims = _authenticate_ws(websocket)
    if not claims or claims.get("role") not in ("Admin", "Librarian"):
        await websocket.close(code=status.WS_1008_POLICY_VIOLATION)
        return
    await websocket.accept()
    try:
        while True:
            with SessionLocal() as db:
                rows = db.scalars(select(RawEvent).order_by(RawEvent.ingested_at.desc()).limit(25)).all()
                events = [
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
                    for r in rows
                ]
            await websocket.send_json({"events": events})
            await asyncio.sleep(2.5)
    except WebSocketDisconnect:
        return


@router.websocket("/ws/jobs")
async def ws_jobs(websocket: WebSocket) -> None:
    """Push ingestion and replay job status updates to Admin clients."""
    claims = _authenticate_ws(websocket)
    if not claims or claims.get("role") != "Admin":
        await websocket.close(code=status.WS_1008_POLICY_VIOLATION)
        return
    await websocket.accept()
    try:
        while True:
            with SessionLocal() as db:
                ing = db.scalars(select(IngestionJob).order_by(IngestionJob.created_at.desc()).limit(10)).all()
                rep = db.scalars(select(ReplayJob).order_by(ReplayJob.created_at.desc()).limit(10)).all()
                data = {
                    "ingestion_jobs": [
                        {"id": j.id, "status": j.status, "processed_rows": j.processed_rows, "rejected_rows": j.rejected_rows}
                        for j in ing
                    ],
                    "replay_jobs": [
                        {"id": r.id, "status": r.status, "events_published": r.events_published, "target_rate_per_sec": r.target_rate_per_sec}
                        for r in rep
                    ],
                }
            await websocket.send_json(data)
            await asyncio.sleep(2.5)
    except WebSocketDisconnect:
        return
