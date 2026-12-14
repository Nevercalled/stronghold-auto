#include "shop.h"
#include <iostream>

int main(int argc, char** argv) {
    using namespace stronghold;
    int count, reserve;
    if (argc < 2 || !(std::cin >> count >> reserve) || (count != 4 && count != 5))
        return 1;
    Shop frames[2];
    for (auto& frame : frames) {
        int gold;
        if (!(std::cin >> gold)) return 1;
        frame.gold = gold;
        for (int i = 0; i < count; ++i) {
            Slot card;
            if (!(std::cin >> card.name >> card.cost)) return 1;
            if (card.cost <= 0) frame.slots.push_back(std::nullopt);
            else frame.slots.push_back(card);
        }
    }
    auto action = choose(frames[0], frames[1],
                         std::vector<std::string>(argv + 1, argv + argc), reserve);
    if (action) std::cout << action->index << '\n';
}
