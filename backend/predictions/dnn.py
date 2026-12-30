"""Deep network for future-date wait quantiles (shared by training and serving).

The network never sees the period it predicts. For each row it gets calendar
features plus summaries of *earlier* waits ("history"), and outputs corrections
to the historical quantiles. Its last layer starts at zero, so an untrained
network equals the historical baseline.
"""

from __future__ import annotations

import numpy as np
import pandas as pd
import torch
from torch import nn

from predictions.features import CATEGORICAL_COLUMNS, days_to_nearest_holiday

QUANTILES = (0.5, 0.8, 0.95)
SLOT = ["lane", "day_of_week", "hour_of_day"]
EMBEDDINGS = {"lane": 16, "airport": 8, "queue_type": 2, "day_of_week": 4, "hour_of_day": 6}
HISTORY_COLUMNS = [
    "slot_q50", "slot_q80", "slot_q95", "slot_mean", "lane_q50", "recent", "airport_recent", "slot_n",
]


def make_history(past: pd.DataFrame) -> dict:
    """Summaries of past rows (needs lane, airport, queue_type, hour_et, avg_wait)."""
    slot = past.groupby(SLOT)["avg_wait"]
    lane = past.groupby(["lane", "hour_of_day"])["avg_wait"]
    end = past["hour_et"].max()
    recent = past[past["hour_et"] > end - pd.Timedelta(days=28)]
    fortnight = past[past["hour_et"] > end - pd.Timedelta(days=14)]
    return {
        "slot": pd.DataFrame({
            "slot_q50": slot.quantile(0.5), "slot_q80": slot.quantile(0.8),
            "slot_q95": slot.quantile(0.95), "slot_mean": slot.mean(), "slot_n": slot.size(),
        }).reset_index(),
        "lane": pd.DataFrame({
            "lane_q50": lane.quantile(0.5), "lane_q80": lane.quantile(0.8),
            "lane_q95": lane.quantile(0.95),
        }).reset_index(),
        "recent": recent.groupby(["lane", "hour_of_day"])["avg_wait"].mean().rename("recent").reset_index(),
        "airport_recent": fortnight.groupby(["airport", "queue_type", "hour_of_day"])["avg_wait"]
        .mean().rename("airport_recent").reset_index(),
        "global": {q: float(past["avg_wait"].quantile(q)) for q in QUANTILES},
    }


def add_history(rows: pd.DataFrame, history: dict) -> pd.DataFrame:
    out = rows.merge(history["slot"], on=SLOT, how="left")
    out = out.merge(history["lane"], on=["lane", "hour_of_day"], how="left")
    out = out.merge(history["recent"], on=["lane", "hour_of_day"], how="left")
    out = out.merge(history["airport_recent"], on=["airport", "queue_type", "hour_of_day"], how="left")
    out["slot_n"] = out["slot_n"].fillna(0)
    for q, name in zip(QUANTILES, ("q50", "q80", "q95")):
        out[f"slot_{name}"] = out[f"slot_{name}"].fillna(out[f"lane_{name}"]).fillna(history["global"][q])
    for column in ("slot_mean", "lane_q50", "recent", "airport_recent"):
        out[column] = out[column].fillna(out["slot_q50"])
    return out


def to_tensors(rows: pd.DataFrame, categories: dict) -> tuple[torch.Tensor, torch.Tensor, torch.Tensor]:
    """Return (category indices, numeric features, baseline quantiles) for rows with history."""
    codes = [
        # 0 is reserved for anything unseen in training.
        pd.Categorical(rows[c], categories=categories[c]).codes.astype(np.int64) + 1
        for c in CATEGORICAL_COLUMNS
    ]
    codes += [rows["day_of_week"].to_numpy(np.int64), rows["hour_of_day"].to_numpy(np.int64)]
    days = pd.to_datetime(rows["date"] if "date" in rows else rows["hour_et"])
    numeric = [np.log1p(rows[c].to_numpy(np.float32)) / 3 for c in HISTORY_COLUMNS]
    numeric.append(rows["day_of_week"].isin([0, 6]).to_numpy(np.float32))
    numeric.append(np.minimum(days_to_nearest_holiday(days), 30).astype(np.float32) / 30)
    base = rows[["slot_q50", "slot_q80", "slot_q95"]].to_numpy(np.float32)
    return (
        torch.from_numpy(np.stack(codes, axis=1)),
        torch.from_numpy(np.stack(numeric, axis=1).astype(np.float32)),
        torch.from_numpy(base.copy()),
    )


def _inverse_softplus(x: torch.Tensor) -> torch.Tensor:
    return torch.log(torch.expm1(x.clamp(min=0.1, max=60)))


class WaitNet(nn.Module):
    def __init__(self, categories: dict):
        super().__init__()
        sizes = {c: len(categories[c]) + 1 for c in CATEGORICAL_COLUMNS}
        sizes |= {"day_of_week": 7, "hour_of_day": 24}
        self.embeddings = nn.ModuleList(nn.Embedding(sizes[c], dim) for c, dim in EMBEDDINGS.items())
        width = sum(EMBEDDINGS.values()) + len(HISTORY_COLUMNS) + 2
        layers: list[nn.Module] = []
        for hidden in (128, 128, 64):
            layers += [nn.Linear(width, hidden), nn.SiLU(), nn.Dropout(0.1)]
            width = hidden
        self.body = nn.Sequential(*layers)
        self.head = nn.Linear(width, len(QUANTILES))
        nn.init.zeros_(self.head.weight)
        nn.init.zeros_(self.head.bias)

    def forward(self, codes: torch.Tensor, numeric: torch.Tensor, base: torch.Tensor) -> torch.Tensor:
        parts = [emb(codes[:, i]) for i, emb in enumerate(self.embeddings)]
        correction = self.head(self.body(torch.cat([*parts, numeric], dim=1)))
        # Built as a sum of positive gaps, so q50 <= q80 <= q95 always holds.
        q50 = (base[:, 0] + correction[:, 0]).clamp(min=0)
        q80 = q50 + nn.functional.softplus(_inverse_softplus(base[:, 1] - base[:, 0]) + correction[:, 1])
        q95 = q80 + nn.functional.softplus(_inverse_softplus(base[:, 2] - base[:, 1]) + correction[:, 2])
        return torch.stack([q50, q80, q95], dim=1)


def predict(artifact: dict, frame: pd.DataFrame) -> np.ndarray:
    """Quantiles (rows x 3) for serving rows."""
    model = WaitNet(artifact["categories"])
    model.load_state_dict(artifact["state"])
    model.eval()
    rows = add_history(frame, artifact["history"])
    with torch.no_grad():
        return model(*to_tensors(rows, artifact["categories"])).numpy()
