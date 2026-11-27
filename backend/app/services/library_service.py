"""Transactional library operations service with Kafka Outbox emission."""

from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone
from decimal import Decimal

from fastapi import HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from backend.app.models.operations import (
    Book,
    BookCopy,
    Fine,
    LibrarySetting,
    Loan,
    Notification,
    Reservation,
    User,
)
from backend.app.models.streaming import OutboxEvent
from backend.app.schemas.library import LoanIssueRequest, LoanReturnRequest
from streaming.schemas.event_schema import LibraryEvent
from streaming.topic_config.topics import get_topic_names


def get_policy_config(db: Session) -> dict[str, float | int]:
    """Load editable library operational policies from PostgreSQL."""
    rows = db.scalars(select(LibrarySetting)).all()
    cfg = {r.key: r.value for r in rows}
    return {
        "borrow_duration_days": int(float(cfg.get("borrow_duration_days", 14))),
        "max_active_loans": int(float(cfg.get("max_active_loans", 3))),
        "fine_per_overdue_day": float(cfg.get("fine_per_overdue_day", 5.0)),
        "max_overdue_fine": float(cfg.get("max_overdue_fine", 500.0)),
        "reservation_hold_days": int(float(cfg.get("reservation_hold_days", 3))),
    }


def calculate_due_date(issued_at: datetime, borrow_days: int) -> datetime:
    """Compute loan due date from issue timestamp and borrow duration."""
    return issued_at + timedelta(days=borrow_days)


def calculate_overdue_fine(
    due_date: datetime,
    returned_at: datetime,
    fine_per_day: float = 5.0,
    max_fine: float = 500.0,
) -> tuple[int, Decimal]:
    """Compute overdue days and capped fine amount."""
    due_utc = due_date.replace(tzinfo=timezone.utc) if due_date.tzinfo is None else due_date.astimezone(timezone.utc)
    ret_utc = returned_at.replace(tzinfo=timezone.utc) if returned_at.tzinfo is None else returned_at.astimezone(timezone.utc)
    if ret_utc <= due_utc:
        return 0, Decimal("0.00")
    delta_seconds = (ret_utc - due_utc).total_seconds()
    overdue_days = max(1, int((delta_seconds + 86399) // 86400))
    raw_fine = overdue_days * fine_per_day
    capped = min(raw_fine, max_fine)
    return overdue_days, Decimal(f"{capped:.2f}")


def enqueue_outbox_event(db: Session, topic: str, partition_key: str, event: LibraryEvent) -> None:
    """Persist a Kafka event in streaming.outbox_events inside the active SQL transaction."""
    db.add(
        OutboxEvent(
            event_id=event.event_id,
            topic=topic,
            partition_key=partition_key,
            event_type=event.event_type,
            payload=event.model_dump(mode="json"),
            publish_status="pending",
        )
    )


def issue_book(db: Session, req: LoanIssueRequest, actor: User) -> Loan:
    """Validate member, lock physical copy, create loan, and emit BOOK_BORROWED outbox event."""
    policy = get_policy_config(db)

    member = db.scalar(select(User).where(User.id == req.user_id))
    if not member or member.status != "active":
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Member is not active or does not exist")

    active_count = db.scalar(
        select(func.count(Loan.id)).where(Loan.user_id == member.id, Loan.status.in_(["active", "overdue"]))
    ) or 0
    if active_count >= policy["max_active_loans"]:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Member has reached maximum active loans ({policy['max_active_loans']})",
        )

    # Locate and lock physical copy
    copy_query = select(BookCopy)
    if req.copy_id is not None:
        copy_query = copy_query.where(BookCopy.id == req.copy_id)
    elif req.barcode:
        copy_query = copy_query.where(BookCopy.barcode == req.barcode.strip())
    elif req.book_id is not None:
        copy_query = copy_query.where(BookCopy.book_id == req.book_id, BookCopy.status == "available").limit(1)
    else:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Provide copy_id, barcode, or book_id")

    if db.bind and db.bind.dialect.name == "postgresql":
        copy_query = copy_query.with_for_update()

    copy = db.scalar(copy_query)
    if not copy:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Matching physical book copy not found")

    if copy.status not in ("available", "reserved"):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Physical copy {copy.accession_number} is currently '{copy.status}'",
        )

    # If copy was reserved, verify it belongs to this member's ready reservation
    ready_res = db.scalar(
        select(Reservation)
        .where(
            Reservation.book_id == copy.book_id,
            Reservation.user_id == member.id,
            Reservation.status.in_(["approved", "ready_for_pickup"]),
        )
        .order_by(Reservation.requested_at.asc())
    )
    if copy.status == "reserved" and not ready_res:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="This copy is reserved for another member in the queue",
        )

    now = datetime.now(timezone.utc)
    due = calculate_due_date(now, int(policy["borrow_duration_days"]))

    loan = Loan(
        copy_id=copy.id,
        user_id=member.id,
        issued_by=actor.id,
        issued_at=now,
        due_date=due,
        status="active",
        notes=req.notes,
    )
    copy.status = "issued"
    if ready_res:
        ready_res.status = "fulfilled"
        ready_res.fulfilled_at = now

    db.add(loan)
    db.flush()

    book = db.scalar(select(Book).where(Book.id == copy.book_id))
    category_name = book.categories[0].name if (book and book.categories) else "General"
    author_name = book.authors[0].name if (book and book.authors) else None

    db.add(
        Notification(
            user_id=member.id,
            category="loan_issued",
            title="Book Borrowed",
            message=f"You borrowed '{book.title if book else copy.barcode}'. Due on {due.strftime('%Y-%m-%d')}.",
        )
    )

    topic = get_topic_names()["circulation"]
    evt = LibraryEvent(
        event_id=str(uuid.uuid4()),
        event_type="BOOK_BORROWED",
        event_time=now,
        library_id=f"LIB-{copy.library_id:03d}",
        book_id=f"BOOK-{copy.book_id}",
        title=book.title if book else None,
        author=author_name,
        member_id=member.member_code,
        category=category_name,
        material_type=book.material_type if book else "BOOK",
        quantity=1,
        source="LIVE",
        metadata={"loan_id": loan.id, "copy_id": copy.id, "accession_number": copy.accession_number},
    )
    enqueue_outbox_event(db, topic, f"BOOK-{copy.book_id}", evt)
    db.commit()
    db.refresh(loan)
    return loan


