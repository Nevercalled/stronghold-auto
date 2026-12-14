#include "shop.h"

namespace stronghold {
std::optional<Buy> choose(const Shop& previous, const Shop& current,
                          const std::vector<std::string>& targets, int reserve) {
    if (previous != current || !current.gold || reserve < 0 || *current.gold < reserve)
        return std::nullopt;

    for (const auto& name : targets) {
        if (name.empty()) continue;
        for (std::size_t i = 0; i < current.slots.size(); ++i) {
            const auto& slot = current.slots[i];
            if (slot && slot->name == name && slot->cost > 0 &&
                slot->cost <= *current.gold - reserve)
                return Buy{i, *slot, *current.gold};
        }
    }
    return std::nullopt;
}

bool confirmed(const Buy& action, const Shop& after) {
    if (action.index >= after.slots.size()) return false;
    const auto& slot = after.slots[action.index];
    return slot && slot->name.empty() &&
           after.gold == action.gold_before - action.card.cost;
}
}
