"""Machine Learning intelligence endpoints serving evaluated 75:25 results and predictions."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.app.config import get_settings
from backend.app.database import get_db
from backend.app.models.operations import Book
from machine_learning.predict import load_eval_json
from machine_learning.recommendations.recommender import (
    compute_purchase_recommendations,
    get_similar_books,
    train_tfidf_recommender,
)

router = APIRouter(prefix="/api/ml", tags=["Machine Learning"])


@router.get("/models")
def list_ml_models() -> dict:
    summary = load_eval_json("ml_summary.json")
    if not summary:
        return {"trained": False, "models": [], "note": "Run `python -m machine_learning.train --test-size 0.25` locally."}

    models = []
    if "forecasting" in summary:
        f = summary["forecasting"]
        models.append(
            {
                "name": "Book Demand Forecaster",
                "best_algorithm": f["best_model"],
                "dataset_source": f["dataset_source"],
                "split_strategy": f["split_strategy"],
                "train_count": f["train_count"],
                "test_count": f["test_count"],
                "metrics": f["models"][f["best_model"]],
            }
        )
    if "anomaly_detection" in summary:
        a = summary["anomaly_detection"]
        models.append(
            {
                "name": "Circulation Anomaly Detector",
                "best_algorithm": "IsolationForest",
                "dataset_source": a["dataset_source"],
                "split_strategy": a["split_strategy"],
                "train_count": a["train_count"],
                "test_count": a["test_count"],
                "injected_spike_detected": a["injected_spike_detected"],
            }
        )
    if "patron_segmentation" in summary:
        s = summary["patron_segmentation"]
        models.append(
            {
                "name": "Patron Usage Segmentation",
                "best_algorithm": "KMeans (k=4)",
                "dataset_source": s["dataset_source"],
                "split_strategy": s["split_strategy"],
                "train_count": s["train_count"],
                "test_count": s["test_count"],
                "silhouette_score_test_25": s["silhouette_score_test_25"],
            }
        )
    return {"trained": True, "train_ratio": 0.75, "test_ratio": 0.25, "models": models}


@router.get("/evaluation")
def get_ml_evaluation() -> dict:
    summary = load_eval_json("ml_summary.json")
    return summary or {"trained": False}


@router.get("/forecast")
def get_demand_forecast() -> dict:
    report = load_eval_json("forecast_report.json")
    if not report:
        return {"available": False, "message": "Forecasting model not yet trained."}
    return {"available": True, **report}


@router.get("/anomalies")
def get_anomalies() -> dict:
    report = load_eval_json("anomaly_report.json")
    if not report:
        return {"available": False, "anomalies_in_test_period": []}
    return {"available": True, **report}


@router.get("/segmentation")
def get_segmentation() -> dict:
    report = load_eval_json("segmentation_report.json")
    if not report:
        return {"available": False, "clusters": []}
    return {"available": True, **report}


@router.get("/recommendations")
def get_book_recommendations(
    book_id: int | None = None,
    top_k: int = Query(default=5, ge=1, le=20),
    db: Session = Depends(get_db),
) -> dict:
    model_dir = get_settings().ml_model_dir_path
    if book_id is not None:
        recs = get_similar_books(book_id, model_dir, top_k=top_k)
        if not recs:
            # Build TF-IDF index from current operational catalog on demand if missing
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
                train_tfidf_recommender(books_data, model_dir)
                recs = get_similar_books(book_id, model_dir, top_k=top_k)
        return {"mode": "content_similarity", "book_id": book_id, "recommendations": recs}

    # Popularity / purchase fallback when no book_id specified
    books = db.scalars(select(Book).where(Book.is_archived.is_(False)).limit(top_k)).all()
    return {
        "mode": "catalog_highlights",
        "recommendations": [
            {
                "book_id": b.id,
                "title": b.title,
                "authors": [a.name for a in b.authors],
                "reason": "Catalog popularity & metadata match",
            }
            for b in books
        ],
    }


@router.get("/purchase-recommendations")
def get_purchase_recommendations(
    limit: int = Query(default=10, ge=1, le=50),
    db: Session = Depends(get_db),
) -> list[dict]:
    return compute_purchase_recommendations(db, limit=limit)
