#include "recsys/recommender.hpp"

#include <algorithm>
#include <unordered_set>

namespace recsys {

std::vector<Recommendation> recommend(
    const std::vector<Item>& catalog,
    const std::vector<std::string>& trip_tags,
    int top_k) {
    const std::unordered_set<std::string> trip(trip_tags.begin(), trip_tags.end());

    std::vector<Recommendation> ranked;
    ranked.reserve(catalog.size());

    for (const Item& item : catalog) {
        double relevance = 1.0;
        if (!item.tags.empty()) {
            const auto matches = std::count_if(
                item.tags.begin(), item.tags.end(),
                [&trip](const std::string& tag) { return trip.count(tag) > 0; });
            if (matches == 0) {
                continue;
            }
            relevance = static_cast<double>(matches) /
                        static_cast<double>(item.tags.size());
        }

        const double score = relevance * item.impact;
        if (score > 0.0) {
            ranked.push_back({item.id, score});
        }
    }

    std::stable_sort(ranked.begin(), ranked.end(),
                     [](const Recommendation& a, const Recommendation& b) {
                         return a.score > b.score;
                     });

    if (top_k >= 0 && static_cast<std::size_t>(top_k) < ranked.size()) {
        ranked.resize(static_cast<std::size_t>(top_k));
    }
    return ranked;
}

}  // namespace recsys
