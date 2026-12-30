"""Turn the trained wait model into a trip plan.

Predictions produced for one trip:
  1. Wait forecast: typical, planning (80th percentile) and bad-day (95th)
     security wait at the requested time.
  2. Best time: a quieter hour up to EARLIER_HOURS before the planned one.
  3. PreCheck: minutes PreCheck is expected to save at the requested time.
  4. Leave-by: when to leave home so you clear security with time to spare.

Every candidate is passed to the C++ recommender, which ranks them by
relevance x minutes at stake.

Wait values are posted airport waits, averaged across an airport's terminals.
Timing buffers are assumptions, listed in ASSUMPTIONS and returned with every
plan so the UI can show them.
"""

from __future__ import annotations

from datetime import date, datetime, time, timedelta
from functools import lru_cache
from pathlib import Path
from zoneinfo import ZoneInfo

import joblib
import numpy as np
import pandas as pd
from django.db import DatabaseError

from predictions.features import AIRPORT_TZ, build_features, to_dataset_hour
from recommendations.learning import context_key, current_learner
from recommendations.models import Trip
from recommendations.services import rank_candidates

ARTIFACT_PATH = Path(__file__).resolve().parents[2] / "ml" / "models" / "wait_models.joblib"

ASSUMPTIONS = {
    "gate_buffer_min": 45,  # be through security this long before departure
    "walk_through_security_min": 10,
    "check_in_min": 20,  # time to reach security or bag drop after arriving
    "bag_drop_domestic_min": 60,  # bag drop closes this long before departure
    "bag_drop_international_min": 90,
}
PLANNING_QUANTILE = 0.8
BAD_DAY_QUANTILE = 0.95
TYPICAL_QUANTILE = 0.5
TIMING_CHECK_HOURS = 2  # the leave-by estimate uses the wait this long before departure


EARLIER_HOURS = 3  # how much earlier the best-time suggestion may go


DNN_PATH = ARTIFACT_PATH.parent / "dnn.joblib"


class UnknownAirport(ValueError):
    pass


@lru_cache(maxsize=1)
def load_artifact() -> dict:
    return joblib.load(ARTIFACT_PATH)


@lru_cache(maxsize=1)
def load_dnn() -> dict | None:
    """The deep network, only if it beat the baseline when it was trained."""
    if not DNN_PATH.exists():
        return None
    artifact = joblib.load(DNN_PATH)
    return artifact if artifact["serving"] == "dnn" else None


def serving_kind() -> str:
    return "dnn" if load_dnn() else load_artifact()["serving"]


def _save_trip(user_id, airport, departure, **fields) -> str | None:
    """Remember the trip for later feedback. Planning still works if this fails."""
    try:
        trip = Trip.objects.filter(user_id=user_id, airport=airport, departure=departure).first()
        if trip is None:
            trip = Trip.objects.create(user_id=user_id, airport=airport, departure=departure, **fields)
        elif not hasattr(trip, "feedback"):
            Trip.objects.filter(pk=trip.pk).update(**fields)
        return str(trip.pk)
    except DatabaseError:
        return None


def available_airports() -> list[str]:
    lanes = load_artifact()["categories"]["lane"]
    return sorted({lane.split("|", 1)[0] for lane in lanes})


def _terminals(airport: str, queue: str) -> list[str]:
    terminals = []
    for lane in load_artifact()["categories"]["lane"]:
        lane_airport, rest = lane.split("|", 1)
        terminal, lane_queue = rest.rsplit("|", 1)
        if lane_airport == airport and lane_queue == queue:
            terminals.append(terminal)
    return sorted(set(terminals))


def _baseline_quantile(rows: pd.DataFrame, artifact: dict, q: float) -> np.ndarray:
    table = artifact["baseline_table"][["lane", "day_of_week", "hour_of_day", f"q{q}"]]
    merged = rows[["lane", "day_of_week", "hour_of_day"]].merge(
        table, on=["lane", "day_of_week", "hour_of_day"], how="left"
    )
    values = merged[f"q{q}"].to_numpy(dtype=float)
    return np.where(np.isnan(values), artifact["baseline_global"][q], values)


