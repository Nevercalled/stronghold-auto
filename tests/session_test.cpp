#include "session.h"
#include <iostream>
#define CHECK(x) do { if (!(x)) { std::cerr << __LINE__ << ": " #x; return 1; } } while (0)
int main() {
    using namespace stronghold;
    Forecast a{0, 8, 2, {3, 5}}, b{0, 5, 2, {9, 4}}, c{0, 4, 1, {4, 10}};
    CHECK(better(a,b,Preference::clear));
    CHECK(better(b,a,Preference::balanced));
    CHECK(better(b,c,Preference::balanced));
    CHECK(better(c,b,Preference::growth));
    c.danger = 1;
    CHECK(better(a,c,Preference::growth));
    Frame f{0,"game","joint",true,{"shop",1,0,{6,{Slot{"A",2}, Slot{"B",2},
        Slot{"C",3}, Slot{"D",2}}}},0,{"A",2},false,5000};
    f.slot_count = 4;
    Session session;
    auto step = [&]() { ++f.id; return session.step(f, {"A"}, 2, 1000).action; };
    CHECK(step()=="wait");
    CHECK(session.step(f,{"A"},2,1000).reason=="stale_frame");
    CHECK(step()=="select");
    f.scene.page="detail";
    CHECK(step()=="confirm");
    CHECK(step()=="wait");
    f.scene.page="shop";
    CHECK(step()=="wait");
    CHECK(step()=="pause");
    CHECK(step()=="wait");
    session=Session{};
    CHECK(step()=="wait");
    f.own=false;
    CHECK(step()=="wait");
    f.own=true;
    CHECK(step()=="wait");
    CHECK(step()=="select");
    ++f.scene.revision;
    CHECK(step()=="pause");
}
