"""Anonymized patron usage segmentation using K-Means (75:25 split)."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import joblib
import pandas as pd
from sklearn.cluster import KMeans
from sklearn.metrics import silhouette_score
from sklearn.model_selection import train_test_split
from sklearn.preprocessing import StandardScaler


def train_and_evaluate_segmentation(
    sf_usage_csv: Path,
    model_dir: Path,
    eval_dir: Path,
    test_size: float = 0.25,
    random_seed: int = 42,
) -> dict[str, Any]:
    """Fit StandardScaler + KMeans on 75% training slice and evaluate silhouette score on held-out 25%."""
    model_dir.mkdir(parents=True, exist_ok=True)
    eval_dir.mkdir(parents=True, exist_ok=True)

    df = pd.read_csv(
        sf_usage_csv,
        usecols=["Total Checkouts", "Total Renewals", "Patron Type Definition"],
        nrows=60000,
        low_memory=False,
    ).dropna()
    X = df[["Total Checkouts", "Total Renewals"]].values.astype(float)

    X_train, X_test = train_test_split(X, test_size=test_size, random_state=random_seed)

    scaler = StandardScaler()
    X_train_scaled = scaler.fit_transform(X_train)
    X_test_scaled = scaler.transform(X_test)

    kmeans = KMeans(n_clusters=4, random_state=random_seed, n_init=10)
    kmeans.fit(X_train_scaled)

    test_labels = kmeans.predict(X_test_scaled)
    sil = float(silhouette_score(X_test_scaled[:5000], test_labels[:5000]))

    artifact_path = model_dir / "patron_kmeans.joblib"
    joblib.dump({"scaler": scaler, "kmeans": kmeans}, artifact_path)

    centers = scaler.inverse_transform(kmeans.cluster_centers_)
    clusters = [
        {
            "cluster_id": idx,
            "avg_checkouts": round(float(c[0]), 1),
            "avg_renewals": round(float(c[1]), 1),
        }
        for idx, c in enumerate(centers)
    ]

    report = {
        "dataset_source": sf_usage_csv.name,
        "split_strategy": "random_75_25_split_seed_42",
        "train_count": len(X_train),
        "test_count": len(X_test),
        "silhouette_score_test_25": round(sil, 4),
        "clusters": clusters,
        "artifact_path": str(artifact_path),
    }
    (eval_dir / "segmentation_report.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    return report
