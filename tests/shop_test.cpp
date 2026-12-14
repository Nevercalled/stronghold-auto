#include "shop.h"
#include <iostream>

#define CHECK(expr) if (!(expr)) { std::cerr << "Failed: " #expr << '\n'; return 1; }

int main() {
    using namespace stronghold;
    const Shop shop{10, {Slot{"B", 2}, Slot{"A", 6}, std::nullopt}};
    const std::vector<std::string> targets{"A", "B"};
    auto buy = choose(shop, shop, targets, 4);
    CHECK(buy && buy->index == 1);
    auto fallback = choose(shop, shop, targets, 5);
    CHECK(fallback && fallback->index == 0);
    CHECK(!choose(shop, shop, targets, 9));
    Shop frame = shop;
    frame.gold.reset();
    CHECK(!choose(frame, frame, targets, 0));
    frame.gold = 4;
    CHECK(!choose(shop, frame, targets, 0));
    CHECK(!confirmed(*buy, shop));
    CHECK(!confirmed(*buy, frame));
    frame.slots[1].reset();
    CHECK(!confirmed(*buy, frame));
    frame.slots[1] = Slot{"", 0};
    CHECK(confirmed(*buy, frame));
    frame.gold = 3;
    CHECK(!confirmed(*buy, frame));
    frame.slots.clear();
    CHECK(!confirmed(*buy, frame));
}
