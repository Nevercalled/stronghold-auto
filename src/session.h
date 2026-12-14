#pragma once
#include "shop.h"
#include <algorithm>
#include <tuple>

namespace stronghold {
enum class Preference { clear, balanced, growth };

// All forecasts compare the same locked core group. Unknown forecasts
// are omitted by the caller rather than credited with fictional gains.
struct Forecast {
    int danger, margin, cost;
    std::vector<int> layers;
};

inline bool better(Forecast a, Forecast b, Preference pref) {
    if (a.danger != b.danger) return a.danger < b.danger;
    std::sort(a.layers.begin(), a.layers.end());
    std::sort(b.layers.begin(), b.layers.end());
    if (a.danger || pref == Preference::clear || a.layers.empty() ||
        a.layers.size() != b.layers.size()) {
        if (a.margin != b.margin) return a.margin > b.margin;
    } else if (pref == Preference::balanced) {
        if (a.layers.front() != b.layers.front()) return a.layers.front() > b.layers.front();
        if (a.margin != b.margin) return a.margin > b.margin;
    }
    if (a.layers != b.layers) return a.layers > b.layers;
    if (a.margin != b.margin) return a.margin > b.margin;
    return a.cost < b.cost;
}

struct Scene {
    std::string page;
    int round, revision;
    Shop shop;
    bool operator==(const Scene&) const = default;
};

struct Frame {
    long long id;
    std::string game, mode;
    bool own;
    Scene scene;
    int slot; // zero-based confirmation index
    Slot detail;
    bool ready_allowed;
    int remaining_ms;
    Preference preference = Preference::clear;
    std::optional<Forecast> baseline;
    std::vector<std::pair<int, Forecast>> offers;
};

struct Decision {
    std::string action, reason;
    int slot = -1;
};

class Session {
    enum class Pending { none, detail, payment, ready };
    Pending pending = Pending::none;
    std::optional<Scene> previous;
    std::optional<Buy> order;
    std::string game, mode;
    long long last = -1;
    int retries = 0, round = 0;
    bool paused = false, ended = false;
    bool round_locked = false;

    void close_preparation(int observed_round) {
        round = std::max(round, observed_round);
        round_locked = true;
        previous.reset();
    }

    Decision pause(std::string why) {
        paused = true;
        return {"pause", why};
    }
    Decision retry() {
        if (++retries > 2) return pause("unverified");
        return {"wait", "resample"};
    }
    Decision verified(std::string why) {
        previous.reset();
        pending = Pending::none;
        order.reset();
        retries = 0;
        return {"verified", why};
    }
public:
    Decision step(const Frame& f, const std::vector<std::string>& targets,
                  int reserve, int budget_ms) {
        const auto& s = f.scene;
        const auto& p = s.page;
        if (paused || ended) return {"wait", paused ? "paused" : "ended"};
        if (p == "stop" || p == "disconnected" || p == "permission_lost")
            return pause(p);
        if (f.id <= last) return {"wait", "stale_frame"};
        last = f.id;
        if (game.empty()) { game = f.game; mode = f.mode; }
        if (game.empty() || f.game != game || mode != f.mode ||
            (mode != "solo" && mode != "joint")) return pause("identity");
        if (!f.own) {
            if (pending != Pending::none) return pause("view_changed");
            previous.reset();
            return {"wait", "spectator"};
        }
        if (p == "settlement") {
            ended = true;
            return {"record", pending == Pending::none ? "settled" : "unresolved"};
        }
        if (s.round > 0 && s.round < round) return pause("old_round");
        if (pending != Pending::none) {
            if (p == "unknown") return retry();
            if (pending == Pending::ready) {
                if (p == "ready" || p == "battle" || p == "boss" ||
                    (p == "defense" && mode == "joint")) {
                    if (s.round > 0 && s.round != round) return pause("ready_round_changed");
                    close_preparation(s.round);
                    return verified("ready");
                }
                if (p == "ready_warning") return pause("funds_warning");
                return retry();
            }
            if (s.round != previous->round || s.revision != previous->revision)
                return pause("shop_changed");
            auto& b = *order;
            if (pending == Pending::detail) {
                if (p == "shop" && s == *previous) return retry();
                if (p != "detail" || f.slot != static_cast<int>(b.index) ||
                    f.detail != b.card || s.shop.gold != previous->shop.gold ||
                    f.remaining_ms < budget_ms) return pause("detail_mismatch");
                pending = Pending::payment;
                retries = 0;
                return {"confirm", "same_offer", f.slot};
            }
            if (p == "detail") return retry();
            if (p != "shop") return pause("payment_interrupted");
            auto expected = previous->shop;
            expected.slots[b.index] = Slot{"", 0};
            if (confirmed(b, s.shop) && expected.slots == s.shop.slots)
                return verified("paid");
            return retry();
        }
        if (p == "ready" || p == "battle" || p == "boss" ||
            (p == "defense" && mode == "joint")) {
            close_preparation(s.round);
            return {"wait", p};
        }
        if (p != "shop") {
            previous.reset();
            if (p == "detail" || p == "upgrade" || p == "coin_detail" ||
                p == "ready_warning") return pause("orphan_dialog");
            return {"wait", p};
        }
        if (s.round <= 0 || s.revision < 0 || !s.shop.gold || *s.shop.gold < 0 ||
            (s.shop.slots.size() != 4 && s.shop.slots.size() != 5) ||
            reserve < 0 || budget_ms <= 0 || f.remaining_ms <= 0) {
            previous.reset();
            return {"wait", "incomplete"};
        }
        if (round_locked && s.round == round) {
            return {"wait", "preparation_closed"};
        }
        if (s.round > round) {
            round = s.round;
            round_locked = false;
            previous.reset();
        }
        for (const auto& card : s.shop.slots) {
            if (!card || (card->name.empty() ? card->cost != 0 : card->cost <= 0)) {
                previous.reset();
                return {"wait", "incomplete_slot"};
            }
        }
        if (!previous || *previous != s) {
            previous = s;
            return {"wait", "first_frame"};
        }
        if (f.remaining_ms >= budget_ms) {
            if (f.baseline) {
                Forecast best = *f.baseline;
                order.reset();
                for (const auto& [index, prediction] : f.offers) {
                    if (index < 0 || static_cast<std::size_t>(index) >= s.shop.slots.size())
                        continue;
                    const Slot& card = *s.shop.slots[index];
                    if (card.name.empty() || card.cost > *s.shop.gold - reserve ||
                        prediction.layers.size() != best.layers.size()) continue;
                    auto candidate = prediction;
                    candidate.cost = card.cost;
                    if (better(candidate, best, f.preference)) {
                        best = candidate;
                        order = Buy{static_cast<std::size_t>(index), card, *s.shop.gold};
                    }
                }
            } else {
                order = choose(previous->shop, s.shop, targets, reserve);
            }
            if (order) {
                pending = Pending::detail;
                return {"select", f.baseline ? "forecast" : "affordable", static_cast<int>(order->index)};
            }
        }
        if (f.ready_allowed) {
            close_preparation(s.round);
            pending = Pending::ready;
            return {"ready", "formation_checked"};
        }
        return {"wait", "no_plan"};
    }
};
}
