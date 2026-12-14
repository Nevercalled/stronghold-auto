#pragma once

#include <optional>
#include <string>
#include <vector>

namespace stronghold {
struct Slot {
    std::string name;
    int cost;
    bool operator==(const Slot&) const = default;
};

struct Shop {
    std::optional<int> gold;
    // nullopt means unreadable. A recognized empty slot has an empty name.
    std::vector<std::optional<Slot>> slots;
    bool operator==(const Shop&) const = default;
};

struct Buy {
    std::size_t index;
    Slot card;
    int gold_before;
};

std::optional<Buy> choose(const Shop& previous, const Shop& current,
                          const std::vector<std::string>& targets, int reserve);
bool confirmed(const Buy& action, const Shop& after);
}
