"""Phase 4 tests: Auth, RBAC, object-level access control, loans, fines, reservations, and outbox."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path

from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import sessionmaker

from backend.app.config import get_settings
from backend.app.database import Base, build_engine, get_db
from backend.app.main import create_app
from backend.app.models.operations import BookCopy
from backend.app.models.streaming import OutboxEvent
from backend.app.services.library_service import calculate_due_date, calculate_overdue_fine
from backend.app.services.seed_service import run_seed


def test_fine_and_due_date_calculations() -> None:
    issued = datetime(2026, 11, 1, 10, 0, tzinfo=timezone.utc)
    due = calculate_due_date(issued, 14)
    assert due == datetime(2026, 11, 15, 10, 0, tzinfo=timezone.utc)

    # On-time return -> 0 fine
    days, fine = calculate_overdue_fine(due, due, fine_per_day=5.0, max_fine=500.0)
    assert days == 0 and fine == Decimal("0.00")

    # 3 days late -> INR 15.00
    days3, fine3 = calculate_overdue_fine(due, due + timedelta(days=3), fine_per_day=5.0, max_fine=500.0)
    assert days3 == 3 and fine3 == Decimal("15.00")

    # 150 days late -> capped at INR 500.00
    days_cap, fine_cap = calculate_overdue_fine(due, due + timedelta(days=150), fine_per_day=5.0, max_fine=500.0)
    assert days_cap == 150 and fine_cap == Decimal("500.00")


def test_full_api_rbac_and_circulation_lifecycle(tmp_path: Path, monkeypatch) -> None:
    db_url = f"sqlite:///{tmp_path / 'phase4.db'}"
    monkeypatch.setenv("DATABASE_URL", db_url)
    get_settings.cache_clear()

    eng = build_engine(db_url)
    Base.metadata.create_all(bind=eng)
    TestSession = sessionmaker(bind=eng, autocommit=False, autoflush=False)

    with TestSession() as db:
        run_seed(db)

    app = create_app()

    def _override_db():
        db = TestSession()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = _override_db

    with TestClient(app) as client:
        # 1. Health endpoints
        assert client.get("/health/live").status_code == 200
        assert client.get("/health/ready").json()["database"]["connected"] is True

        # 2. Register a second student (public registration -> always Student)
        reg = client.post(
            "/api/auth/register",
            json={"email": "student2@librix.edu", "full_name": "Riya Verma", "password": "Password123!"},
        )
        assert reg.status_code == 201
        assert reg.json()["role"] == "Student"
        student2_id = reg.json()["id"]

        # 3. Login as Student 1, Librarian, Admin
        stu_login = client.post("/api/auth/login", json={"email": "student@librix.local", "password": "ChangeMe!LibriXStu2026"})
        assert stu_login.status_code == 200
        stu_token = stu_login.json()["access_token"]
        stu1_id = stu_login.json()["user"]["id"]

        lib_login = client.post("/api/auth/login", json={"email": "librarian@librix.local", "password": "ChangeMe!LibriXLib2026"})
        assert lib_login.status_code == 200
        lib_token = lib_login.json()["access_token"]

        adm_login = client.post("/api/auth/login", json={"email": "admin@librix.local", "password": "ChangeMe!LibriX2026"})
        assert adm_login.status_code == 200
        adm_token = adm_login.json()["access_token"]

        # 4. Object-level access control: Student 1 cannot view Student 2's profile
        assert client.get(f"/api/members/{student2_id}", headers={"Authorization": f"Bearer {stu_token}"}).status_code == 403
        assert client.get(f"/api/members/{stu1_id}", headers={"Authorization": f"Bearer {stu_token}"}).status_code == 200

        # 5. RBAC: Student cannot issue books or update settings
        assert (
            client.post(
                "/api/loans/issue",
                json={"user_id": stu1_id, "book_id": 1},
                headers={"Authorization": f"Bearer {stu_token}"},
            ).status_code
            == 403
        )
        assert (
            client.patch(
                "/api/settings",
                json={"max_active_loans": 5},
                headers={"Authorization": f"Bearer {lib_token}"},
            ).status_code
            == 403
        )
        assert (
            client.patch(
                "/api/settings",
                json={"max_active_loans": 4},
                headers={"Authorization": f"Bearer {adm_token}"},
            ).status_code
            == 200
        )

        # 6. Browse books & find first copy
        books_resp = client.get("/api/books?page_size=5")
        assert books_resp.status_code == 200
        first_book_id = books_resp.json()["items"][0]["id"]
        book_detail = client.get(f"/api/books/{first_book_id}").json()
        first_copy_id = book_detail["copies"][0]["id"]

        # 7. Librarian issues copy to Student 1
        issue_resp = client.post(
            "/api/loans/issue",
            json={"user_id": stu1_id, "copy_id": first_copy_id},
            headers={"Authorization": f"Bearer {lib_token}"},
        )
        assert issue_resp.status_code == 201
        loan_id = issue_resp.json()["id"]

        # 8. Double-issue prevention on the same physical copy -> 409 Conflict
        dup_issue = client.post(
            "/api/loans/issue",
            json={"user_id": student2_id, "copy_id": first_copy_id},
            headers={"Authorization": f"Bearer {lib_token}"},
        )
        assert dup_issue.status_code == 409

        # 9. Student 2 reserves the book while Student 1 holds it
        res_resp = client.post(
            "/api/reservations",
            json={"book_id": first_book_id},
            headers={"Authorization": f"Bearer {client.post('/api/auth/login', json={'email': 'student2@librix.edu', 'password': 'Password123!'}).json()['access_token']}"},
        )
        assert res_resp.status_code == 201

        # 10. Return book -> promotes Student 2's reservation to ready_for_pickup & emits outbox event
        ret_resp = client.post(
            "/api/loans/return",
            json={"loan_id": loan_id},
            headers={"Authorization": f"Bearer {lib_token}"},
        )
        assert ret_resp.status_code == 200
        assert ret_resp.json()["loan"]["status"] == "returned"

        with TestSession() as db:
            copy = db.scalar(select(BookCopy).where(BookCopy.id == first_copy_id))
            assert copy.status == "reserved"
            outbox_types = [e.event_type for e in db.scalars(select(OutboxEvent)).all()]
            assert "BOOK_BORROWED" in outbox_types
            assert "BOOK_RESERVED" in outbox_types
            assert "BOOK_RETURNED" in outbox_types
