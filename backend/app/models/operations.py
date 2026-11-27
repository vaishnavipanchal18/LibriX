"""Operational PostgreSQL schema models (schema='operations')."""

from __future__ import annotations

from datetime import datetime, timezone
from decimal import Decimal

from sqlalchemy import (
    JSON,
    BigInteger,
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from backend.app.database import Base

JSON_TYPE = JSON().with_variant(JSONB(), "postgresql")
BIGINT_PK = BigInteger().with_variant(Integer, "sqlite")


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class Library(Base):
    __tablename__ = "libraries"
    __table_args__ = {"schema": "operations"}

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    code: Mapped[str] = mapped_column(String(32), unique=True, nullable=False)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    city: Mapped[str | None] = mapped_column(String(120))
    state: Mapped[str | None] = mapped_column(String(120))
    country: Mapped[str] = mapped_column(String(120), default="India", nullable=False)
    address: Mapped[str | None] = mapped_column(Text)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class Role(Base):
    __tablename__ = "roles"
    __table_args__ = {"schema": "operations"}

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(32), unique=True, nullable=False)
    description: Mapped[str | None] = mapped_column(Text)


class User(Base):
    __tablename__ = "users"
    __table_args__ = (
        CheckConstraint("status IN ('pending', 'active', 'suspended', 'archived')", name="user_status"),
        {"schema": "operations"},
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    library_id: Mapped[int | None] = mapped_column(ForeignKey("operations.libraries.id", ondelete="SET NULL"))
    role_id: Mapped[int] = mapped_column(ForeignKey("operations.roles.id"), nullable=False)
    member_code: Mapped[str] = mapped_column(String(40), unique=True, nullable=False)
    email: Mapped[str] = mapped_column(String(255), unique=True, nullable=False, index=True)
    full_name: Mapped[str] = mapped_column(String(200), nullable=False)
    password_hash: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = mapped_column(String(32), default="active", nullable=False)
    phone: Mapped[str | None] = mapped_column(String(32))
    department: Mapped[str | None] = mapped_column(String(120))
    is_demo_restricted: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    refresh_token_hash: Mapped[str | None] = mapped_column(Text)
    reset_token_hash: Mapped[str | None] = mapped_column(Text)
    reset_token_expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)

    role: Mapped[Role] = relationship("Role")
    library: Mapped[Library | None] = relationship("Library")


class Author(Base):
    __tablename__ = "authors"
    __table_args__ = {"schema": "operations"}

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(255), unique=True, nullable=False)
    biography: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class Category(Base):
    __tablename__ = "categories"
    __table_args__ = {"schema": "operations"}

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(150), unique=True, nullable=False)
    slug: Mapped[str] = mapped_column(String(150), unique=True, nullable=False)
    description: Mapped[str | None] = mapped_column(Text)


class BookAuthor(Base):
    __tablename__ = "book_authors"
    __table_args__ = {"schema": "operations"}

    book_id: Mapped[int] = mapped_column(ForeignKey("operations.books.id", ondelete="CASCADE"), primary_key=True)
    author_id: Mapped[int] = mapped_column(ForeignKey("operations.authors.id", ondelete="CASCADE"), primary_key=True)


class BookCategory(Base):
    __tablename__ = "book_categories"
    __table_args__ = {"schema": "operations"}

    book_id: Mapped[int] = mapped_column(ForeignKey("operations.books.id", ondelete="CASCADE"), primary_key=True)
    category_id: Mapped[int] = mapped_column(ForeignKey("operations.categories.id", ondelete="CASCADE"), primary_key=True)


