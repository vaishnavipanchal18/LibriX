"""CLI entrypoint for LibriX ML training & evaluation (mandatory 75:25 split)."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from backend.app.config import get_settings
from machine_learning.anomaly_detection.anomaly_detector import train_and_evaluate_anomaly_detector
from machine_learning.forecasting.demand_forecaster import train_and_evaluate_forecasting
from machine_learning.recommendations.recommender import (
    evaluate_princeton_recommendations,
    train_tfidf_recommender,
)
from machine_learning.segmentation.patron_segmentation import train_and_evaluate_segmentation


def run_training_pipeline(test_size: float = 0.25, seed: int = 42) -> dict:
    """Run all eligible ML training and evaluation pipelines using 75:25 split."""
    if not (0.20 <= test_size <= 0.30):
        raise ValueError("test_size must be around 0.25 (mandatory 75:25 split policy)")

    settings = get_settings()
    raw_dir = settings.dataset_dir_path
    model_dir = settings.ml_model_dir_path
    eval_dir = Path(__file__).resolve().parent / "evaluation"
    eval_dir.mkdir(parents=True, exist_ok=True)

    summary: dict = {"test_size": test_size, "train_size": round(1.0 - test_size, 2), "seed": seed}

    seattle_csv = raw_dir / "seattle_checkouts_monthly.csv"
    if seattle_csv.exists():
        summary["forecasting"] = train_and_evaluate_forecasting(
            seattle_csv, model_dir, eval_dir, test_size=test_size, random_seed=seed
        )
        summary["anomaly_detection"] = train_and_evaluate_anomaly_detector(
            seattle_csv, model_dir, eval_dir, test_size=test_size, random_seed=seed
        )

    princeton_events = raw_dir / "princeton_events.csv"
    if princeton_events.exists():
        summary["princeton_recommendation_eval"] = evaluate_princeton_recommendations(
            princeton_events, test_size=test_size
        )

    sf_csv = raw_dir / "sf_library_usage.csv"
    if sf_csv.exists():
        summary["patron_segmentation"] = train_and_evaluate_segmentation(
            sf_csv, model_dir, eval_dir, test_size=test_size, random_seed=seed
        )

    # Train TF-IDF content recommender from seeded catalog if DB exists
    try:
        from sqlalchemy import select

        from backend.app.database import SessionLocal
        from backend.app.models.operations import Book

        with SessionLocal() as db:
            books = db.scalars(select(Book).where(Book.is_archived.is_(False))).all()
            books_data = [
                {
                    "id": b.id,
                    "title": b.title,
                    "authors": [a.name for a in b.authors],
                    "categories": [c.name for c in b.categories],
                    "subjects": b.subjects or "",
                    "description": b.description or "",
                }
                for b in books
            ]
            if books_data:
                summary["tfidf_recommender"] = train_tfidf_recommender(books_data, model_dir)
    except Exception:
        pass

    (eval_dir / "ml_summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    return summary


def main() -> None:
    parser = argparse.ArgumentParser(description="Train LibriX ML models with 75:25 split")
    parser.add_argument("--test-size", type=float, default=0.25, help="Held-out test ratio (default: 0.25)")
    parser.add_argument("--seed", type=int, default=42, help="Random seed")
    args = parser.parse_args()

    summary = run_training_pipeline(test_size=args.test_size, seed=args.seed)
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
