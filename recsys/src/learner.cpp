#include "recsys/learner.hpp"

#include <algorithm>
#include <cmath>
#include <numeric>
#include <random>
#include <stdexcept>

namespace recsys {

MatrixFactorization::MatrixFactorization(int factors, int epochs, double rate, double reg)
    : factors_(factors), epochs_(epochs), rate_(rate), reg_(reg) {}

void MatrixFactorization::fit(const std::vector<Interaction>& data) {
    users_.clear();
    items_.clear();
    std::mt19937 rng(7);
    std::normal_distribution<double> init(0.0, 0.05);

    auto touch = [&](std::unordered_map<std::string, Entry>& table, const std::string& key) {
        Entry& e = table[key];
        if (e.factors.empty()) {
            e.factors.resize(static_cast<std::size_t>(factors_));
            for (double& f : e.factors) f = init(rng);
        }
        ++e.count;
    };
    for (const auto& [user, item, value] : data) {
        touch(users_, user);
        touch(items_, item);
    }

    std::vector<std::size_t> order(data.size());
    std::iota(order.begin(), order.end(), 0);
    for (int epoch = 0; epoch < epochs_; ++epoch) {
        std::shuffle(order.begin(), order.end(), rng);
        for (std::size_t i : order) {
            const auto& [user, item, value] = data[i];
            Entry& u = users_[user];
            Entry& v = items_[item];
            double guess = u.bias + v.bias;
            for (int k = 0; k < factors_; ++k) guess += u.factors[k] * v.factors[k];
            // Error is capped so one extreme report cannot blow up the fit.
            const double error = std::clamp(value - guess, -30.0, 30.0);
            u.bias += rate_ * (error - reg_ * u.bias);
            v.bias += rate_ * (error - reg_ * v.bias);
            for (int k = 0; k < factors_; ++k) {
                const double pu = u.factors[k], qv = v.factors[k];
                u.factors[k] += rate_ * (std::clamp(error, -5.0, 5.0) * qv - reg_ * pu);
                v.factors[k] += rate_ * (std::clamp(error, -5.0, 5.0) * pu - reg_ * qv);
            }
        }
    }
}

double MatrixFactorization::predict(const std::string& user, const std::string& item) const {
    const auto u = users_.find(user);
    const auto v = items_.find(item);
    double guess = 0.0;
    if (u != users_.end()) guess += u->second.bias;
    if (v != items_.end()) guess += v->second.bias;
    if (u != users_.end() && v != items_.end()) {
        for (int k = 0; k < factors_; ++k) guess += u->second.factors[k] * v->second.factors[k];
    }
    return guess;
}

int MatrixFactorization::support(const std::string& user, const std::string& item) const {
    const auto u = users_.find(user);
    const auto v = items_.find(item);
    return (u == users_.end() ? 0 : u->second.count) + (v == items_.end() ? 0 : v->second.count);
}

BufferBandit::BufferBandit(std::vector<double> arms, double late_cost, int min_samples)
    : arms_(std::move(arms)), late_cost_(late_cost), min_samples_(min_samples) {
    if (arms_.empty()) throw std::invalid_argument("BufferBandit needs at least one arm");
}

void BufferBandit::update(const std::string& context, double residual) {
    State& s = states_[context];
    if (s.value.empty()) s.value.assign(arms_.size(), 0.0);
    ++s.count;
    // Running average that keeps a floor on the step, so old trips fade.
    const double step = std::max(1.0 / s.count, 0.05);
    for (std::size_t a = 0; a < arms_.size(); ++a) {
        const double miss = residual - arms_[a];
        const double reward = -(miss > 0 ? late_cost_ * miss : -miss);
        s.value[a] += step * (reward - s.value[a]);
    }
}

double BufferBandit::offset(const std::string& context) const {
    const auto s = states_.find(context);
    if (s == states_.end() || s->second.count < min_samples_) return 0.0;
    const auto best = std::max_element(s->second.value.begin(), s->second.value.end());
    return arms_[static_cast<std::size_t>(best - s->second.value.begin())];
}

int BufferBandit::samples(const std::string& context) const {
    const auto s = states_.find(context);
    return s == states_.end() ? 0 : s->second.count;
}

}  // namespace recsys
