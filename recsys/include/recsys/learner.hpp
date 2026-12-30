#pragma once

// Learning from user feedback.
//
//   MatrixFactorization  collaborative filtering over (user, item, value):
//                        value ~ user_bias + item_bias + dot(user, item).
//                        Used for wait-time error per trip context, and for
//                        which tips each user finds helpful.
//   BufferBandit         a contextual bandit (reinforcement learning) that
//                        picks how many minutes to add to the planning wait.
//                        Reward is minus the cost of being wrong, where
//                        running late costs more than arriving early.

#include <map>
#include <string>
#include <tuple>
#include <unordered_map>
#include <vector>

namespace recsys {

using Interaction = std::tuple<std::string, std::string, double>;  // user, item, value

class MatrixFactorization {
public:
    MatrixFactorization(int factors = 4, int epochs = 200, double rate = 0.02, double reg = 0.1);

    // Refits from scratch. Deterministic for the same input order.
    void fit(const std::vector<Interaction>& data);
    // Unknown users or items contribute nothing, so a cold start predicts 0.
    double predict(const std::string& user, const std::string& item) const;
    // Number of observations behind a prediction (for shrinkage).
    int support(const std::string& user, const std::string& item) const;

private:
    struct Entry {
        double bias = 0.0;
        std::vector<double> factors;
        int count = 0;
    };
    int factors_, epochs_;
    double rate_, reg_;
    std::unordered_map<std::string, Entry> users_, items_;
};

class BufferBandit {
public:
    explicit BufferBandit(std::vector<double> arms = {-3, 0, 3, 6, 10, 15},
                          double late_cost = 3.0, int min_samples = 3);

    // residual = actual wait - predicted planning wait. The actual wait is
    // observed, so every arm's reward is known and all are updated.
    void update(const std::string& context, double residual);
    // Best arm for the context, or 0 until min_samples have been seen.
    double offset(const std::string& context) const;
    int samples(const std::string& context) const;

private:
    struct State {
        std::vector<double> value;
        int count = 0;
    };
    std::vector<double> arms_;
    double late_cost_;
    int min_samples_;
    std::map<std::string, State> states_;
};

}  // namespace recsys
