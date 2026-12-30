// pybind11 bindings: exposes recsys::recommend to Python as the module
// `recsys_core`. Python passes plain dicts/lists, so the Django side never
// needs to know C++ types.

#include <pybind11/pybind11.h>
#include <pybind11/stl.h>

#include "recsys/recommender.hpp"

namespace py = pybind11;

PYBIND11_MODULE(recsys_core, m) {
    m.doc() = "C++ recommendation core for the airport security helper.";

    // Each catalog entry is a dict: {"id": str, "tags": [str, ...],
    // "impact": float (optional, default 1.0)}.
    m.def(
        "recommend",
        [](const std::vector<py::dict>& catalog_dicts,
           const std::vector<std::string>& trip_tags,
           int top_k) {
            std::vector<recsys::Item> catalog;
            catalog.reserve(catalog_dicts.size());
            for (const py::dict& d : catalog_dicts) {
                recsys::Item item{
                    d["id"].cast<std::string>(),
                    d["tags"].cast<std::vector<std::string>>(),
                };
                if (d.contains("impact")) {
                    item.impact = d["impact"].cast<double>();
                }
                catalog.push_back(std::move(item));
            }

            std::vector<py::dict> out;
            for (const recsys::Recommendation& r :
                 recsys::recommend(catalog, trip_tags, top_k)) {
                py::dict entry;
                entry["id"] = r.id;
                entry["score"] = r.score;
                out.push_back(entry);
            }
            return out;
        },
        py::arg("catalog"), py::arg("trip_tags"), py::arg("top_k") = 5,
        "Rank catalog items ({'id', 'tags', 'impact'} dicts) for trip_tags.");
}
