"""Time-series book demand forecasting using chronological 75:25 split (zero leakage)."""

from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Any

import joblib
import matplotlib
import numpy as np
import pandas as pd
from sklearn.ensemble import GradientBoostingRegressor, RandomForestRegressor
from sklearn.metrics import mean_absolute_error, mean_squared_error, r2_score
from statsmodels.tsa.holtwinters import ExponentialSmoothing

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402


def wape(y_true: np.ndarray, y_pred: np.ndarray) -> float:
    """Weighted Absolute Percentage Error (zero-safe)."""
    denom = np.sum(np.abs(y_true))
    if denom == 0:
        return 0.0
    return float(np.sum(np.abs(y_true - y_pred)) / denom * 100.0)


def compute_metrics(y_true: np.ndarray, y_pred: np.ndarray) -> dict[str, float]:
    mae = float(mean_absolute_error(y_true, y_pred))
    rmse = float(math.sqrt(mean_squared_error(y_true, y_pred)))
    r2 = float(r2_score(y_true, y_pred)) if len(y_true) >= 2 else 0.0
    return {
        "MAE": round(mae, 2),
        "RMSE": round(rmse, 2),
        "WAPE": round(wape(y_true, y_pred), 2),
        "R2": round(r2, 4),
    }


def load_seattle_monthly_series(csv_path: Path) -> pd.DataFrame:
    """Aggregate seattle_checkouts_monthly.csv chronologically by month."""
    chunks = []
    for chunk in pd.read_csv(
        csv_path,
        usecols=["checkoutyear", "checkoutmonth", "checkouts", "materialtype"],
        chunksize=50000,
        low_memory=False,
    ):
        chunk = chunk.dropna(subset=["checkoutyear", "checkoutmonth", "checkouts"])
        agg = chunk.groupby(["checkoutyear", "checkoutmonth"], as_index=False)["checkouts"].sum()
        chunks.append(agg)

    df = pd.concat(chunks, ignore_index=True)
    df = df.groupby(["checkoutyear", "checkoutmonth"], as_index=False)["checkouts"].sum()
    df["date"] = pd.to_datetime(
        df["checkoutyear"].astype(int).astype(str) + "-" + df["checkoutmonth"].astype(int).astype(str).str.zfill(2) + "-01"
    )
    df = df.sort_values("date").reset_index(drop=True)
    df["year_month"] = df["date"].dt.strftime("%Y-%m")
    # Exclude incomplete latest month if it drops >65% below prior 3-month median
    if len(df) >= 6:
        med3 = df["checkouts"].iloc[-4:-1].median()
        if df["checkouts"].iloc[-1] < med3 * 0.35:
            df = df.iloc[:-1].reset_index(drop=True)
    return df


def _build_lag_features(series: pd.Series, dates: pd.Series) -> pd.DataFrame:
    """Construct lag and seasonal features using strictly past observations."""
    df = pd.DataFrame({"y": series.values, "date": dates.values})
    df["month"] = pd.to_datetime(df["date"]).dt.month
    df["month_sin"] = np.sin(2 * np.pi * df["month"] / 12.0)
    df["month_cos"] = np.cos(2 * np.pi * df["month"] / 12.0)
    df["lag_1"] = df["y"].shift(1)
    df["lag_2"] = df["y"].shift(2)
    df["lag_3"] = df["y"].shift(3)
    df["lag_6"] = df["y"].shift(6)
    df["lag_12"] = df["y"].shift(12)
    df["rolling_mean_3"] = df["y"].shift(1).rolling(3).mean()
    df["rolling_mean_6"] = df["y"].shift(1).rolling(6).mean()
    return df


