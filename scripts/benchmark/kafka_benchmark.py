"""Reproducible LibriX streaming & ingestion benchmark runner."""

from __future__ import annotations

import argparse
import csv
import json
import os
import platform
import time
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import psutil
from sqlalchemy.orm import sessionmaker

from backend.app.database import Base, build_engine
from streaming.processors.event_processor import process_raw_message
from streaming.schemas.event_schema import LibraryEvent


def run_local_pipeline_benchmark(event_count: int = 1000, db_url: str | None = None) -> dict:
    """
    Benchmark LibriX's idempotent stream processor (JSON validation + deduplication +
    5-table analytical aggregation) and record real measured throughput & percentiles.
    """
    url = db_url or "sqlite:////tmp/librix_bench.db"
    if url.startswith("sqlite:///"):
        db_file = Path(url.replace("sqlite:///", ""))
        if db_file.exists():
            db_file.unlink()

    eng = build_engine(url)
    Base.metadata.create_all(bind=eng)
    Session = sessionmaker(bind=eng, autocommit=False, autoflush=False)

    latencies_ms: list[float] = []
    proc = psutil.Process(os.getpid())
    cpu_start = proc.cpu_times()
    wall_start = time.perf_counter()

    with Session() as db:
        for i in range(event_count):
            evt = LibraryEvent(
                event_id=f"bench-sim-{i:08d}",
                event_type="SIMULATED_EVENT",
                event_time=datetime(2026, 11, 27, 12, i % 60, tzinfo=timezone.utc),
                library_id="LIB-BENCH",
                book_id=f"BOOK-{i % 50}",
                title=f"Benchmark Book {i % 50}",
                category=f"Category-{i % 10}",
                quantity=1,
                source="SIMULATION",
                dataset_id="benchmark_sim",
            ).model_dump_json().encode("utf-8")

            t0 = time.perf_counter()
            process_raw_message(
                db=db,
                raw_bytes=evt,
                consumer_group="librix-bench",
                topic="library.historical.v1",
                partition=i % 3,
                offset=i,
            )
            latencies_ms.append((time.perf_counter() - t0) * 1000.0)

    wall_elapsed = time.perf_counter() - wall_start
    cpu_end = proc.cpu_times()
    mem_mb = proc.memory_info().rss / (1024 * 1024)

    arr = np.array(latencies_ms, dtype=float)
    result = {
        "workload_type": "stream_processor_idempotent_pipeline",
        "source_mode": "SIMULATION",
        "events_tested": event_count,
        "duration_seconds": round(wall_elapsed, 4),
        "processed_eps": round(event_count / max(wall_elapsed, 1e-6), 2),
        "p50_latency_ms": round(float(np.percentile(arr, 50)), 3),
        "p95_latency_ms": round(float(np.percentile(arr, 95)), 3),
        "p99_latency_ms": round(float(np.percentile(arr, 99)), 3),
        "memory_rss_mb": round(mem_mb, 2),
        "cpu_user_seconds": round(cpu_end.user - cpu_start.user, 3),
        "hardware": {
            "platform": platform.platform(),
            "machine": platform.machine(),
            "cpu_count": os.cpu_count(),
            "python_version": platform.python_version(),
        },
    }

    if url.startswith("sqlite:///"):
        db_file = Path(url.replace("sqlite:///", ""))
        if db_file.exists():
            db_file.unlink()
    return result


def main() -> None:
    parser = argparse.ArgumentParser(description="Run reproducible LibriX benchmark")
    parser.add_argument("--events", type=int, default=1000, help="Number of events to benchmark")
    parser.add_argument("--out-dir", type=str, default="docs/benchmark_results", help="Output directory")
    args = parser.parse_args()

    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    res = run_local_pipeline_benchmark(event_count=args.events)

    json_path = out_dir / f"benchmark_{args.events}.json"
    json_path.write_text(json.dumps(res, indent=2), encoding="utf-8")

    csv_path = out_dir / "benchmark_summary.csv"
    write_header = not csv_path.exists()
    with csv_path.open("a", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(
            f,
            fieldnames=[
                "events_tested",
                "duration_seconds",
                "processed_eps",
                "p50_latency_ms",
                "p95_latency_ms",
                "p99_latency_ms",
                "memory_rss_mb",
            ],
        )
        if write_header:
            writer.writeheader()
        writer.writerow({k: res[k] for k in writer.fieldnames})

    print(json.dumps(res, indent=2))


if __name__ == "__main__":
    main()
