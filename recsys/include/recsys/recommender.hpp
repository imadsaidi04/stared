#pragma once

#include <string>
#include <vector>

namespace recsys {

// A candidate recommendation.
//   tags:   situations where this item applies (e.g. "no-precheck"). Empty
//           means the item applies to every trip.
//   impact: minutes at stake for the traveler (e.g. minutes PreCheck saves).
struct Item {
    std::string id;
    std::vector<std::string> tags;
    double impact = 1.0;
};

struct Recommendation {
    std::string id;
    double score;
};

// Ranks `catalog` for a trip described by `trip_tags`, returning at most
// top_k items with a positive score, highest first.
//
//   relevance = fraction of the item's tags present in trip_tags
//               (1.0 when the item has no tags)
//   score     = relevance * impact
//
// So an item ranks higher when it fits the trip and matters more in minutes.
std::vector<Recommendation> recommend(
    const std::vector<Item>& catalog,
    const std::vector<std::string>& trip_tags,
    int top_k);

}  // namespace recsys
