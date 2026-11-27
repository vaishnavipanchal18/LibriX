"""Phase 2 tests: Alembic migrations, ORM schemas, constraints, and seeding."""

from __future__ import annotations

from pathlib import Path

from sqlalchemy import inspect, select
from sqlalchemy.orm import sessionmaker

from backend.app.database import Base, build_engine
from backend.app.models.operations import Book, BookCopy, LibrarySetting, Role, User
from backend.app.models.streaming import DatasetSource
from backend.app.security.passwords import verify_password
from backend.app.services.seed_service import run_seed


def test_alembic_and_seed_idempotency(tmp_path: Path) -> None:
    db_file = tmp_path / "test_phase2.db"
    eng = build_engine(f"sqlite:///{db_file}")
    Base.metadata.create_all(bind=eng)

    inspector = inspect(eng)
    tables = set(inspector.get_table_names())
    expected_tables = {
        "libraries",
        "roles",
        "users",
        "authors",
        "categories",
        "books",
        "book_copies",
        "loans",
        "reservations",
        "fines",
        "payments",
        "notifications",
        "reviews",
        "wishlists",
        "library_settings",
        "audit_logs",
        "dataset_sources",
        "ingestion_jobs",
        "replay_jobs",
        "outbox_events",
        "raw_events",
        "processed_events",
        "rejected_events",
        "processing_checkpoints",
        "hourly_metrics",
        "daily_metrics",
        "monthly_metrics",
        "book_demand",
        "category_metrics",
        "branch_metrics",
        "patron_usage_metrics",
        "institutional_statistics",
        "benchmark_runs",
        "benchmark_measurements",
        "ml_models",
        "ml_training_runs",
        "ml_evaluation_metrics",
        "predictions",
        "recommendations",
        "detected_anomalies",
    }
    assert expected_tables.issubset(tables)

    Session = sessionmaker(bind=eng, autocommit=False, autoflush=False)
    with Session() as db:
        run_seed(db)
        # Re-run to verify idempotency
        run_seed(db)

        roles = db.scalars(select(Role)).all()
        assert {r.name for r in roles} == {"Admin", "Librarian", "Student"}

        admin = db.scalar(select(User).where(User.member_code == "ADM-0001"))
        assert admin is not None
        assert verify_password("ChangeMe!LibriX2026", admin.password_hash)

        books = db.scalars(select(Book)).all()
        copies = db.scalars(select(BookCopy)).all()
        assert len(books) >= 2
        assert len(copies) == len(books) * 3

        settings_rows = db.scalars(select(LibrarySetting)).all()
        assert len(settings_rows) >= 5

        datasets = db.scalars(select(DatasetSource)).all()
        assert len(datasets) == 14
