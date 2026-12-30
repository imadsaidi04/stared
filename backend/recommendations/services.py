"""Bridge between Django and the C++ recommender (recsys_core).

Views call `get_recommendations` and never import the C++ module directly, so
the scoring can be swapped without touching the API.
"""

from recommendations import recsys_core
from recommendations.models import CatalogItem

def get_recommendations(trip_tags: list[str], top_k: int = 5) -> list[dict]:
    """Return ranked catalog items for a trip, e.g. [{"id": ..., "score": ...}]."""
    catalog = [{"id": i.key, "tags": i.tags} for i in CatalogItem.objects.order_by("id")]
    return recsys_core.recommend(catalog, trip_tags, top_k)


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