def forecast_day(airport: str, queue: str, local_date: date) -> pd.DataFrame:
    """Predicted waits for every terminal and local hour of one airport and queue type."""
    artifact = load_artifact()
    tz = ZoneInfo(AIRPORT_TZ[airport])
    rows = []
    for local_hour in range(24):
        local_dt = datetime.combine(local_date, time(local_hour), tzinfo=tz)
        et_hour, day_of_week, et_date = to_dataset_hour(local_dt, airport)
        for terminal in _terminals(airport, queue):
            rows.append(
                {
                    "airport": airport,
                    "terminal": terminal,
                    "queue_type": queue,
                    "local_hour": local_hour,
                    "hour_of_day": et_hour,
                    "day_of_week": day_of_week,
                    "date": et_date,
                }
            )
    if not rows:
        return pd.DataFrame(columns=["terminal", "local_hour", *(f"q{q}" for q in artifact["quantiles"])])
    frame = pd.DataFrame(rows)
    frame["lane"] = frame["airport"] + "|" + frame["terminal"] + "|" + frame["queue_type"]

    dnn = load_dnn()
    if dnn:
        from predictions.dnn import predict  # imports torch only when needed

        values = predict(dnn, frame)
        for i, q in enumerate(artifact["quantiles"]):
            frame[f"q{q}"] = values[:, i]
        return frame
    for q in artifact["quantiles"]:
        if artifact["serving"] == "model":
            X = build_features(frame, artifact["categories"])
            frame[f"q{q}"] = np.clip(artifact["models"][q].predict(X), 0, None)
        else:
            frame[f"q{q}"] = _baseline_quantile(frame, artifact, q)
    return frame


def _floor_5_minutes(moment: datetime) -> datetime:
    return moment.replace(minute=moment.minute - moment.minute % 5, second=0, microsecond=0)


def _clock(moment: datetime) -> str:
    return moment.strftime("%I:%M %p").lstrip("0")


def _clock_hour(hour: int) -> str:
    return f"{hour % 12 or 12} {'AM' if hour < 12 else 'PM'}"


def _airport_hourly(frame: pd.DataFrame) -> pd.DataFrame:
    """Average the terminals for each local hour (the airport-level figure)."""
    cols = [f"q{q}" for q in load_artifact()["quantiles"]]
    return frame.groupby("local_hour")[cols].mean()