def return_book(db: Session, req: LoanReturnRequest, actor: User) -> tuple[Loan, Fine | None]:
    """Return a loaned copy, compute overdue fine if late, promote reservation queue, emit outbox event."""
    policy = get_policy_config(db)

    loan_query = select(Loan).where(Loan.id == req.loan_id)
    if db.bind and db.bind.dialect.name == "postgresql":
        loan_query = loan_query.with_for_update()
    loan = db.scalar(loan_query)
    if not loan:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Loan not found")
    if loan.status == "returned":
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Loan is already returned")

    copy = db.scalar(select(BookCopy).where(BookCopy.id == loan.copy_id))
    if not copy:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Physical copy not found")

    now = datetime.now(timezone.utc)
    loan.returned_at = now
    loan.status = "returned"
    if req.notes:
        loan.notes = req.notes
    if req.condition in ("new", "good", "fair", "damaged"):
        copy.condition = req.condition

    overdue_days, fine_amount = calculate_overdue_fine(
        loan.due_date,
        now,
        fine_per_day=float(policy["fine_per_overdue_day"]),
        max_fine=float(policy["max_overdue_fine"]),
    )

    fine_obj: Fine | None = None
    if fine_amount > Decimal("0.00"):
        fine_obj = Fine(
            loan_id=loan.id,
            user_id=loan.user_id,
            amount=fine_amount,
            status="unpaid",
            reason=f"Overdue by {overdue_days} day(s)",
        )
        db.add(fine_obj)
        db.add(
            Notification(
                user_id=loan.user_id,
                category="fine_generated",
                title="Overdue Fine Generated",
                message=f"An overdue fine of INR {fine_amount:.2f} ({overdue_days} day(s) late) was generated.",
            )
        )

    # Check reservation queue for this book
    next_res = db.scalar(
        select(Reservation)
        .where(Reservation.book_id == copy.book_id, Reservation.status.in_(["pending", "approved"]))
        .order_by(Reservation.queue_position.asc(), Reservation.requested_at.asc())
    )
    book = db.scalar(select(Book).where(Book.id == copy.book_id))
    if next_res and copy.condition != "damaged":
        copy.status = "reserved"
        next_res.status = "ready_for_pickup"
        next_res.expires_at = now + timedelta(days=int(policy["reservation_hold_days"]))
        db.add(
            Notification(
                user_id=next_res.user_id,
                category="reservation_ready",
                title="Reserved Book Ready for Pickup",
                message=f"'{book.title if book else 'Your reserved book'}' is now ready for pickup.",
            )
        )
    else:
        copy.status = "damaged" if copy.condition == "damaged" else "available"

    member = db.scalar(select(User).where(User.id == loan.user_id))
    db.add(
        Notification(
            user_id=loan.user_id,
            category="loan_returned",
            title="Book Returned",
            message=f"Returned '{book.title if book else copy.barcode}'.",
        )
    )

    category_name = book.categories[0].name if (book and book.categories) else "General"
    author_name = book.authors[0].name if (book and book.authors) else None
    topic = get_topic_names()["circulation"]
    evt = LibraryEvent(
        event_id=str(uuid.uuid4()),
        event_type="BOOK_RETURNED",
        event_time=now,
        library_id=f"LIB-{copy.library_id:03d}",
        book_id=f"BOOK-{copy.book_id}",
        title=book.title if book else None,
        author=author_name,
        member_id=member.member_code if member else str(loan.user_id),
        category=category_name,
        material_type=book.material_type if book else "BOOK",
        quantity=1,
        source="LIVE",
        metadata={"loan_id": loan.id, "overdue_days": overdue_days, "fine_amount": float(fine_amount)},
    )
    enqueue_outbox_event(db, topic, f"BOOK-{copy.book_id}", evt)
    db.commit()
    db.refresh(loan)
    if fine_obj:
        db.refresh(fine_obj)
    return loan, fine_obj


