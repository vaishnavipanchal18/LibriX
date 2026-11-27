"""Versioned Kafka event schema and validation for LibriX."""

from __future__ import annotations

import hashlib
import uuid
from datetime import datetime, timezone
from typing import Any, Literal

from pydantic import BaseModel, Field, field_validator

VALID_EVENT_TYPES = {
    "BOOK_BORROWED",
    "BOOK_RETURNED",
    "BOOK_RENEWED",
    "BOOK_RESERVED",
    "RESERVATION_CANCELLED",
    "BOOK_SEARCHED",
    "BOOK_ADDED",
    "INVENTORY_UPDATED",
    "BOOK_MARKED_LOST",
    "HISTORICAL_CHECKOUT",
    "AGGREGATED_CHECKOUT",
    "LIBRARY_SURVEY_RECORD",
    "SIMULATED_EVENT",
}

SourceMode = Literal["HISTORICAL", "LIVE", "SIMULATION"]


class LibraryEvent(BaseModel):
    """Canonical version-1 Kafka event payload."""

    event_id: str = Field(default_factory=lambda: str(uuid.uuid4()), min_length=8, max_length=128)
    schema_version: int = Field(default=1, ge=1, le=10)
    event_type: str = Field(..., min_length=3, max_length=80)
    event_time: datetime
    ingested_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    library_id: str = Field(default="LIB-001", max_length=64)
    book_id: str | None = Field(default=None, max_length=128)
    title: str | None = Field(default=None, max_length=500)
    author: str | None = Field(default=None, max_length=255)
    member_id: str | None = Field(default=None, max_length=128)
    category: str | None = Field(default="General", max_length=255)
    material_type: str | None = Field(default="BOOK", max_length=64)
    quantity: int = Field(default=1, ge=1, le=1000000)
    source: SourceMode = "LIVE"
    dataset_id: str | None = Field(default=None, max_length=100)
    metadata: dict[str, Any] = Field(default_factory=dict)

    @field_validator("event_type")
    @classmethod
    def validate_event_type(cls, value: str) -> str:
        upper = value.strip().upper()
        if upper not in VALID_EVENT_TYPES:
            raise ValueError(f"Unsupported event_type: {value}")
        return upper

    @field_validator("source", mode="before")
    @classmethod
    def normalize_source(cls, value: Any) -> str:
        if isinstance(value, str):
            return value.strip().upper()
        return str(value)


def deterministic_event_id(namespace: str, *parts: Any) -> str:
    """Generate a deterministic UUID-style event ID for idempotent historical replay."""
    raw = "|".join([namespace, *(str(p or "") for p in parts)])
    digest = hashlib.sha256(raw.encode("utf-8")).hexdigest()
    return f"{namespace}-{digest[:32]}"
