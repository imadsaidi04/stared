"""Train the deep network and compare it with the historical baseline.

    .venv/bin/python ml/train_dnn.py              # includes user feedback
    .venv/bin/python ml/train_dnn.py --no-feedback

Same 28-day holdout as ml/train.py. The 28 days before it choose the number of
epochs, so the holdout is never used for tuning. The network is served only if
its mean pinball loss beats the baseline. User feedback is added to the final
fit only, which keeps the comparison clean.
"""

from __future__ import annotations

import json
import os
import sys

import joblib
import numpy as np
import pandas as pd
import torch

from train import (HOLDOUT_DAYS, MODEL_DIR, REPO_ROOT, add_lane, baseline_predict,
                   baseline_table, load_hourly, pinball_loss)
from predictions.dnn import QUANTILES, WaitNet, add_history, make_history, to_tensors  # noqa: E402
from predictions.features import CATEGORICAL_COLUMNS  # noqa: E402

FEEDBACK_WEIGHT = 5.0
BLOCK = pd.Timedelta(days=28)


def blocks(df: pd.DataFrame, end: pd.Timestamp) -> pd.DataFrame:
    """Rows before `end`, each with history from before its own 28-day block."""
    parts, stop = [], end
    while stop - BLOCK > df["hour_et"].min():
        start = stop - BLOCK
        past = df[df["hour_et"] < start]
        rows = df[(df["hour_et"] >= start) & (df["hour_et"] < stop)]
        if len(past) and len(rows):
            history = make_history(past)
            rows = add_history(rows, history)
            parts.append(rows[rows["lane_q50"].notna()])
        stop = start
    return pd.concat(parts, ignore_index=True)


def feedback_rows(df: pd.DataFrame, history: dict) -> pd.DataFrame:
    """Turn reported waits into weighted training rows, one per matching lane."""
    sys.path.insert(0, str(REPO_ROOT / "backend"))
    os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")
    import django

    django.setup()
    from predictions.features import AIRPORT_TZ, to_dataset_hour
    from recommendations.models import Feedback

    lanes = df[["lane", "airport", "queue_type"]].drop_duplicates()
    out = []
    for fb in Feedback.objects.exclude(actual_wait=None).select_related("trip"):
        trip = fb.trip
        local = pd.Timestamp(trip.local_date).replace(hour=trip.security_hour).to_pydatetime()
        hour, day_of_week, date = to_dataset_hour(local, trip.airport)
        match = lanes[(lanes["airport"] == trip.airport) & (lanes["queue_type"] == trip.queue)]
        for lane in match.itertuples(index=False):
            out.append({**lane._asdict(), "hour_of_day": hour, "day_of_week": day_of_week,
                        "hour_et": pd.Timestamp(date), "avg_wait": float(fb.actual_wait),
                        "weight": FEEDBACK_WEIGHT / len(match)})
    return add_history(pd.DataFrame(out), history) if out else pd.DataFrame()


def loss_fn(pred: torch.Tensor, target: torch.Tensor, weight: torch.Tensor) -> torch.Tensor:
    q = torch.tensor(QUANTILES)
    diff = target[:, None] - pred
    return (torch.maximum(q * diff, (q - 1) * diff).mean(1) * weight).sum() / weight.sum()