def renew_loan(db: Session, loan_id: int, actor: User) -> Loan:
    """Renew an eligible active loan and emit BOOK_RENEWED outbox event."""
    loan = db.scalar(select(Loan).where(Loan.id == loan_id))
    if not loan:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Loan not found")

    role_name = actor.role.name if actor.role else ""
    if role_name == "Student" and loan.user_id != actor.id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Cannot renew another member's loan")
    if loan.status != "active":
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Only active loans can be renewed")
    if loan.renew_count >= 2:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Maximum renewal limit (2) reached")

    copy = db.scalar(select(BookCopy).where(BookCopy.id == loan.copy_id))
    if not copy:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Copy not found")

    pending_res = db.scalar(
        select(func.count(Reservation.id)).where(
            Reservation.book_id == copy.book_id,
            Reservation.status.in_(["pending", "approved", "ready_for_pickup"]),
        )
    ) or 0
    if pending_res > 0:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Cannot renew: other members have active reservations on this book",
        )

    policy = get_policy_config(db)
    now = datetime.now(timezone.utc)
    base_due = loan.due_date if loan.due_date.tzinfo else loan.due_date.replace(tzinfo=timezone.utc)
    loan.due_date = max(base_due, now) + timedelta(days=int(policy["borrow_duration_days"]))
    loan.renew_count += 1

    book = db.scalar(select(Book).where(Book.id == copy.book_id))
    member = db.scalar(select(User).where(User.id == loan.user_id))
    category_name = book.categories[0].name if (book and book.categories) else "General"
    topic = get_topic_names()["circulation"]

    evt = LibraryEvent(
        event_id=str(uuid.uuid4()),
        event_type="BOOK_RENEWED",
        event_time=now,
        library_id=f"LIB-{copy.library_id:03d}",
        book_id=f"BOOK-{copy.book_id}",
        title=book.title if book else None,
        member_id=member.member_code if member else str(loan.user_id),
        category=category_name,
        material_type=book.material_type if book else "BOOK",
        quantity=1,
        source="LIVE",
        metadata={"loan_id": loan.id, "renew_count": loan.renew_count},
    )
    enqueue_outbox_event(db, topic, f"BOOK-{copy.book_id}", evt)
    db.commit()
    db.refresh(loan)
    return loan
