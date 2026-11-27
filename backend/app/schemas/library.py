"""Pydantic schemas for books, copies, loans, reservations, fines, and policies."""

from __future__ import annotations

from decimal import Decimal

from pydantic import BaseModel, Field


class BookCreate(BaseModel):
    title: str = Field(..., min_length=1, max_length=500)
    isbn: str | None = Field(default=None, max_length=32)
    subtitle: str | None = Field(default=None, max_length=500)
    publisher: str | None = Field(default=None, max_length=255)
    publication_year: int | None = Field(default=None, ge=1400, le=2100)
    edition: str | None = Field(default=None, max_length=64)
    language: str = Field(default="English", max_length=64)
    material_type: str = Field(default="BOOK", max_length=64)
    description: str | None = None
    cover_image_url: str | None = None
    subjects: str | None = None
    authors: list[str] = Field(default_factory=list)
    categories: list[str] = Field(default_factory=list)
    initial_copies: int = Field(default=1, ge=0, le=50)


class BookUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=500)
    publisher: str | None = None
    publication_year: int | None = None
    material_type: str | None = None
    description: str | None = None
    subjects: str | None = None
    is_archived: bool | None = None


class CopyCreate(BaseModel):
    library_id: int = 1
    accession_number: str = Field(..., min_length=2, max_length=64)
    barcode: str = Field(..., min_length=2, max_length=64)
    shelf_number: str | None = None
    rack_number: str | None = None
    condition: str = "good"


class LoanIssueRequest(BaseModel):
    user_id: int
    copy_id: int | None = None
    barcode: str | None = None
    book_id: int | None = None
    notes: str | None = None


class LoanReturnRequest(BaseModel):
    loan_id: int
    condition: str | None = None
    notes: str | None = None


class LoanRenewRequest(BaseModel):
    loan_id: int


class ReservationCreate(BaseModel):
    book_id: int
    library_id: int | None = 1


class ReservationUpdate(BaseModel):
    status: str = Field(..., pattern="^(approved|ready_for_pickup|fulfilled|expired|cancelled)$")


class FinePaymentRequest(BaseModel):
    amount: Decimal = Field(..., gt=0)
    method: str = Field(default="cash", max_length=32)


class ReviewCreate(BaseModel):
    rating: int = Field(..., ge=1, le=5)
    comment: str | None = Field(default=None, max_length=2000)


class PolicyUpdateRequest(BaseModel):
    borrow_duration_days: int | None = Field(default=None, ge=1, le=90)
    max_active_loans: int | None = Field(default=None, ge=1, le=20)
    fine_per_overdue_day: float | None = Field(default=None, ge=0, le=500)
    max_overdue_fine: float | None = Field(default=None, ge=0, le=10000)
    reservation_hold_days: int | None = Field(default=None, ge=1, le=30)
