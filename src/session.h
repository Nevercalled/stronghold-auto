#pragma once
#include "shop.h"
#include <algorithm>
#include <array>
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
    int level = -1, frozen = -1;
    std::array<int, 3> prices{-1, -1, -1};
    bool operator==(const Scene&) const = default;
};

inline constexpr std::array<const char*, 3> operations{"refresh", "freeze", "upgrade"};

struct Offer {
    int slot; // -1 for a shop operation
    int operation; // index in operations, or -1 for a card
    int extra_cost, duration_ms;
    Forecast prediction;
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
    int slot_count = 0; // observed independently on the detail page
    Preference preference = Preference::clear;
    std::optional<Forecast> baseline;
    std::vector<Offer> offers;
    int refresh_budget = 0;
    bool future_shop = false;
};

struct Decision {
    std::string action, reason;
    int slot = -1;
};

class Session {
    enum class Pending { none, detail, payment, ready, economy };
    int operation = -1;
    Pending pending = Pending::none;
    std::optional<Scene> previous;
    std::optional<Buy> order;
    std::string game, mode;
    long long last = -1;
    int retries = 0, round = 0, refresh_spent = 0;
    bool paused = false, ended = false;
    bool round_locked = false;
    bool shop_advice;

    bool same_offer(const Frame& f) const {
        const auto& s = f.scene;
        return s.round == previous->round && s.revision == previous->revision &&
            f.slot == static_cast<int>(order->index) &&
            f.slot_count == static_cast<int>(previous->shop.slots.size()) &&
            f.detail == order->card && s.shop.gold == previous->shop.gold;
    }

    bool paid(const Scene& s) const {
        if (s.round != previous->round || s.revision != previous->revision)
            return false;
        auto expected = previous->shop;
        expected.slots[order->index] = Slot{"", 0};
        return confirmed(*order, s.shop) && expected.slots == s.shop.slots;
    }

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
    explicit Session(bool shop_advice = false) : shop_advice(shop_advice) {}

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
            if (pending != Pending::none && !shop_advice) return pause("view_changed");
            pending = Pending::none;
            order.reset();
            previous.reset();
            return {"wait", "spectator"};
        }
        if (s.round > 0 && s.round < round) return pause("old_round");
        if (p == "settlement") {
            ended = true;
            return {"record", pending == Pending::none ? "settled" : "unresolved"};
        }
        if (shop_advice && (pending == Pending::detail || pending == Pending::payment)) {
            if (p == "detail" && same_offer(f)) {
                if (f.remaining_ms <= 0 || f.remaining_ms < budget_ms)
                    return {"wait", "deadline"};
                pending = Pending::payment;
                return {"confirm", "same_offer", f.slot};
            }
            if (p == "shop" && pending == Pending::payment && paid(s))
                return verified("paid");
            if (p != "shop" || pending == Pending::payment)
                previous.reset();
            pending = Pending::none;
            order.reset();
        }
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
            if (pending == Pending::economy) {
                const auto& old = *previous;
                if (p != "shop" || s.round != old.round || s.revision < old.revision)
                    return pause("economy_interrupted");
                if (!s.shop.gold || *s.shop.gold != *old.shop.gold - old.prices[operation])
                    return retry();
                if ((s.shop.slots.size() != 4 && s.shop.slots.size() != 5) ||
                    std::any_of(s.shop.slots.begin(), s.shop.slots.end(),
                                [](const auto& card) { return !card; })) return retry();
                const std::string action = operations[operation];
                if (action == "freeze") {
                    if (s.frozen != 1 || s.revision != old.revision ||
                        s.shop.slots != old.shop.slots || s.level != old.level) return retry();
                } else {
                    if (s.revision != old.revision + 1) return retry();
                    if (action == "upgrade" && s.level != old.level + 1) return retry();
                    if (action == "refresh" && (s.level != old.level ||
                        s.shop.slots.size() != old.shop.slots.size())) return retry();
                }
                if (action == "refresh") refresh_spent += old.prices[operation];
                return verified(action + "_verified");
            }
            if (s.round != previous->round || s.revision != previous->revision)
                return pause("shop_changed");
            if (pending == Pending::detail) {
                if (p == "shop" && s == *previous) return retry();
                if (p != "detail" || !same_offer(f) || f.remaining_ms < budget_ms)
                    return pause("detail_mismatch");
                pending = Pending::payment;
                retries = 0;
                return {"confirm", "same_offer", f.slot};
            }
            if (p == "detail") return retry();
            if (p != "shop") return pause("payment_interrupted");
            if (paid(s)) return verified("paid");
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
                p == "ready_warning")
                return shop_advice ? Decision{"wait", "unmatched_dialog"} : pause("orphan_dialog");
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
            refresh_spent = 0;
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
                operation = -1;
                for (const Offer& offer : f.offers) {
                    auto candidate = offer.prediction;
                    if (candidate.layers.size() != best.layers.size() ||
                        offer.duration_ms > f.remaining_ms - budget_ms) continue;
                    int price;
                    if (offer.operation >= 0) {
                        if (shop_advice) continue;
                        const std::string action = operations.at(offer.operation);
                        price = s.prices.at(offer.operation);
                        if (price < 0 || s.frozen != 0 || s.level < 0) continue;
                        if (action == "refresh" && (f.refresh_budget < refresh_spent ||
                            price > f.refresh_budget - refresh_spent)) continue;
                        if (action == "freeze" && !f.future_shop) continue;
                    } else {
                        const auto& card = *s.shop.slots.at(offer.slot);
                        if (card.name.empty()) continue;
                        price = card.cost;
                    }
                    if (price > *s.shop.gold - reserve ||
                        offer.extra_cost > *s.shop.gold - reserve - price) continue;
                    candidate.cost = price + offer.extra_cost;
                    if (!better(candidate, best, f.preference)) continue;
                    best = candidate;
                    operation = offer.operation;
                    if (operation < 0) {
                        auto index = static_cast<std::size_t>(offer.slot);
                        order = Buy{index, *s.shop.slots[index], *s.shop.gold};
                    } else {
                        order.reset();
                    }
                }
                if (operation >= 0) {
                    pending = Pending::economy;
                    return {operations[operation], "forecast"};
                }
            } else {
                order = choose(previous->shop, s.shop, targets, reserve);
            }
            if (order) {
                pending = Pending::detail;
                return {"select", f.baseline ? "forecast" : "affordable", static_cast<int>(order->index)};
            }
        }
        if (f.ready_allowed && !shop_advice) {
            close_preparation(s.round);
            pending = Pending::ready;
            return {"ready", "formation_checked"};
        }
        return {"wait", "no_plan"};
    }
};
}
