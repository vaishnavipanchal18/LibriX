"""Member management and ownership-protected profile routes."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from backend.app.database import get_db
from backend.app.models.operations import Loan, Reservation, User
from backend.app.security.deps import get_current_user, record_audit_log, require_roles

router = APIRouter(prefix="/api/members", tags=["Members"])


class MemberStatusUpdate(BaseModel):
    status: str


@router.get("")
def list_members(
    q: str | None = None,
    status_filter: str | None = Query(default=None, alias="status"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    _: User = Depends(require_roles("Admin", "Librarian")),
    db: Session = Depends(get_db),
) -> dict:
    """List library members with search and pagination (Librarian/Admin only)."""
    stmt = select(User)
    if q:
        pattern = f"%{q.strip()}%"
        stmt = stmt.where(
            or_(User.full_name.ilike(pattern), User.email.ilike(pattern), User.member_code.ilike(pattern))
        )
    if status_filter:
        stmt = stmt.where(User.status == status_filter)

    total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    users = db.scalars(stmt.order_by(User.created_at.desc()).offset((page - 1) * page_size).limit(page_size)).all()

    return {
        "total": total,
        "page": page,
        "page_size": page_size,
        "items": [
            {
                "id": u.id,
                "member_code": u.member_code,
                "email": u.email,
                "full_name": u.full_name,
                "role": u.role.name if u.role else "Student",
                "status": u.status,
                "department": u.department,
                "created_at": u.created_at,
            }
            for u in users
        ],
    }


@router.get("/{member_id}")
def get_member_detail(
    member_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    """Get member details with strict object-level access control."""
    role_name = current_user.role.name if current_user.role else ""
    if role_name == "Student" and current_user.id != member_id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Cannot view another member's profile")

    member = db.scalar(select(User).where(User.id == member_id))
    if not member:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Member not found")

    active_loans = db.scalar(
        select(func.count(Loan.id)).where(Loan.user_id == member.id, Loan.status.in_(["active", "overdue"]))
    ) or 0
    active_res = db.scalar(
        select(func.count(Reservation.id)).where(
            Reservation.user_id == member.id, Reservation.status.in_(["pending", "approved", "ready_for_pickup"])
        )
    ) or 0

    return {
        "id": member.id,
        "member_code": member.member_code,
        "email": member.email,
        "full_name": member.full_name,
        "role": member.role.name if member.role else "Student",
        "status": member.status,
        "department": member.department,
        "phone": member.phone,
        "active_loans": active_loans,
        "active_reservations": active_res,
        "created_at": member.created_at,
    }


@router.patch("/{member_id}/status")
def update_member_status(
    member_id: int,
    body: MemberStatusUpdate,
    actor: User = Depends(require_roles("Admin", "Librarian")),
    db: Session = Depends(get_db),
) -> dict:
    """Approve, suspend, or archive a member account."""
    if body.status not in ("pending", "active", "suspended", "archived"):
        raise HTTPException(status_code=400, detail="Invalid status")
    member = db.scalar(select(User).where(User.id == member_id))
    if not member:
        raise HTTPException(status_code=404, detail="Member not found")
    member.status = body.status
    record_audit_log(
        db,
        actor.id,
        "MEMBER_STATUS_UPDATED",
        entity_type="user",
        entity_id=str(member.id),
        details={"new_status": body.status},
    )
    db.commit()
    return {"id": member.id, "status": member.status}
