"""Content-based TF-IDF book recommendations, chronological interaction eval, and smart purchase scoring."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import joblib
import pandas as pd
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import linear_kernel
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from backend.app.models.operations import Book, BookCopy, Reservation


def train_tfidf_recommender(
    books_data: list[dict[str, Any]],
    model_dir: Path,
) -> dict[str, Any]:
    """Fit TF-IDF vectorizer over book metadata and store compact sparse matrix."""
    model_dir.mkdir(parents=True, exist_ok=True)
    if not books_data:
        return {"book_count": 0}

    corpus = [
        " ".join(
            [
                str(b.get("title", "")),
                " ".join(b.get("authors", [])),
                " ".join(b.get("categories", [])),
                str(b.get("subjects", "")),
                str(b.get("description", "")),
            ]
        )
        for b in books_data
    ]
    vectorizer = TfidfVectorizer(stop_words="english", max_features=5000)
    tfidf_matrix = vectorizer.fit_transform(corpus)

    artifact = {
        "vectorizer": vectorizer,
        "tfidf_matrix": tfidf_matrix,
        "book_ids": [b["id"] for b in books_data],
        "titles": [b["title"] for b in books_data],
    }
    artifact_path = model_dir / "tfidf_recommender.joblib"
    joblib.dump(artifact, artifact_path)
    return {"book_count": len(books_data), "artifact_path": str(artifact_path)}


def get_similar_books(book_id: int, model_dir: Path, top_k: int = 5) -> list[dict[str, Any]]:
    """Compute top-K sparse cosine similarity recommendations without dense N^2 matrix."""
    artifact_path = model_dir / "tfidf_recommender.joblib"
    if not artifact_path.exists():
        return []
    art = joblib.load(artifact_path)
    book_ids: list[int] = art["book_ids"]
    if book_id not in book_ids:
        return []

    idx = book_ids.index(book_id)
    tfidf_matrix = art["tfidf_matrix"]
    sims = linear_kernel(tfidf_matrix[idx : idx + 1], tfidf_matrix).flatten()
    ranked = sims.argsort()[::-1]

    recs = []
    for j in ranked:
        if book_ids[j] == book_id:
            continue
        recs.append(
            {
                "book_id": book_ids[j],
                "title": art["titles"][j],
                "similarity_score": round(float(sims[j]), 4),
                "reason": "Content similarity across title, author, and subject metadata (TF-IDF cosine)",
            }
        )
        if len(recs) >= top_k:
            break
    return recs


def evaluate_princeton_recommendations(princeton_events_csv: Path, test_size: float = 0.25) -> dict[str, Any]:
    """
    Evaluate popularity & co-occurrence recommendation on Princeton Shakespeare & Co. lending events
    using a chronological 75:25 interaction split.
    """
    if not princeton_events_csv.exists():
        return {"status": "dataset_missing"}

    df = pd.read_csv(princeton_events_csv, usecols=["event_type", "start_date", "member_ids", "item_title"], low_memory=False)
    df = df[df["event_type"].astype(str).str.contains("Borrow", case=False, na=False)].copy()
    df = df.dropna(subset=["start_date", "member_ids", "item_title"])
    df = df.sort_values("start_date").reset_index(drop=True)

    split_idx = int(len(df) * (1.0 - test_size))
    train_df = df.iloc[:split_idx]
    test_df = df.iloc[split_idx:]

    top_items = train_df["item_title"].value_counts().head(10).index.tolist()
    test_by_member = test_df.groupby("member_ids")["item_title"].apply(set)

    precisions = []
    recalls = []
    k = 5
    rec_set = set(top_items[:k])
    for actual_items in test_by_member:
        if not actual_items:
            continue
        hits = len(rec_set & actual_items)
        precisions.append(hits / k)
        recalls.append(hits / len(actual_items))

    return {
        "dataset_source": princeton_events_csv.name,
        "split_strategy": "chronological_75_25",
        "train_interactions": len(train_df),
        "test_interactions": len(test_df),
        "precision_at_5": round(float(sum(precisions) / len(precisions)), 4) if precisions else 0.0,
        "recall_at_5": round(float(sum(recalls) / len(recalls)), 4) if recalls else 0.0,
        "top_historical_titles": top_items[:5],
    }


def compute_purchase_recommendations(db: Session, limit: int = 10) -> list[dict[str, Any]]:
    """Explainable purchase recommendations comparing operational inventory vs active reservations."""
    books = db.scalars(select(Book).where(Book.is_archived.is_(False))).all()
    recs = []
    for b in books:
        total_copies = db.scalar(select(func.count(BookCopy.id)).where(BookCopy.book_id == b.id)) or 0
        avail_copies = db.scalar(
            select(func.count(BookCopy.id)).where(BookCopy.book_id == b.id, BookCopy.status == "available")
        ) or 0
        waiting_res = db.scalar(
            select(func.count(Reservation.id)).where(
                Reservation.book_id == b.id,
                Reservation.status.in_(["pending", "approved", "ready_for_pickup"]),
            )
        ) or 0

        availability_ratio = (avail_copies / total_copies) if total_copies > 0 else 0.0
        pressure_score = round((waiting_res * 2.5) + ((1.0 - availability_ratio) * 3.0), 2)
        if waiting_res > 0 or avail_copies <= 1:
            recs.append(
                {
                    "book_id": b.id,
                    "title": b.title,
                    "total_copies": total_copies,
                    "available_copies": avail_copies,
                    "waiting_reservations": waiting_res,
                    "availability_ratio": round(availability_ratio, 2),
                    "priority_score": pressure_score,
                    "reason": (
                        f"{waiting_res} active reservation(s) with {avail_copies}/{total_copies} copies available"
                        if waiting_res > 0
                        else f"Low operational stock ({avail_copies}/{total_copies} available)"
                    ),
                }
            )
    recs.sort(key=lambda r: r["priority_score"], reverse=True)
    return recs[:limit]
