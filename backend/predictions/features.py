"""Feature building shared by training (ml/train.py) and serving (service.py).

Training and serving must build features the same way, so both call
`build_features`. Hour and day conventions follow the dataset:
  * hour_of_day is the US/Eastern hour bucket (0-23),
  * day_of_week is 0 = Sunday ... 6 = Saturday.
"""

from __future__ import annotations

from datetime import date, datetime
from zoneinfo import ZoneInfo

import holidays
import numpy as np
import pandas as pd

DATASET_TZ = ZoneInfo("America/New_York")

# Local time zone of each airport covered by the dataset (IATA -> zone).
AIRPORT_TZ = {
    **{a: "America/New_York" for a in [
        "BOS", "EWR", "JFK", "LGA", "PHL", "MCO", "MIA", "PIT", "CLT", "CVG",
        "CLE", "DTW", "JAX", "CMH", "IAD", "DCA", "BWI"]},
    **{a: "America/Chicago" for a in ["DFW", "IAH", "HOU", "MSP", "STL"]},
    **{a: "America/Denver" for a in ["DEN", "SLC"]},
    "PHX": "America/Phoenix",
    **{a: "America/Los_Angeles" for a in ["SFO", "LAS", "SEA", "PDX", "SAN"]},
}

CATEGORICAL_COLUMNS = ["lane", "airport", "queue_type"]
NUMERIC_COLUMNS = ["hour_of_day", "day_of_week", "is_weekend", "days_to_holiday"]
FEATURE_COLUMNS = CATEGORICAL_COLUMNS + NUMERIC_COLUMNS

_US_HOLIDAYS = holidays.US(years=range(2025, 2028))
_HOLIDAY_DATES = np.array(sorted(_US_HOLIDAYS.keys()), dtype="datetime64[D]")


def lane_key(airport: str, terminal: str, queue_type: str) -> str:
    return f"{airport}|{terminal}|{queue_type}"


def days_to_nearest_holiday(days: pd.Series) -> np.ndarray:
    """Absolute distance in days from each date to the nearest US federal holiday."""
    dates = days.to_numpy(dtype="datetime64[D]")
    idx = np.searchsorted(_HOLIDAY_DATES, dates)
    before = _HOLIDAY_DATES[np.clip(idx - 1, 0, len(_HOLIDAY_DATES) - 1)]
    after = _HOLIDAY_DATES[np.clip(idx, 0, len(_HOLIDAY_DATES) - 1)]
    gap_before = np.abs((dates - before).astype(int))
    gap_after = np.abs((after - dates).astype(int))
    return np.minimum(gap_before, gap_after)


def build_features(
    df: pd.DataFrame,
    categories: dict[str, list[str]] | None = None,
) -> pd.DataFrame:
    """Return the model's feature matrix.

    `df` needs: airport, terminal, queue_type, day_of_week, hour_of_day, and
    either `hour_et` (training) or `date` (serving; the calendar date in
    US/Eastern). `categories` pins the category order saved at training time,
    so encoding is identical when serving.
    """
    out = pd.DataFrame(index=df.index)
    out["lane"] = [
        lane_key(a, t, q)
        for a, t, q in zip(df["airport"], df["terminal"], df["queue_type"])
    ]
    out["airport"] = df["airport"].astype(str)
    out["queue_type"] = df["queue_type"].astype(str)

    if "date" in df.columns:
        days = pd.to_datetime(df["date"])
    else:
        days = pd.to_datetime(df["hour_et"]).dt.normalize()

    out["hour_of_day"] = df["hour_of_day"].astype(int)
    out["day_of_week"] = df["day_of_week"].astype(int)
    out["is_weekend"] = out["day_of_week"].isin([0, 6]).astype(int)
    out["days_to_holiday"] = np.minimum(days_to_nearest_holiday(days), 30)

    for col in CATEGORICAL_COLUMNS:
        if categories is None:
            out[col] = out[col].astype("category")
        else:
            out[col] = pd.Categorical(out[col], categories=categories[col])
    return out[FEATURE_COLUMNS]


def to_dataset_hour(local_dt: datetime, airport: str) -> tuple[int, int, date]:
    """Convert an airport-local departure time into dataset fields.

    Returns (hour_of_day in US/Eastern, day_of_week with 0 = Sunday, ET date).
    """
    if local_dt.tzinfo is None:
        local_dt = local_dt.replace(tzinfo=ZoneInfo(AIRPORT_TZ[airport]))
    et = local_dt.astimezone(DATASET_TZ)
    day_of_week = (et.weekday() + 1) % 7
    return et.hour, day_of_week, et.date()
