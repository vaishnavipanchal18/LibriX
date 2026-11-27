"""Library operations routes: loans, returns, renewals, reservations, fines, notifications, settings, audit."""

from __future__ import annotations

import secrets
import uuid
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from backend.app.database import get_db
from backend.app.models.operations import (
    AuditLog,
    Book,
    Fine,
    LibrarySetting,
    Loan,
    Notification,
    Payment,
    Reservation,
    User,
)
from backend.app.schemas.library import (
    FinePaymentRequest,
    LoanIssueRequest,
    LoanRenewRequest,
    LoanReturnRequest,
    PolicyUpdateRequest,
    ReservationCreate,
    ReservationUpdate,
)
from backend.app.security.deps import get_current_user, record_audit_log, require_roles
from backend.app.services.library_service import (
    enqueue_outbox_event,
    get_policy_config,
    issue_book,
    renew_loan,
    return_book,
)
from streaming.schemas.event_schema import LibraryEvent
from streaming.topic_config.topics import get_topic_names

router = APIRouter(prefix="/api", tags=["Library Operations"])


def _serialize_loan(loan: Loan) -> dict:
    book = loan.copy.book if loan.copy else None
    return {
        "id": loan.id,
        "copy_id": loan.copy_id,
        "barcode": loan.copy.barcode if loan.copy else None,
        "accession_number": loan.copy.accession_number if loan.copy else None,
        "book_id": book.id if book else None,
        "book_title": book.title if book else None,
        "user_id": loan.user_id,
        "member_name": loan.user.full_name if loan.user else None,
        "member_code": loan.user.member_code if loan.user else None,
        "issued_at": loan.issued_at,
        "due_date": loan.due_date,
        "returned_at": loan.returned_at,
        "renew_count": loan.renew_count,
        "status": loan.status,
    }


@router.post("/loans/issue", status_code=status.HTTP_201_CREATED)
def api_issue_loan(
    req: LoanIssueRequest,
    actor: User = Depends(require_roles("Admin", "Librarian")),
    db: Session = Depends(get_db),
) -> dict:
    loan = issue_book(db, req, actor)
    record_audit_log(db, actor.id, "LOAN_ISSUED", entity_type="loan", entity_id=str(loan.id))
    db.commit()
    return _serialize_loan(loan)


@router.post("/loans/return")
def api_return_loan(
    req: LoanReturnRequest,
    actor: User = Depends(require_roles("Admin", "Librarian")),
    db: Session = Depends(get_db),
) -> dict:
    loan, fine = return_book(db, req, actor)
    record_audit_log(db, actor.id, "LOAN_RETURNED", entity_type="loan", entity_id=str(loan.id))
    db.commit()
    return {
        "loan": _serialize_loan(loan),
        "fine": {"id": fine.id, "amount": float(fine.amount), "status": fine.status} if fine else None,
    }


