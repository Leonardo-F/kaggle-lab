// Native invariants for the research-only search. No official data needed.
#include "walk.hpp"
#include "shelf.hpp"
#include <sstream>

using namespace joint;

int reference(const Network& net, vector<int> order) {
    unordered_set<int> used;
    for (int j = 0; j < net.s; ++j) used.insert(j);
    int pk = 0;
    for (int j : order) {
        assert(used.count(net.v[j].a) && used.count(net.v[j].b));
        assert(used.insert(j).second);
    }
    assert(int(used.size()) == net.n);
    used.clear();
    reverse(order.begin(),order.end());
    for (int j : order) {
        used.erase(j);
        pk = max(pk,int(used.size())+1);
        used.insert(net.v[j].a);
        used.insert(net.v[j].b);
    }
    return pk;
}

int main() {
    istringstream in("1000000000000000000 2 2 4 3 4 9 12 "
                     "6 + 3 3 8 + 4 4 9 + 3 6 12 + 4 8");
    Puzzle p(3,in);
    Network net(p,p.input);
    Random rng(848660);
    assert(net.peak(net.topo()) == 4);
    auto order = net.topo();
    assert(OrderSearch(net,3).arrange(order,rng,32));
    assert(reference(net,order) == 3);
    order = net.topo();
    assert(Relocate(net,3).run(order,rng,1600));
    assert(reference(net,order) == 3);
    assert(!p.valid({1'000'000'000'000'000'000LL,1'000'000'000'000'000'000LL,100,'*'}));
    assert(!p.valid({4,9,2,'/'}));
    assert(p.valid({9007199254740993LL,9007199254740992LL,1,'+'}));
    assert(patch(p,p.input,{{9,12,3,'-'},{12,9,3,'+'}}).empty());
    auto short_graph = patch(p,p.input,{{9,3,3,'*'},{12,3,4,'*'}});
    assert(short_graph.size() == 2);
    for (int rep = 0; rep < 60; ++rep) {
        auto seed = p.input;
        vector<I> values = {3,4,6,8,9,12};
        int n = rng(95)+5;
        for (int i = 0; i < n; ++i) {
            I x = values[rng(values.size())], y = values[rng(values.size())];
            if (find(values.begin(),values.end(),x+y) == values.end()) {
                values.push_back(x+y);
                seed.push_back({x+y,x,y,'+'});
            }
        }
        Network g(p,seed);
        auto test = g.topo();
        for (int j = 0; j < 10; ++j) {
            OrderSearch(g,3).improve(test,rng,rng(14)+1);
            assert(reference(g,test) == g.peak(test));
        }
        Relocate(g,3).run(test,rng,300);
        assert(reference(g,test) == g.peak(test));
    }
    Shelf shelf({3,4,6,8},1000000);
    for (int t = 1; t <= 400; ++t) {
        Graph path;
        if (!shelf.three(t,path)) continue;
        unordered_set<I> computed = {3,4,6,8};
        assert(path.size() <= 3);
        for (auto e : path) {
            assert(p.valid(e) && computed.count(e.a) && computed.count(e.b));
            computed.insert(e.v);
        }
        assert(computed.count(t));
    }
    for (int i = 0; i < 15; ++i) {
        WalkStats counts;
        auto shorter = walk(p,p.input,rng,counts,20,600,2,9,5,400,6);
        assert(!shorter.empty() && shorter.size() <= 4);
        Network out(p,shorter);
        assert(reference(out,out.topo()) <= p.regs);
        for (auto e : shorter) assert(p.valid(e));
    }
    cout << "Native checks passed.\n";
}
