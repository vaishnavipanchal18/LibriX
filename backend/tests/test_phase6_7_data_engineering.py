"""Phase 6 & 7 tests: Official dataset adapters, quality inspection, and analytics APIs."""

from __future__ import annotations

from pathlib import Path

from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import sessionmaker

from backend.app.database import Base, build_engine, get_db
from backend.app.main import create_app
from backend.app.models.analytics import InstitutionalStatistic
from backend.app.routes.datasets_and_analytics import _sanitize_csv_cell
from backend.app.services.seed_service import run_seed
from data_engineering.adapters.official_adapters import (
    ingest_india_library_stats,
    iter_princeton_events,
    iter_seattle_monthly_events,
    iter_seattle_physical_events,
)
from data_engineering.validation.quality_inspector import inspect_csv_quality

RAW_DIR = Path(__file__).resolve().parents[2] / "datasets" / "raw"


def test_official_adapters_on_real_datasets(tmp_path: Path) -> None:
    # 1. Quality inspector on India PIB dataset
    india_csv = RAW_DIR / "india_statewise_public_libraries.csv"
    assert india_csv.exists(), "Official India PIB dataset missing"
    q_report = inspect_csv_quality(india_csv, chunk_size=100)
    assert q_report["total_rows_inspected"] == 36

    # 2. Seattle monthly adapter preserves checkout count in quantity
    seattle_monthly = RAW_DIR / "seattle_checkouts_monthly.csv"
    assert seattle_monthly.exists()
    events = list(iter_seattle_monthly_events(seattle_monthly, chunk_size=500, row_limit=10))
    assert len(events) == 10
    assert all(e.source == "HISTORICAL" and e.event_type == "AGGREGATED_CHECKOUT" for _, e in events)
    assert all(e.quantity >= 25 for _, e in events)

    # 3. Seattle physical adapter preserves exact checkoutdatetime
    seattle_phys = RAW_DIR / "seattle_physical_checkouts.csv"
    assert seattle_phys.exists()
    phys_events = list(iter_seattle_physical_events(seattle_phys, chunk_size=500, row_limit=5))
    assert len(phys_events) == 5
    assert all(e.event_type == "HISTORICAL_CHECKOUT" and e.quantity == 1 for _, e in phys_events)

    # 4. Princeton events adapter
    princeton_ev = RAW_DIR / "princeton_events.csv"
    assert princeton_ev.exists()
    p_events = list(iter_princeton_events(princeton_ev, chunk_size=1000, row_limit=5))
    assert len(p_events) == 5
    assert all(e.dataset_id == "princeton_events" for _, e in p_events)

    # 5. India library stats ingestion into DB
    eng = build_engine(f"sqlite:///{tmp_path / 'phase6.db'}")
    Base.metadata.create_all(bind=eng)
    Session = sessionmaker(bind=eng, autocommit=False, autoflush=False)
    with Session() as db:
        res = ingest_india_library_stats(db, india_csv)
        assert res["states_loaded"] == 36
        mh = db.scalar(select(InstitutionalStatistic).where(InstitutionalStatistic.region_or_state == "MAHARASHTRA"))
        assert mh is not None and mh.library_count == 12191


def test_csv_formula_sanitization_and_analytics_endpoints(tmp_path: Path) -> None:
    assert _sanitize_csv_cell("=CMD|' /C calc'!A0") == "'=CMD|' /C calc'!A0"
    assert _sanitize_csv_cell("+1+1") == "'+1+1"
    assert _sanitize_csv_cell("Normal Title") == "Normal Title"

    eng = build_engine(f"sqlite:///{tmp_path / 'phase7.db'}")
    Base.metadata.create_all(bind=eng)
    TestSession = sessionmaker(bind=eng, autocommit=False, autoflush=False)
    with TestSession() as db:
        run_seed(db)
        ingest_india_library_stats(db, RAW_DIR / "india_statewise_public_libraries.csv")

    app = create_app()

    def _override_db():
        db = TestSession()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = _override_db
    with TestClient(app) as client:
        ds_resp = client.get("/api/datasets")
        assert ds_resp.status_code == 200
        assert len(ds_resp.json()) == 14

        ov_resp = client.get("/api/analytics/overview")
        assert ov_resp.status_code == 200
        assert ov_resp.json()["operational"]["total_books"] >= 2

        inst_resp = client.get("/api/analytics/institutions?country=India")
        assert inst_resp.status_code == 200
        assert len(inst_resp.json()) == 36
