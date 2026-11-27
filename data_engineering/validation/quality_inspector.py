"""Chunked CSV schema inspection and data quality analysis."""

from __future__ import annotations

import hashlib
from pathlib import Path
from typing import Any

import pandas as pd


def compute_sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def inspect_csv_quality(path: Path, chunk_size: int = 25000, max_chunks: int | None = None) -> dict[str, Any]:
    """
    Inspect a CSV file in memory-bounded chunks.
    Returns row count, column dtypes, missing value counts, and exact sample row count.
    """
    if not path.exists():
        raise FileNotFoundError(f"Dataset file not found: {path}")

    total_rows = 0
    missing_counts: dict[str, int] = {}
    columns: list[str] = []
    chunks_read = 0

    for chunk in pd.read_csv(path, chunksize=chunk_size, low_memory=False, encoding_errors="replace"):
        if not columns:
            columns = [str(c) for c in chunk.columns]
            missing_counts = {c: 0 for c in columns}
        total_rows += len(chunk)
        na_series = chunk.isna().sum()
        for col in columns:
            missing_counts[col] += int(na_series[col])
        chunks_read += 1
        if max_chunks and chunks_read >= max_chunks:
            break

    missing_pct = {
        col: round((cnt / total_rows) * 100.0, 2) if total_rows > 0 else 0.0
        for col, cnt in missing_counts.items()
    }

    return {
        "filename": path.name,
        "file_size_bytes": path.stat().st_size,
        "total_rows_inspected": total_rows,
        "column_count": len(columns),
        "columns": columns,
        "missing_counts": missing_counts,
        "missing_percent": missing_pct,
    }
