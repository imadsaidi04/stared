"""Feedback learning, rebuilt from the database by replaying every report.

The C++ side does the learning:
  * collaborative filtering on wait error: (user, trip context) -> minutes the
    network was off,
  * a bandit on what is left: how many buffer minutes to add per context,
  * collaborative filtering on tips: (user, tip) -> helpful or not.
"""

from __future__ import annotations

from dataclasses import dataclass

from django.db.models import Count, Max

from recommendations import recsys_core
from recommendations.models import Feedback

SHRINKAGE = 5  # observations needed before an adjustment counts half
MAX_ADJUST = 20.0


def context_key(airport: str, queue: str, hour: int) -> str:
    return f"{airport}|{queue}|{hour // 4}"


@dataclass
class Learner:
    waits: object
    tips: object
    bandit: object
    reports: int

    def wait_adjustment(self, user: str, context: str) -> float:
        n = self.waits.support(user, context)
        value = self.waits.predict(user, context) * n / (n + SHRINKAGE)
        return max(-MAX_ADJUST, min(MAX_ADJUST, value))

    def buffer_offset(self, context: str) -> float:
        return self.bandit.offset(context)

    def tip_weight(self, user: str, tip: str) -> float:
        """Multiplier for a tip's ranking score, between 0.5 and 1.5."""
        n = self.tips.support(user, tip)
        liking = self.tips.predict(user, tip) * n / (n + SHRINKAGE)
        return 1.0 + 0.5 * max(-1.0, min(1.0, liking))


def build_learner(reports) -> Learner:
    waits, tips = recsys_core.MatrixFactorization(), recsys_core.MatrixFactorization()
    bandit = recsys_core.BufferBandit()
    errors, votes = [], []
    for fb in reports:
        trip = fb.trip
        user = str(trip.user_id)
        context = context_key(trip.airport, trip.queue, trip.security_hour)
        if fb.actual_wait is not None:
            errors.append((user, context, fb.actual_wait - trip.base_typical, fb.actual_wait - trip.base_planning))
        votes += [(user, tip, 1.0 if liked else -1.0) for tip, liked in fb.helpful.items()]
    waits.fit([(user, context, error) for user, context, error, _ in errors])
    tips.fit(votes)
    # The bandit only learns what collaborative filtering did not explain.
    for user, context, _, planning_error in errors:
        n = waits.support(user, context)
        bandit.update(context, planning_error - waits.predict(user, context) * n / (n + SHRINKAGE))
    return Learner(waits, tips, bandit, len(errors))


_cache: tuple[tuple, Learner] | None = None


def current_learner() -> Learner:
    global _cache
    stamp = tuple(Feedback.objects.aggregate(Count("id"), Max("id")).values())
    if _cache is None or _cache[0] != stamp:
        reports = Feedback.objects.select_related("trip").order_by("id")
        _cache = (stamp, build_learner(reports))
    return _cache[1]