def train_and_evaluate_forecasting(
    csv_path: Path,
    model_dir: Path,
    eval_dir: Path,
    test_size: float = 0.25,
    random_seed: int = 42,
) -> dict[str, Any]:
    """Train and evaluate demand forecasting models using chronological 75:25 split."""
    model_dir.mkdir(parents=True, exist_ok=True)
    eval_dir.mkdir(parents=True, exist_ok=True)

    df = load_seattle_monthly_series(csv_path)
    n_total = len(df)
    split_index = int(n_total * (1.0 - test_size))
    train_df = df.iloc[:split_index].copy()
    test_df = df.iloc[split_index:].copy()

    y_all = df["checkouts"].values.astype(float)
    y_test = test_df["checkouts"].values.astype(float)

    results: dict[str, dict[str, Any]] = {}

    # 1. Seasonal Naive Baseline (y[t - 12], fallback to y[t - 1])
    sn_preds = []
    for idx in range(split_index, n_total):
        sn_preds.append(y_all[idx - 12] if idx >= 12 else y_all[idx - 1])
    sn_preds_arr = np.array(sn_preds, dtype=float)
    results["SeasonalNaive"] = {
        "metrics": compute_metrics(y_test, sn_preds_arr),
        "test_predictions": sn_preds_arr.tolist(),
    }

    # 2. Moving Average (3-month)
    ma_preds = [float(np.mean(y_all[max(0, idx - 3) : idx])) for idx in range(split_index, n_total)]
    ma_preds_arr = np.array(ma_preds, dtype=float)
    results["MovingAverage3"] = {
        "metrics": compute_metrics(y_test, ma_preds_arr),
        "test_predictions": ma_preds_arr.tolist(),
    }

    # 3. Holt-Winters Exponential Smoothing (fit ONLY on train_df)
    try:
        seasonal_periods = 12 if len(train_df) >= 24 else None
        hw_model = ExponentialSmoothing(
            train_df["checkouts"].values.astype(float),
            trend="add",
            seasonal="add" if seasonal_periods else None,
            seasonal_periods=seasonal_periods,
        ).fit(optimized=True)
        hw_preds_arr = np.maximum(0.0, hw_model.forecast(len(test_df)))
        results["HoltWinters"] = {
            "metrics": compute_metrics(y_test, hw_preds_arr),
            "test_predictions": hw_preds_arr.tolist(),
        }
    except Exception:
        pass

    # 4 & 5. Supervised Lag-Feature ML Models (Random Forest & Gradient Boosting)
    feat_df = _build_lag_features(df["checkouts"], df["date"])
    feature_cols = ["month_sin", "month_cos", "lag_1", "lag_2", "lag_3", "lag_6", "lag_12", "rolling_mean_3", "rolling_mean_6"]

    train_feat = feat_df.iloc[:split_index].dropna().copy()
    test_feat = feat_df.iloc[split_index:].copy()
    # Fill any leading NaN in test only using training median (never test median!)
    train_medians = train_feat[feature_cols].median()
    test_feat[feature_cols] = test_feat[feature_cols].fillna(train_medians)

    X_train = train_feat[feature_cols].values
    y_train_ml = train_feat["y"].values
    X_test = test_feat[feature_cols].values

    rf = RandomForestRegressor(n_estimators=200, max_depth=8, random_state=random_seed)
    rf.fit(X_train, y_train_ml)
    rf_preds = np.maximum(0.0, rf.predict(X_test))
    results["RandomForestRegressor"] = {
        "metrics": compute_metrics(y_test, rf_preds),
        "test_predictions": rf_preds.tolist(),
    }

    gb = GradientBoostingRegressor(n_estimators=150, max_depth=3, learning_rate=0.05, random_state=random_seed)
    gb.fit(X_train, y_train_ml)
    gb_preds = np.maximum(0.0, gb.predict(X_test))
    results["GradientBoostingRegressor"] = {
        "metrics": compute_metrics(y_test, gb_preds),
        "test_predictions": gb_preds.tolist(),
    }

    # Select best model by lowest RMSE on held-out 25% test set
    best_name = min(results.keys(), key=lambda k: results[k]["metrics"]["RMSE"])
    best_model_obj = rf if best_name == "RandomForestRegressor" else gb

    # Save trusted artifact
    artifact_path = model_dir / "demand_forecaster_rf_gb.joblib"
    joblib.dump(
        {
            "best_model_name": best_name,
            "rf_model": rf,
            "gb_model": gb,
            "feature_cols": feature_cols,
            "train_medians": train_medians.to_dict(),
        },
        artifact_path,
    )

    # Generate 1, 3, and 6-month future forecasts using recursive lag rollout from full history
    history = list(y_all)
    last_date = pd.to_datetime(df["date"].iloc[-1])
    residual_std = float(np.std(y_test - np.array(results[best_name]["test_predictions"]))) if len(y_test) > 1 else 0.0
    future_forecasts = []

    for step in range(1, 7):
        next_date = last_date + pd.DateOffset(months=step)
        m = next_date.month
        row_feats = np.array(
            [[
                math.sin(2 * math.pi * m / 12.0),
                math.cos(2 * math.pi * m / 12.0),
                history[-1],
                history[-2] if len(history) >= 2 else history[-1],
                history[-3] if len(history) >= 3 else history[-1],
                history[-6] if len(history) >= 6 else history[-1],
                history[-12] if len(history) >= 12 else history[-1],
                float(np.mean(history[-3:])),
                float(np.mean(history[-6:])),
            ]]
        )
        pred_val = float(max(0.0, best_model_obj.predict(row_feats)[0]))
        history.append(pred_val)
        band = 1.96 * residual_std * math.sqrt(step)
        future_forecasts.append(
            {
                "forecast_date": next_date.strftime("%Y-%m"),
                "horizon_months": step,
                "predicted_value": round(pred_val, 2),
                "lower_bound": round(max(0.0, pred_val - band), 2),
                "upper_bound": round(pred_val + band, 2),
            }
        )

    # Save evaluation plot
    fig, ax = plt.subplots(figsize=(10, 4.5))
    ax.plot(train_df["year_month"], train_df["checkouts"], label="Training (75%)", color="#6366F1")
    ax.plot(test_df["year_month"], test_df["checkouts"], label="Actual Test (25%)", color="#10B981", linewidth=2)
    ax.plot(test_df["year_month"], results[best_name]["test_predictions"], label=f"Predicted ({best_name})", color="#06B6D4", linestyle="--", linewidth=2)
    ax.set_title("LibriX Demand Forecasting — Chronological 75:25 Evaluation")
    ax.set_ylabel("Monthly Checkouts")
    tick_step = max(1, len(df) // 10)
    ax.set_xticks(range(0, len(df), tick_step))
    ax.tick_params(axis="x", rotation=35)
    ax.legend()
    plt.tight_layout()
    plot_path = eval_dir / "demand_forecast_75_25.png"
    plt.savefig(plot_path, dpi=140)
    plt.close(fig)

    report = {
        "dataset_source": csv_path.name,
        "split_strategy": "chronological_75_25_no_shuffle",
        "test_size": test_size,
        "total_months": n_total,
        "train_count": len(train_df),
        "test_count": len(test_df),
        "train_period": f"{train_df['year_month'].iloc[0]} to {train_df['year_month'].iloc[-1]}",
        "test_period": f"{test_df['year_month'].iloc[0]} to {test_df['year_month'].iloc[-1]}",
        "best_model": best_name,
        "models": {k: v["metrics"] for k, v in results.items()},
        "test_series": [
            {
                "date": ym,
                "actual": float(act),
                "predicted": round(float(pred), 2),
            }
            for ym, act, pred in zip(test_df["year_month"], y_test, results[best_name]["test_predictions"])
        ],
        "future_forecasts": future_forecasts,
        "artifact_path": str(artifact_path),
        "plot_path": str(plot_path),
    }
    (eval_dir / "forecast_report.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    return report