@router.post("/loans/renew")
def api_renew_loan(
    req: LoanRenewRequest,
    actor: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    loan = renew_loan(db, req.loan_id, actor)
    return _serialize_loan(loan)


@router.get("/loans/active")
def list_active_loans(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[dict]:
    stmt = select(Loan).where(Loan.status.in_(["active", "overdue"]))
    if (user.role.name if user.role else "") == "Student":
        stmt = stmt.where(Loan.user_id == user.id)
    loans = db.scalars(stmt.order_by(Loan.due_date.asc())).all()
    return [_serialize_loan(loan) for loan in loans]


@router.get("/loans/history")
def list_loan_history(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=1, le=100),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    stmt = select(Loan)
    if (user.role.name if user.role else "") == "Student":
        stmt = stmt.where(Loan.user_id == user.id)
    total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    loans = db.scalars(stmt.order_by(Loan.issued_at.desc()).offset((page - 1) * page_size).limit(page_size)).all()
    return {"total": total, "page": page, "page_size": page_size, "items": [_serialize_loan(loan) for loan in loans]}


@router.get("/loans/overdue")
def list_overdue_loans(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[dict]:
    now = datetime.now(timezone.utc)
    stmt = select(Loan).where(Loan.status.in_(["active", "overdue"]), Loan.due_date < now)
    if (user.role.name if user.role else "") == "Student":
        stmt = stmt.where(Loan.user_id == user.id)
    loans = db.scalars(stmt.order_by(Loan.due_date.asc())).all()
    return [_serialize_loan(loan) for loan in loans]


@router.get("/reservations")
def list_reservations(user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> list[dict]:
    stmt = select(Reservation)
    if (user.role.name if user.role else "") == "Student":
        stmt = stmt.where(Reservation.user_id == user.id)
    rows = db.scalars(stmt.order_by(Reservation.requested_at.desc())).all()
    return [
        {
            "id": r.id,
            "book_id": r.book_id,
            "book_title": r.book.title if r.book else None,
            "user_id": r.user_id,
            "member_name": r.user.full_name if r.user else None,
            "queue_position": r.queue_position,
            "status": r.status,
            "requested_at": r.requested_at,
            "expires_at": r.expires_at,
        }
        for r in rows
    ]


@router.post("/reservations", status_code=status.HTTP_201_CREATED)
def create_reservation(
    req: ReservationCreate,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    book = db.scalar(select(Book).where(Book.id == req.book_id, Book.is_archived.is_(False)))
    if not book:
        raise HTTPException(status_code=404, detail="Book not found")

    existing = db.scalar(
        select(Reservation).where(
            Reservation.book_id == req.book_id,
            Reservation.user_id == user.id,
            Reservation.status.in_(["pending", "approved", "ready_for_pickup"]),
        )
    )
    if existing:
        raise HTTPException(status_code=409, detail="You already have an active reservation for this book")

    queue_pos = (
        db.scalar(
            select(func.count(Reservation.id)).where(
                Reservation.book_id == req.book_id,
                Reservation.status.in_(["pending", "approved", "ready_for_pickup"]),
            )
        )
        or 0
    ) + 1

    res = Reservation(
        book_id=req.book_id,
        user_id=user.id,
        library_id=req.library_id or 1,
        queue_position=queue_pos,
        status="pending",
    )
    db.add(res)
    db.flush()

    enqueue_outbox_event(
        db,
        get_topic_names()["reservations"],
        f"BOOK-{book.id}",
        LibraryEvent(
            event_id=str(uuid.uuid4()),
            event_type="BOOK_RESERVED",
            event_time=datetime.now(timezone.utc),
            library_id=f"LIB-{(req.library_id or 1):03d}",
            book_id=f"BOOK-{book.id}",
            title=book.title,
            member_id=user.member_code,
            category=book.categories[0].name if book.categories else "General",
            quantity=1,
            source="LIVE",
            metadata={"reservation_id": res.id, "queue_position": queue_pos},
        ),
    )
    db.commit()
    return {"id": res.id, "book_id": res.book_id, "queue_position": res.queue_position, "status": res.status}


@router.patch("/reservations/{reservation_id}")
def update_reservation(
    reservation_id: int,
    req: ReservationUpdate,
    actor: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    res = db.scalar(select(Reservation).where(Reservation.id == reservation_id))
    if not res:
        raise HTTPException(status_code=404, detail="Reservation not found")

    role_name = actor.role.name if actor.role else ""
    if role_name == "Student":
        if res.user_id != actor.id or req.status != "cancelled":
            raise HTTPException(status_code=403, detail="Students can only cancel their own reservations")

    res.status = req.status
    if req.status == "cancelled":
        enqueue_outbox_event(
            db,
            get_topic_names()["reservations"],
            f"BOOK-{res.book_id}",
            LibraryEvent(
                event_id=str(uuid.uuid4()),
                event_type="RESERVATION_CANCELLED",
                event_time=datetime.now(timezone.utc),
                book_id=f"BOOK-{res.book_id}",
                member_id=actor.member_code,
                quantity=1,
                source="LIVE",
            ),
        )
    db.commit()
    return {"id": res.id, "status": res.status}


@router.get("/fines")
def list_fines(user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> list[dict]:
    stmt = select(Fine)
    if (user.role.name if user.role else "") == "Student":
        stmt = stmt.where(Fine.user_id == user.id)
    fines = db.scalars(stmt.order_by(Fine.created_at.desc())).all()
    return [
        {
            "id": f.id,
            "loan_id": f.loan_id,
            "user_id": f.user_id,
            "member_name": f.user.full_name if f.user else None,
            "amount": float(f.amount),
            "paid_amount": float(f.paid_amount),
            "balance": float(f.amount - f.paid_amount),
            "status": f.status,
            "reason": f.reason,
            "created_at": f.created_at,
        }
        for f in fines
    ]


@router.post("/fines/{fine_id}/payment")
def record_fine_payment(
    fine_id: int,
    req: FinePaymentRequest,
    actor: User = Depends(require_roles("Admin", "Librarian")),
    db: Session = Depends(get_db),
) -> dict:
    fine = db.scalar(select(Fine).where(Fine.id == fine_id))
    if not fine:
        raise HTTPException(status_code=404, detail="Fine not found")
    if fine.status in ("paid", "waived"):
        raise HTTPException(status_code=400, detail=f"Fine is already '{fine.status}'")

    remaining = fine.amount - fine.paid_amount
    pay_amt = min(req.amount, remaining)
    receipt = f"RCPT-{datetime.now(timezone.utc).strftime('%Y%m%d')}-{secrets.token_hex(4).upper()}"

    db.add(
        Payment(
            fine_id=fine.id,
            recorded_by=actor.id,
            amount=pay_amt,
            method=req.method,
            receipt_number=receipt,
        )
    )
    fine.paid_amount = fine.paid_amount + pay_amt
    if fine.paid_amount >= fine.amount:
        fine.status = "paid"
        fine.resolved_at = datetime.now(timezone.utc)
    else:
        fine.status = "partial"

    db.add(
        Notification(
            user_id=fine.user_id,
            category="fine_paid",
            title="Fine Payment Recorded",
            message=f"Payment of INR {pay_amt:.2f} received. Receipt: {receipt}.",
        )
    )
    record_audit_log(db, actor.id, "FINE_PAYMENT_RECORDED", entity_type="fine", entity_id=str(fine.id))
    db.commit()
    return {"fine_id": fine.id, "paid_amount": float(fine.paid_amount), "status": fine.status, "receipt_number": receipt}


@router.post("/fines/{fine_id}/waive")
def waive_fine(
    fine_id: int,
    actor: User = Depends(require_roles("Admin", "Librarian")),
    db: Session = Depends(get_db),
) -> dict:
    fine = db.scalar(select(Fine).where(Fine.id == fine_id))
    if not fine:
        raise HTTPException(status_code=404, detail="Fine not found")
    fine.status = "waived"
    fine.resolved_at = datetime.now(timezone.utc)
    record_audit_log(db, actor.id, "FINE_WAIVED", entity_type="fine", entity_id=str(fine.id))
    db.commit()
    return {"fine_id": fine.id, "status": fine.status}


@router.get("/notifications")
def list_notifications(user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> list[dict]:
    rows = db.scalars(
        select(Notification).where(Notification.user_id == user.id).order_by(Notification.created_at.desc()).limit(50)
    ).all()
    return [
        {
            "id": n.id,
            "category": n.category,
            "title": n.title,
            "message": n.message,
            "is_read": n.is_read,
            "created_at": n.created_at,
        }
        for n in rows
    ]


@router.patch("/notifications/{notification_id}/read")
def mark_notification_read(
    notification_id: int,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    n = db.scalar(select(Notification).where(Notification.id == notification_id, Notification.user_id == user.id))
    if not n:
        raise HTTPException(status_code=404, detail="Notification not found")
    n.is_read = True
    db.commit()
    return {"id": n.id, "is_read": True}


@router.get("/settings")
def get_settings_endpoint(db: Session = Depends(get_db)) -> dict:
    return get_policy_config(db)


@router.patch("/settings")
def update_settings_endpoint(
    req: PolicyUpdateRequest,
    actor: User = Depends(require_roles("Admin")),
    db: Session = Depends(get_db),
) -> dict:
    mapping = {
        "borrow_duration_days": req.borrow_duration_days,
        "max_active_loans": req.max_active_loans,
        "fine_per_overdue_day": req.fine_per_overdue_day,
        "max_overdue_fine": req.max_overdue_fine,
        "reservation_hold_days": req.reservation_hold_days,
    }
    for k, val in mapping.items():
        if val is not None:
            row = db.scalar(select(LibrarySetting).where(LibrarySetting.key == k))
            if row:
                row.value = str(val)
            else:
                db.add(LibrarySetting(key=k, value=str(val)))
    record_audit_log(db, actor.id, "SETTINGS_UPDATED", entity_type="library_settings", details=req.model_dump(exclude_none=True))
    db.commit()
    return get_policy_config(db)


@router.get("/audit-logs")
def list_audit_logs(
    limit: int = Query(default=100, ge=1, le=500),
    _: User = Depends(require_roles("Admin")),
    db: Session = Depends(get_db),
) -> list[dict]:
    rows = db.scalars(select(AuditLog).order_by(AuditLog.created_at.desc()).limit(limit)).all()
    return [
        {
            "id": a.id,
            "user_id": a.user_id,
            "action": a.action,
            "entity_type": a.entity_type,
            "entity_id": a.entity_id,
            "details": a.details,
            "ip_address": a.ip_address,
            "created_at": a.created_at,
        }
        for a in rows
    ]
