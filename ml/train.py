"""Train and evaluate the security-wait model.

Run from the repository root:
    .venv/bin/python ml/train.py

Reads data/hourly.parquet (download from the Hugging Face dataset
digitalhen/us-airport-wait-times, subset `hourly`; CC BY 4.0).

Steps:
  1. Split by date: the last 28 days are held out, never shuffled.
  2. Compare gradient-boosted quantile models (q = 0.5, 0.8, 0.95) with a
     historical-median baseline on the held-out days, using pinball loss.
  3. Keep the model for serving only if it beats the baseline; otherwise
     serve the baseline. Then retrain on all data.
Outputs go to ml/models/ (gitignored).
"""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingRegressor

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT / "backend"))

from predictions.features import CATEGORICAL_COLUMNS, build_features  # noqa: E402

DATA_PATH = REPO_ROOT / "data" / "hourly.parquet"
MODEL_DIR = REPO_ROOT / "ml" / "models"
QUANTILES = (0.5, 0.8, 0.95)
HOLDOUT_DAYS = 28
GROUP_KEYS = ["lane", "day_of_week", "hour_of_day"]


def pinball_loss(y: np.ndarray, pred: np.ndarray, q: float) -> float:
    diff = y - pred
    return float(np.mean(np.maximum(q * diff, (q - 1) * diff)))


def fit_models(X: pd.DataFrame, y: np.ndarray) -> dict[float, HistGradientBoostingRegressor]:
    models = {}
    for q in QUANTILES:
        model = HistGradientBoostingRegressor(
            loss="quantile",
            quantile=q,
            categorical_features="from_dtype",
            max_iter=300,
            learning_rate=0.05,
            random_state=0,
        )
        models[q] = model.fit(X, y)
    return models


def baseline_table(train: pd.DataFrame) -> tuple[pd.DataFrame, dict[float, float]]:
    """Historical quantiles per lane, weekday and hour, plus a global fallback."""
    grouped = train.groupby(GROUP_KEYS)["avg_wait"]
    table = pd.DataFrame(
        {f"q{q}": grouped.quantile(q) for q in QUANTILES}
    ).reset_index()
    global_values = {q: float(train["avg_wait"].quantile(q)) for q in QUANTILES}
    return table, global_values


def baseline_predict(
    frame: pd.DataFrame, table: pd.DataFrame, global_values: dict[float, float]
) -> dict[float, np.ndarray]:
    merged = frame[GROUP_KEYS].merge(table, on=GROUP_KEYS, how="left")
    preds = {}
    for q in QUANTILES:
        values = merged[f"q{q}"].to_numpy(dtype=float)
        preds[q] = np.where(np.isnan(values), global_values[q], values)
    return preds


def load_hourly() -> pd.DataFrame:
    """Wait history from Neon; the local parquet file if Neon is unavailable."""
    try:
        import psycopg
        from dotenv import load_dotenv

        load_dotenv(REPO_ROOT / ".env")
        columns = ["airport", "terminal", "queue_type", "date", "hour_of_day", "day_of_week",
                   "avg_wait", "p50_wait", "p75_wait", "p95_wait", "max_wait", "n_samples"]
        with psycopg.connect(os.environ["DATABASE_URL"], connect_timeout=20) as connection:
            rows = connection.execute(
                f"select {', '.join(columns)} from reference_hourlywait order by id"
            ).fetchall()
        if rows:
            df = pd.DataFrame(rows, columns=columns)
            df["hour_et"] = pd.to_datetime(df.pop("date")) + pd.to_timedelta(df["hour_of_day"], unit="h")
            print(f"loaded {len(df):,} rows from Neon")
            return df
    except Exception as exc:  # report the kind only; messages can contain the host
        print(f"Neon unavailable ({type(exc).__name__}); reading {DATA_PATH.name}")
    return pd.read_parquet(DATA_PATH)


def add_lane(df: pd.DataFrame) -> pd.DataFrame:
    df = df.copy()
    df["lane"] = df["airport"] + "|" + df["terminal"] + "|" + df["queue_type"]
    return df


def main() -> None:
    raw = load_hourly()
    df = add_lane(raw)
    df["hour_et"] = pd.to_datetime(df["hour_et"])

    cutoff = df["hour_et"].max().normalize() - pd.Timedelta(days=HOLDOUT_DAYS)
    train = df[df["hour_et"] < cutoff].reset_index(drop=True)
    test = df[df["hour_et"] >= cutoff].reset_index(drop=True)
    print(f"train rows {len(train):,} (before {cutoff.date()})")
    print(f"test rows  {len(test):,} (from {cutoff.date()})")

    categories = {
        col: sorted(df[col].unique().tolist()) for col in CATEGORICAL_COLUMNS
    }

    # --- Holdout evaluation -------------------------------------------------
    X_train = build_features(train, categories)
    X_test = build_features(test, categories)
    y_test = test["avg_wait"].to_numpy(dtype=float)

    models = fit_models(X_train, train["avg_wait"].to_numpy(dtype=float))
    model_preds = {q: np.clip(models[q].predict(X_test), 0, None) for q in QUANTILES}

    table, global_values = baseline_table(train)
    base_preds = baseline_predict(test, table, global_values)

    metrics = {"holdout_from": str(cutoff.date()), "quantiles": {}}
    model_loss, base_loss = [], []
    for q in QUANTILES:
        m_loss = pinball_loss(y_test, model_preds[q], q)
        b_loss = pinball_loss(y_test, base_preds[q], q)
        model_loss.append(m_loss)
        base_loss.append(b_loss)
        metrics["quantiles"][str(q)] = {
            "model_pinball": round(m_loss, 4),
            "baseline_pinball": round(b_loss, 4),
            "model_share_below_prediction": round(float(np.mean(y_test <= model_preds[q])), 4),
            "baseline_share_below_prediction": round(float(np.mean(y_test <= base_preds[q])), 4),
        }
        print(
            f"q={q}: model pinball {m_loss:.4f} | baseline {b_loss:.4f} | "
            f"share at/below prediction: model {np.mean(y_test <= model_preds[q]):.3f}, "
            f"baseline {np.mean(y_test <= base_preds[q]):.3f} (target {q})"
        )

    serving = "model" if np.mean(model_loss) < np.mean(base_loss) else "baseline"
    metrics["serving"] = serving
    print(f"mean pinball: model {np.mean(model_loss):.4f}, baseline {np.mean(base_loss):.4f}")
    print(f"serving: {serving}")

    # --- Final fit on all data ---------------------------------------------
    X_all = build_features(df, categories)
    final_models = fit_models(X_all, df["avg_wait"].to_numpy(dtype=float))
    final_table, final_global = baseline_table(df)

    MODEL_DIR.mkdir(parents=True, exist_ok=True)
    joblib.dump(
        {
            "serving": serving,
            "models": final_models,
            "categories": categories,
            "baseline_table": final_table,
            "baseline_global": final_global,
            "quantiles": QUANTILES,
            "data_through": str(df["hour_et"].max()),
        },
        MODEL_DIR / "wait_models.joblib",
    )
    (MODEL_DIR / "metrics.json").write_text(json.dumps(metrics, indent=2))
    print(f"saved {MODEL_DIR / 'wait_models.joblib'}")


if __name__ == "__main__":
    main()