def fit(rows: pd.DataFrame, categories: dict, epochs: int, validation: pd.DataFrame | None = None):
    torch.manual_seed(0)
    model = WaitNet(categories)
    optimizer = torch.optim.AdamW(model.parameters(), lr=1.5e-3, weight_decay=1e-2)
    data = to_tensors(rows, categories)
    target = torch.tensor(rows["avg_wait"].to_numpy(np.float32))
    weight = torch.tensor(rows.get("weight", pd.Series(1.0, rows.index)).fillna(1.0).to_numpy(np.float32))
    if validation is not None:
        val_data = to_tensors(validation, categories)
        val_target = torch.tensor(validation["avg_wait"].to_numpy(np.float32))
    best, best_epoch = float("inf"), 0
    for epoch in range(1, epochs + 1):
        model.train()
        for index in torch.randperm(len(target)).split(1024):
            optimizer.zero_grad()
            loss = loss_fn(model(*(t[index] for t in data)), target[index], weight[index])
            loss.backward()
            optimizer.step()
        if validation is None:
            continue
        model.eval()
        with torch.no_grad():
            val = loss_fn(model(*val_data), val_target, torch.ones_like(val_target)).item()
        print(f"  epoch {epoch}: validation pinball {val:.4f}", flush=True)
        if val < best:
            best, best_epoch = val, epoch
        elif epoch - best_epoch >= 4:
            break
    model.eval()
    return model, best_epoch


def main() -> None:
    df = add_lane(load_hourly())
    df["hour_et"] = pd.to_datetime(df["hour_et"])
    categories = {c: sorted(df[c].unique().tolist()) for c in CATEGORICAL_COLUMNS}
    cutoff = df["hour_et"].max().normalize() - pd.Timedelta(days=HOLDOUT_DAYS)
    val_start = cutoff - BLOCK

    validation = add_history(df[(df["hour_et"] >= val_start) & (df["hour_et"] < cutoff)],
                             make_history(df[df["hour_et"] < val_start]))
    _, epochs = fit(blocks(df, val_start), categories, 30, validation)

    model, _ = fit(blocks(df, cutoff), categories, epochs)
    past = df[df["hour_et"] < cutoff]
    test = add_history(df[df["hour_et"] >= cutoff], make_history(past))
    with torch.no_grad():
        pred = model(*to_tensors(test, categories)).numpy()
    y = test["avg_wait"].to_numpy(float)
    table, global_values = baseline_table(past)
    base = baseline_predict(test, table, global_values)

    metrics = {"holdout_from": str(cutoff.date()), "epochs": epochs, "quantiles": {}}
    losses = []
    for i, q in enumerate(QUANTILES):
        row = (pinball_loss(y, pred[:, i], q), pinball_loss(y, base[q], q))
        losses.append(row)
        metrics["quantiles"][str(q)] = {"dnn_pinball": round(row[0], 4), "baseline_pinball": round(row[1], 4),
                                        "dnn_share_below": round(float(np.mean(y <= pred[:, i])), 4)}
        print(f"q={q}: dnn {row[0]:.4f} | baseline {row[1]:.4f} | share below {np.mean(y <= pred[:, i]):.3f}")
    dnn_mean, base_mean = np.mean(losses, axis=0)
    serving = "dnn" if dnn_mean < base_mean else "fallback"
    metrics.update(serving=serving, dnn_mean=round(float(dnn_mean), 4), baseline_mean=round(float(base_mean), 4))
    print(f"mean pinball: dnn {dnn_mean:.4f}, baseline {base_mean:.4f} -> {serving}")

    history = make_history(df)
    final_rows = blocks(df, df["hour_et"].max() + pd.Timedelta(hours=1))
    used = 0
    if "--no-feedback" not in sys.argv:
        extra = feedback_rows(df, history)
        used = len(extra)
        if used:
            final_rows = pd.concat([final_rows, extra], ignore_index=True)
            final_rows["date"] = final_rows["hour_et"].dt.normalize()
    print(f"feedback training rows: {used}")
    model, _ = fit(final_rows, categories, epochs)

    MODEL_DIR.mkdir(parents=True, exist_ok=True)
    joblib.dump({"serving": serving, "state": model.state_dict(), "categories": categories,
                 "history": history, "data_through": str(df["hour_et"].max())}, MODEL_DIR / "dnn.joblib")
    (MODEL_DIR / "dnn_metrics.json").write_text(json.dumps(metrics, indent=2))
    print(f"saved {MODEL_DIR / 'dnn.joblib'}")


if __name__ == "__main__":
    main()
