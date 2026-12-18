#include "session.h"
#include <iostream>
#include <sstream>
#include <string_view>

int main(int argc, char** argv) {
    using namespace stronghold;
    if (argc > 2 || (argc == 2 && std::string_view(argv[1]) != "--shop-advice")) return 2;
    Session session(argc == 2);
    std::string line;
    while (std::getline(std::cin, line)) {
        std::istringstream in(line);
        Frame f{};
        auto& s = f.scene;
        int gold, count, reserve, budget, n;
        if (!(in >> f.id >> f.game >> f.mode >> f.own >> s.page >> s.round
                 >> s.revision >> gold >> f.slot >> f.detail.name >> f.detail.cost
                 >> f.slot_count >> f.ready_allowed >> f.remaining_ms >> reserve >> budget >> count)
            || count < 0 || count > 5) return 2;
        if (gold >= 0) s.shop.gold = gold;
        for (int i = 0; i < count; ++i) {
            Slot card;
            if (!(in >> card.name >> card.cost)) return 2;
            if (card.name == "?") s.shop.slots.push_back(std::nullopt);
            else {
                if (card.name == "-") card.name.clear();
                s.shop.slots.push_back(card);
            }
        }
        if (!(in >> n) || n < 0 || n > 512) return 2;
        std::vector<std::string> targets(n);
        for (auto& name : targets) if (!(in >> name)) return 2;
        if (!(in >> s.level >> s.frozen >> f.refresh_budget >> f.future_shop)) return 2;
        for (int& price : s.prices) if (!(in >> price)) return 2;
        int preference;
        if (!(in >> preference) || preference < -1 || preference > 2) return 2;
        if (preference >= 0) {
            f.preference = static_cast<Preference>(preference);
            int cores, offers;
            if (!(in >> cores >> offers) || cores < 2 || cores > 26 ||
                offers < 0 || offers > count + 3) return 2;
            auto read = [&](Forecast& value) {
                if (!(in >> value.danger >> value.margin) || value.danger < 0) return false;
                value.layers.resize(cores);
                for (int& v : value.layers) if (!(in >> v) || v < 0) return false;
                return true;
            };
            if (!read(f.baseline.emplace())) return 2;
            for (int i = 0; i < offers; ++i) {
                auto& offer = f.offers.emplace_back();
                if (!(in >> offer.slot >> offer.operation >> offer.extra_cost >> offer.duration_ms)
                    || offer.extra_cost < 0 || offer.duration_ms < 0 || !read(offer.prediction)) return 2;
                if (offer.operation == -1) {
                    if (offer.slot < 0 || offer.slot >= count) return 2;
                } else if (offer.operation < 0 || offer.operation >= 3 || offer.slot != -1) return 2;
            }
        }
        if (!(in >> std::ws).eof()) return 2;
        auto d = session.step(f, targets, reserve, budget);
        std::cout << d.action << ' ' << d.reason << ' ' << d.slot << std::endl;
    }
}
