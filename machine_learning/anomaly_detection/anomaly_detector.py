"""Anomaly detection on circulation time series using Isolation Forest (75:25 split)."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import joblib
import numpy as np
from sklearn.ensemble import IsolationForest

from machine_learning.forecasting.demand_forecaster import load_seattle_monthly_series


def train_and_evaluate_anomaly_detector(
    seattle_monthly_csv: Path,
    model_dir: Path,
    eval_dir: Path,
    test_size: float = 0.25,
    random_seed: int = 42,
) -> dict[str, Any]:
    """Fit Isolation Forest on earliest 75% of monthly checkouts; evaluate on held-out 25% + injected spike."""
    model_dir.mkdir(parents=True, exist_ok=True)
    eval_dir.mkdir(parents=True, exist_ok=True)

    df = load_seattle_monthly_series(seattle_monthly_csv)
    df["pct_change"] = df["checkouts"].pct_change().fillna(0.0)
    df["rolling_mean_3"] = df["checkouts"].rolling(3).mean().bfill()
    df["deviation_from_ma3"] = df["checkouts"] - df["rolling_mean_3"]

    split_idx = int(len(df) * (1.0 - test_size))
    train_df = df.iloc[:split_idx].copy()
    test_df = df.iloc[split_idx:].copy()

    features = ["checkouts", "pct_change", "deviation_from_ma3"]
    iso = IsolationForest(contamination=0.08, random_state=random_seed)
    iso.fit(train_df[features].values)

    test_preds = iso.predict(test_df[features].values)
    test_scores = iso.decision_function(test_df[features].values)

    detected_test = []
    for i, (_, row) in enumerate(test_df.iterrows()):
        if test_preds[i] == -1:
            detected_test.append(
                {
                    "period": row["year_month"],
                    "observed_value": float(row["checkouts"]),
                    "expected_value": round(float(row["rolling_mean_3"]), 2),
                    "anomaly_score": round(float(-test_scores[i]), 4),
                    "split_name": "test_25",
                    "is_injected_test": False,
                    "explanation": "Unusual circulation shift relative to 3-month rolling baseline (unconfirmed anomaly, not fraud).",
                }
            )

    # Clearly labeled synthetic spike-injection verification on held-out test baseline
    baseline_val = float(train_df["checkouts"].median())
    injected_row = np.array([[baseline_val * 2.8, 1.8, baseline_val * 1.8]])
    injected_detected = bool(iso.predict(injected_row)[0] == -1)

    artifact_path = model_dir / "isolation_forest_anomaly.joblib"
    joblib.dump({"model": iso, "features": features}, artifact_path)

    report = {
        "dataset_source": seattle_monthly_csv.name,
        "split_strategy": "chronological_75_25",
        "train_count": len(train_df),
        "test_count": len(test_df),
        "anomalies_in_test_period": detected_test,
        "injected_spike_detected": injected_detected,
        "artifact_path": str(artifact_path),
    }
    (eval_dir / "anomaly_report.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    return report
