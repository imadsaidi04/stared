"""Bridge between Django and the C++ recommender (recsys_core).

Views call `get_recommendations` and never import the C++ module directly, so
the scoring can be swapped without touching the API.
"""

from recommendations import recsys_core

# Placeholder catalog. Later this will come from a database table.
PLACEHOLDER_CATALOG = [
    {"id": "liquids-bag", "tags": ["liquids", "carry-on"]},
    {"id": "passport", "tags": ["international"]},
    {"id": "medication", "tags": ["medical", "carry-on"]},
    {"id": "laptop-out", "tags": ["electronics", "carry-on"]},
    {"id": "checked-bag-labels", "tags": ["checked-bag"]},
]


def get_recommendations(trip_tags: list[str], top_k: int = 5) -> list[dict]:
    """Return ranked catalog items for a trip, e.g. [{"id": ..., "score": ...}]."""
    return recsys_core.recommend(PLACEHOLDER_CATALOG, trip_tags, top_k)


def rank_candidates(candidates: list[dict], trip_tags: list[str], top_k: int = 5) -> list[dict]:
    """Rank candidates by relevance x impact in C++.

    Each candidate is {"id", "tags", "impact"}; extra keys are ignored by the
    C++ side. Returns [{"id", "score"}], highest score first.
    """
    catalog = [
        {"id": c["id"], "tags": c["tags"], "impact": float(c["impact"])}
        for c in candidates
    ]
    return recsys_core.recommend(catalog, trip_tags, top_k)
