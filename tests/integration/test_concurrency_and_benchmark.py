"""Phase 11 tests: Concurrency double-issue guard and reproducible benchmark verification."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import sessionmaker

from backend.app.database import Base, build_engine
from backend.app.models.operations import BookCopy, Loan, User
from backend.app.schemas.library import LoanIssueRequest
from backend.app.services.library_service import issue_book
from backend.app.services.seed_service import run_seed
from scripts.benchmark.kafka_benchmark import run_local_pipeline_benchmark


def test_concurrent_issue_prevents_double_lending(tmp_path: Path) -> None:
    eng = build_engine(f"sqlite:///{tmp_path / 'concurrency.db'}")
    Base.metadata.create_all(bind=eng)
    Session = sessionmaker(bind=eng, autocommit=False, autoflush=False)

    with Session() as db:
        run_seed(db)
        librarian_id = db.scalar(select(User.id).where(User.member_code == "LIB-0001"))
        student_id = db.scalar(select(User.id).where(User.member_code == "STU-0001"))
        copy_id = db.scalar(select(BookCopy.id).limit(1))

    def _try_issue() -> str:
        with Session() as db:
            actor = db.get(User, librarian_id)
            try:
                issue_book(db, LoanIssueRequest(user_id=student_id, copy_id=copy_id), actor)
                return "ok"
            except (HTTPException, Exception):
                return "conflict"

    with ThreadPoolExecutor(max_workers=4) as pool:
        outcomes = list(pool.map(lambda _: _try_issue(), range(4)))

    assert outcomes.count("ok") == 1
    assert outcomes.count("conflict") == 3

    with Session() as db:
        active_loans = db.scalars(select(Loan).where(Loan.copy_id == copy_id, Loan.status == "active")).all()
        assert len(active_loans) == 1


def test_benchmark_runner_produces_real_metrics() -> None:
    res = run_local_pipeline_benchmark(event_count=200)
    assert res["events_tested"] == 200
    assert res["processed_eps"] > 0
    assert res["p95_latency_ms"] >= res["p50_latency_ms"]
