"""Phase 8 tests: Mandatory 75:25 ML splitting, chronological forecasting, TF-IDF, and anomaly detection."""

from __future__ import annotations

from pathlib import Path

from machine_learning.anomaly_detection.anomaly_detector import train_and_evaluate_anomaly_detector
from machine_learning.forecasting.demand_forecaster import train_and_evaluate_forecasting
from machine_learning.recommendations.recommender import get_similar_books, train_tfidf_recommender

RAW_DIR = Path(__file__).resolve().parents[2] / "datasets" / "raw"


def test_demand_forecasting_75_25_chronological_split(tmp_path: Path) -> None:
    seattle_csv = RAW_DIR / "seattle_checkouts_monthly.csv"
    assert seattle_csv.exists()

    report = train_and_evaluate_forecasting(
        seattle_csv,
        model_dir=tmp_path / "models",
        eval_dir=tmp_path / "eval",
        test_size=0.25,
        random_seed=42,
    )
    total = report["total_months"]
    assert report["train_count"] == int(total * 0.75)
    assert report["test_count"] == total - report["train_count"]
    assert report["split_strategy"] == "chronological_75_25_no_shuffle"
    assert report["train_period"].split(" to ")[1] < report["test_period"].split(" to ")[0]
    assert len(report["future_forecasts"]) == 6
    assert "MAE" in report["models"][report["best_model"]]
    assert "RMSE" in report["models"][report["best_model"]]


def test_anomaly_detection_and_tfidf_recommendations(tmp_path: Path) -> None:
    seattle_csv = RAW_DIR / "seattle_checkouts_monthly.csv"
    anom = train_and_evaluate_anomaly_detector(
        seattle_csv,
        model_dir=tmp_path / "models",
        eval_dir=tmp_path / "eval",
        test_size=0.25,
    )
    assert anom["train_count"] + anom["test_count"] > 50
    assert anom["injected_spike_detected"] is True

    books = [
        {"id": 1, "title": "Distributed Systems with Apache Kafka", "authors": ["Martin"], "categories": ["Big Data"], "subjects": "Kafka streaming", "description": "Event streaming"},
        {"id": 2, "title": "Real-Time Kafka Stream Processing", "authors": ["Gwen"], "categories": ["Big Data"], "subjects": "Kafka pipelines", "description": "Streaming architecture"},
        {"id": 3, "title": "Victorian Poetry Anthology", "authors": ["Tennyson"], "categories": ["Poetry"], "subjects": "Literature", "description": "Classic poems"},
    ]
    train_tfidf_recommender(books, tmp_path / "models")
    recs = get_similar_books(1, tmp_path / "models", top_k=2)
    assert len(recs) == 2
    assert recs[0]["book_id"] == 2