def plan_trip(
    airport: str,
    departure_local: datetime,
    has_precheck: bool,
    checked_bag: bool,
    international: bool,
    flexible_time: bool,
    drive_minutes: int,
    user_id: str | None = None,
) -> dict:
    if airport not in available_airports():
        raise UnknownAirport(f"No wait-time data for {airport}.")

    tz = ZoneInfo(AIRPORT_TZ[airport])
    if departure_local.tzinfo is None:
        departure_local = departure_local.replace(tzinfo=tz)
    departure_local = departure_local.astimezone(tz)
    # Waits are looked up for when the traveler is in line, not at departure.
    in_line_at = departure_local - timedelta(hours=TIMING_CHECK_HOURS)
    local_date = in_line_at.date()
    requested_hour = in_line_at.hour

    standard_frame = forecast_day(airport, "standard", local_date)
    precheck_frame = forecast_day(airport, "precheck", local_date)
    # PreCheck travelers get PreCheck waits where the airport reports them.
    queue = "precheck" if has_precheck and not precheck_frame.empty else "standard"
    if standard_frame.empty:
        queue = "precheck"
    hourly_waits = _airport_hourly(precheck_frame if queue == "precheck" else standard_frame)
    typical = hourly_waits[f"q{TYPICAL_QUANTILE}"]
    planning = hourly_waits[f"q{PLANNING_QUANTILE}"]
    bad_day = hourly_waits[f"q{BAD_DAY_QUANTILE}"]

    # 1. Best time: the quietest hour among the few before the planned one.
    # Later hours are never offered: they would risk the flight.
    window = typical.loc[max(0, requested_hour - EARLIER_HOURS):requested_hour]
    best_hour = int(window.idxmin())
    best_saving = max(0.0, float(typical[requested_hour] - typical[best_hour]))

    # 2. PreCheck saving, paired by terminal at the requested hour.
    std_terminal = (
        standard_frame.query("local_hour == @requested_hour")
        .set_index("terminal")[f"q{TYPICAL_QUANTILE}"]
    )
    pre_terminal = (
        precheck_frame.query("local_hour == @requested_hour")
        .set_index("terminal")[f"q{TYPICAL_QUANTILE}"]
    )
    paired = std_terminal.index.intersection(pre_terminal.index)
    precheck_saving = (
        max(0.0, float((std_terminal[paired] - pre_terminal[paired]).mean()))
        if len(paired)
        else 0.0
    )

    # Adjust for what travelers have reported (zero until there is feedback).
    learner = current_learner()
    user = str(user_id) if user_id else ""
    context = context_key(airport, queue, requested_hour)
    adjust = learner.wait_adjustment(user, context)
    offset = learner.buffer_offset(context)
    base_typical = float(typical[requested_hour])
    base_planning = float(planning[requested_hour])
    wait_typical = max(0.0, base_typical + adjust)
    wait_planning = max(wait_typical, base_planning + adjust + offset)
    wait_bad = max(wait_planning, float(bad_day[requested_hour]) + adjust)

    # 3. Leave-by time, from the departure time backwards.
    wait_at_check = wait_planning
    security_done_by = departure_local - timedelta(minutes=ASSUMPTIONS["gate_buffer_min"])
    security_start = (
        security_done_by
        - timedelta(minutes=ASSUMPTIONS["walk_through_security_min"])
        - timedelta(minutes=wait_at_check)
    )
    security_start = _floor_5_minutes(security_start)
    arrive_airport_by = security_start - timedelta(minutes=ASSUMPTIONS["check_in_min"])
    bag_drop_min = (
        ASSUMPTIONS["bag_drop_international_min"]
        if international
        else ASSUMPTIONS["bag_drop_domestic_min"]
    )
    if checked_bag:
        bag_deadline = departure_local - timedelta(minutes=bag_drop_min)
        arrive_airport_by = min(
            arrive_airport_by,
            bag_deadline - timedelta(minutes=ASSUMPTIONS["check_in_min"]),
        )
    leave_home_by = arrive_airport_by - timedelta(minutes=drive_minutes)

    # 4. Candidate recommendations, each with minutes at stake.
    buffer_minutes = max(1.0, wait_bad - wait_planning)

    candidates = [
        {
            "id": "wait-forecast",
            "tags": [],
            "impact": max(1.0, wait_bad),
            "label": (
                f"Expect about {wait_typical:.0f} min in security; plan for up to "
                f"{wait_bad:.0f} min on a bad day."
            ),
        },
        {
            "id": "leave-by",
            "tags": [],
            "impact": buffer_minutes,
            "label": (
                f"Leave home by {_clock(leave_home_by)}. To be safe on a bad day, "
                f"leave {buffer_minutes:.0f} min earlier."
            ),
        },
    ]
    if not has_precheck and precheck_saving >= 1:
        candidates.append(
            {
                "id": "precheck",
                "tags": ["no-precheck"],
                "impact": precheck_saving,
                "label": (
                    f"Get TSA PreCheck: about {precheck_saving:.0f} min saved around "
                    f"{_clock_hour(requested_hour)}."
                ),
            }
        )
    if flexible_time and best_hour != requested_hour and best_saving >= 1:
        candidates.append(
            {
                "id": "best-time",
                "tags": ["flexible-time"],
                "impact": best_saving,
                "label": (
                    f"Go through security around {_clock_hour(best_hour)} instead of {_clock_hour(requested_hour)} "
                    f"to save about {best_saving:.0f} min."
                ),
            }
        )

    trip_tags = []
    if not has_precheck:
        trip_tags.append("no-precheck")
    if flexible_time:
        trip_tags.append("flexible-time")

    for candidate in candidates:
        candidate["impact"] *= learner.tip_weight(user, candidate["id"])

    ranked = rank_candidates(candidates, trip_tags, top_k=10)
    labels = {c["id"]: c["label"] for c in candidates}
    recommendations = [
        {"id": r["id"], "score": round(r["score"], 1), "text": labels[r["id"]]}
        for r in ranked
    ]

    hourly = [
        {
            "local_hour": int(hour),
            "typical": round(float(row[f"q{TYPICAL_QUANTILE}"]), 1),
            "planning": round(float(row[f"q{PLANNING_QUANTILE}"]), 1),
            "bad_day": round(float(row[f"q{BAD_DAY_QUANTILE}"]), 1),
        }
        for hour, row in hourly_waits.iterrows()
    ]

    trip_id = None
    if user_id:
        trip_id = _save_trip(
            user_id, airport, departure_local,
            queue=queue, local_date=local_date, security_hour=requested_hour,
            base_typical=base_typical, base_planning=base_planning,
            shown_typical=wait_typical, shown_planning=wait_planning,
            tips=[r["id"] for r in recommendations],
        )

    return {
        "trip_id": trip_id,
        "learning": {
            "reports": learner.reports,
            "adjust_min": round(adjust, 1),
            "buffer_min": offset,
        },
        "airport": airport,
        "departure_local": departure_local.isoformat(),
        "queue": queue,
        "security_hour": requested_hour,
        "serving": serving_kind(),
        "data_through": load_artifact()["data_through"],
        "forecast": {
            "typical_min": round(wait_typical, 1),
            "planning_min": round(wait_planning, 1),
            "bad_day_min": round(wait_bad, 1),
        },
        "best_time": {"hour": best_hour, "saves_min": round(best_saving, 1)},
        "precheck": {
            "saves_min": round(precheck_saving, 1),
            "terminals_compared": len(paired),
        },
        "leave_by": {
            "leave_home_by": leave_home_by.isoformat(),
            "arrive_airport_by": arrive_airport_by.isoformat(),
            "security_start": security_start.isoformat(),
        },
        "recommendations": recommendations,
        "hourly": hourly,
        "assumptions": ASSUMPTIONS,
    }