class Book(Base):
    __tablename__ = "books"
    __table_args__ = {"schema": "operations"}

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    isbn: Mapped[str | None] = mapped_column(String(32), unique=True, index=True)
    title: Mapped[str] = mapped_column(String(500), nullable=False, index=True)
    subtitle: Mapped[str | None] = mapped_column(String(500))
    publisher: Mapped[str | None] = mapped_column(String(255))
    publication_year: Mapped[int | None] = mapped_column(Integer)
    edition: Mapped[str | None] = mapped_column(String(64))
    language: Mapped[str] = mapped_column(String(64), default="English", nullable=False)
    material_type: Mapped[str] = mapped_column(String(64), default="BOOK", nullable=False)
    description: Mapped[str | None] = mapped_column(Text)
    cover_image_url: Mapped[str | None] = mapped_column(Text)
    subjects: Mapped[str | None] = mapped_column(Text)
    is_archived: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)

    authors: Mapped[list[Author]] = relationship("Author", secondary="operations.book_authors", lazy="selectin")
    categories: Mapped[list[Category]] = relationship("Category", secondary="operations.book_categories", lazy="selectin")
    copies: Mapped[list[BookCopy]] = relationship("BookCopy", back_populates="book", cascade="all, delete-orphan")


class BookCopy(Base):
    __tablename__ = "book_copies"
    __table_args__ = (
        CheckConstraint("condition IN ('new', 'good', 'fair', 'damaged')", name="copy_condition"),
        CheckConstraint(
            "status IN ('available', 'issued', 'reserved', 'lost', 'damaged', 'archived')",
            name="copy_status",
        ),
        Index("ix_book_copies_book_status", "book_id", "status"),
        {"schema": "operations"},
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    book_id: Mapped[int] = mapped_column(ForeignKey("operations.books.id", ondelete="CASCADE"), nullable=False)
    library_id: Mapped[int] = mapped_column(ForeignKey("operations.libraries.id", ondelete="CASCADE"), nullable=False)
    accession_number: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    barcode: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    shelf_number: Mapped[str | None] = mapped_column(String(32))
    rack_number: Mapped[str | None] = mapped_column(String(32))
    condition: Mapped[str] = mapped_column(String(32), default="good", nullable=False)
    status: Mapped[str] = mapped_column(String(32), default="available", nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)

    book: Mapped[Book] = relationship("Book", back_populates="copies")
    library: Mapped[Library] = relationship("Library")


class Loan(Base):
    __tablename__ = "loans"
    __table_args__ = (
        CheckConstraint("renew_count >= 0", name="loan_renew_nonneg"),
        CheckConstraint("status IN ('active', 'returned', 'overdue', 'lost')", name="loan_status"),
        Index(
            "uq_active_loan_per_copy",
            "copy_id",
            unique=True,
            postgresql_where=text("status IN ('active', 'overdue')"),
            sqlite_where=text("status IN ('active', 'overdue')"),
        ),
        Index("ix_loans_user_status", "user_id", "status"),
        {"schema": "operations"},
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    copy_id: Mapped[int] = mapped_column(ForeignKey("operations.book_copies.id"), nullable=False)
    user_id: Mapped[int] = mapped_column(ForeignKey("operations.users.id"), nullable=False)
    issued_by: Mapped[int | None] = mapped_column(ForeignKey("operations.users.id"))
    issued_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    due_date: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    returned_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    renew_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    status: Mapped[str] = mapped_column(String(32), default="active", nullable=False)
    notes: Mapped[str | None] = mapped_column(Text)

    copy: Mapped[BookCopy] = relationship("BookCopy")
    user: Mapped[User] = relationship("User", foreign_keys=[user_id])


class Reservation(Base):
    __tablename__ = "reservations"
    __table_args__ = (
        CheckConstraint(
            "status IN ('pending', 'approved', 'ready_for_pickup', 'fulfilled', 'expired', 'cancelled')",
            name="reservation_status",
        ),
        Index("ix_reservations_book_status", "book_id", "status", "queue_position"),
        {"schema": "operations"},
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    book_id: Mapped[int] = mapped_column(ForeignKey("operations.books.id", ondelete="CASCADE"), nullable=False)
    user_id: Mapped[int] = mapped_column(ForeignKey("operations.users.id", ondelete="CASCADE"), nullable=False)
    library_id: Mapped[int | None] = mapped_column(ForeignKey("operations.libraries.id"))
    queue_position: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    status: Mapped[str] = mapped_column(String(32), default="pending", nullable=False)
    requested_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    fulfilled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    book: Mapped[Book] = relationship("Book")
    user: Mapped[User] = relationship("User")


class Fine(Base):
    __tablename__ = "fines"
    __table_args__ = (
        CheckConstraint("amount >= 0", name="fine_amount_nonneg"),
        CheckConstraint("paid_amount >= 0", name="fine_paid_nonneg"),
        CheckConstraint("status IN ('unpaid', 'partial', 'paid', 'waived')", name="fine_status"),
        {"schema": "operations"},
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    loan_id: Mapped[int] = mapped_column(ForeignKey("operations.loans.id", ondelete="CASCADE"), nullable=False)
    user_id: Mapped[int] = mapped_column(ForeignKey("operations.users.id", ondelete="CASCADE"), nullable=False)
    amount: Mapped[Decimal] = mapped_column(Numeric(10, 2), nullable=False)
    paid_amount: Mapped[Decimal] = mapped_column(Numeric(10, 2), default=Decimal("0.00"), nullable=False)
    status: Mapped[str] = mapped_column(String(32), default="unpaid", nullable=False)
    reason: Mapped[str] = mapped_column(String(255), default="Overdue return fine", nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    loan: Mapped[Loan] = relationship("Loan")
    user: Mapped[User] = relationship("User")


class Payment(Base):
    __tablename__ = "payments"
    __table_args__ = (
        CheckConstraint("amount > 0", name="payment_amount_pos"),
        {"schema": "operations"},
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    fine_id: Mapped[int] = mapped_column(ForeignKey("operations.fines.id", ondelete="CASCADE"), nullable=False)
    recorded_by: Mapped[int | None] = mapped_column(ForeignKey("operations.users.id"))
    amount: Mapped[Decimal] = mapped_column(Numeric(10, 2), nullable=False)
    method: Mapped[str] = mapped_column(String(32), default="cash", nullable=False)
    receipt_number: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    paid_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class Notification(Base):
    __tablename__ = "notifications"
    __table_args__ = {"schema": "operations"}

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("operations.users.id", ondelete="CASCADE"), nullable=False)
    category: Mapped[str] = mapped_column(String(64), nullable=False)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    message: Mapped[str] = mapped_column(Text, nullable=False)
    is_read: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class Review(Base):
    __tablename__ = "reviews"
    __table_args__ = (
        CheckConstraint("rating BETWEEN 1 AND 5", name="review_rating_range"),
        UniqueConstraint("book_id", "user_id", name="uq_review_book_user"),
        {"schema": "operations"},
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    book_id: Mapped[int] = mapped_column(ForeignKey("operations.books.id", ondelete="CASCADE"), nullable=False)
    user_id: Mapped[int] = mapped_column(ForeignKey("operations.users.id", ondelete="CASCADE"), nullable=False)
    rating: Mapped[int] = mapped_column(Integer, nullable=False)
    comment: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)

    user: Mapped[User] = relationship("User")


class Wishlist(Base):
    __tablename__ = "wishlists"
    __table_args__ = (
        UniqueConstraint("user_id", "book_id", name="uq_wishlist_user_book"),
        {"schema": "operations"},
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("operations.users.id", ondelete="CASCADE"), nullable=False)
    book_id: Mapped[int] = mapped_column(ForeignKey("operations.books.id", ondelete="CASCADE"), nullable=False)
    added_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)

    book: Mapped[Book] = relationship("Book")


class LibrarySetting(Base):
    __tablename__ = "library_settings"
    __table_args__ = {"schema": "operations"}

    key: Mapped[str] = mapped_column(String(100), primary_key=True)
    value: Mapped[str] = mapped_column(String(500), nullable=False)
    description: Mapped[str | None] = mapped_column(Text)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)


class AuditLog(Base):
    __tablename__ = "audit_logs"
    __table_args__ = {"schema": "operations"}

    id: Mapped[int] = mapped_column(BIGINT_PK, primary_key=True, autoincrement=True)
    user_id: Mapped[int | None] = mapped_column(ForeignKey("operations.users.id", ondelete="SET NULL"))
    action: Mapped[str] = mapped_column(String(120), nullable=False)
    entity_type: Mapped[str | None] = mapped_column(String(80))
    entity_id: Mapped[str | None] = mapped_column(String(80))
    details: Mapped[dict | None] = mapped_column(JSON_TYPE)
    ip_address: Mapped[str | None] = mapped_column(String(64))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
