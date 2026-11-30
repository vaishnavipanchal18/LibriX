"""LibriX FastAPI application entrypoint."""

from __future__ import annotations

import asyncio
import logging
import os
import time
import uuid
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles

from backend.app.config import get_settings
from backend.app.database import Base, SessionLocal, engine, ensure_schemas_exist
from backend.app.metrics import HTTP_REQUEST_DURATION, HTTP_REQUESTS_TOTAL
from backend.app.routes import auth, books, datasets_and_analytics, health, members, ml, operations, ws
from backend.app.services.seed_service import run_seed

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger("librix.api")


async def _embedded_worker_loop(stop_event: asyncio.Event) -> None:
    """
    Lightweight supervised background task for free cloud mode (Render single web service).
    Runs blocking Kafka producer/consumer operations in a worker thread so the async event loop stays responsive.
    """
    from streaming.consumers.kafka_consumer import LibriXKafkaConsumer
    from streaming.outbox.publisher import publish_pending_outbox_batch
    from streaming.producers.kafka_producer import LibriXKafkaProducer

    logger.info("Starting embedded cloud Kafka worker task (bounded concurrency)...")
    producer = None
    consumer = None
    try:
        producer = LibriXKafkaProducer(batch_size=8192, linger_ms=25)
        consumer = LibriXKafkaConsumer(session_factory=SessionLocal, dlq_producer=producer)
    except Exception as exc:
        logger.warning("Embedded Kafka worker could not initialize immediately: %s", exc)

    while not stop_event.is_set():
        try:
            if producer is not None:
                def _tick() -> None:
                    with SessionLocal() as db:
                        publish_pending_outbox_batch(db, producer, batch_size=25)
                    if consumer is not None:
                        consumer.poll_and_process(timeout=0.2, max_batch=20)

                await asyncio.to_thread(_tick)
        except Exception as exc:
            logger.warning("Embedded worker tick warning: %s", exc)
        try:
            await asyncio.wait_for(stop_event.wait(), timeout=2.0)
        except asyncio.TimeoutError:
            pass

    if consumer is not None:
        consumer.close()
    if producer is not None:
        producer.flush(2.0)


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Initialize database schemas/seed safely and optionally start embedded cloud worker."""
    settings = get_settings()
    try:
        ensure_schemas_exist(engine)
        if settings.database_url.startswith("sqlite"):
            Base.metadata.create_all(bind=engine)
        with SessionLocal() as db:
            run_seed(db)
    except Exception as exc:
        logger.warning("Startup DB initialization warning: %s", exc)

    stop_event = asyncio.Event()
    worker_task = None
    if settings.enable_embedded_worker:
        worker_task = asyncio.create_task(_embedded_worker_loop(stop_event))

    try:
        yield
    finally:
        if worker_task is not None:
            stop_event.set()
            await worker_task


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(
        title="LibriX — Intelligent Library & Kafka Analytics API",
        description="Large-Scale Library Systems Data Processing and Trend Analysis Using Apache Kafka",
        version="1.0.0",
        lifespan=lifespan,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=["*"],
    )

    @app.middleware("http")
    async def observability_and_security_headers(request: Request, call_next):
        req_id = request.headers.get("X-Request-ID") or str(uuid.uuid4())
        start = time.perf_counter()
        try:
            response = await call_next(request)
        except Exception as exc:
            logger.exception("Unhandled error request_id=%s path=%s: %s", req_id, request.url.path, exc)
            return JSONResponse(status_code=500, content={"detail": "Internal server error", "request_id": req_id})

        elapsed = time.perf_counter() - start
        path = request.url.path
        HTTP_REQUESTS_TOTAL.labels(method=request.method, path=path, status=str(response.status_code)).inc()
        HTTP_REQUEST_DURATION.labels(method=request.method, path=path).observe(elapsed)

        response.headers["X-Request-ID"] = req_id
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "SAMEORIGIN"
        response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
        return response

    app.include_router(health.router)
    app.include_router(auth.router)
    app.include_router(books.router)
    app.include_router(members.router)
    app.include_router(operations.router)
    app.include_router(datasets_and_analytics.router)
    app.include_router(ml.router)
    app.include_router(ws.router)

    frontend_dir = Path(__file__).resolve().parents[2] / "frontend"
    if os.getenv("SERVE_FRONTEND", "true").lower() == "true" and frontend_dir.exists():
        app.mount("/", StaticFiles(directory=str(frontend_dir), html=True), name="frontend")

    return app


app = create_app()
