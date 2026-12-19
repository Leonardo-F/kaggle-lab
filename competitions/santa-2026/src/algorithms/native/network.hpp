#pragma once

#include <algorithm>
#include <array>
#include <cassert>
#include <cmath>
#include <cstdint>
#include <cstdlib>
#include <iostream>
#include <limits>
#include <numeric>
#include <random>
#include <stdexcept>
#include <string>
#include <tuple>
#include <unordered_map>
#include <unordered_set>
#include <utility>
#include <vector>

namespace joint {
using namespace std;
using I = int64_t;
using Wide = __int128_t;

struct Step {
    I v, a, b;
    char op;
};
using Graph = vector<Step>;

struct Random {
    uint64_t state;
    explicit Random(uint64_t seed) : state(seed + 0x9e3779b97f4a7c15ULL) {}
    uint64_t next() {
        state ^= state >> 12;
        state ^= state << 25;
        state ^= state >> 27;
        return state * 2685821657736338717ULL;
    }
    int operator()(int n) {
        return int((uint64_t(uint32_t(next() >> 32)) * n) >> 32);
    }
    double unit() { return double(next() >> 11) * 0x1.0p-53; }
    template<class T> void shuffle(vector<T>& v) {
        for (int j = (int)v.size(); j > 1; --j) swap(v[j - 1], v[(*this)(j)]);
    }
};

struct Puzzle {
    int regs;
    I limit;
    vector<I> starts, targets;
    Graph input;
    explicit Puzzle(int r, istream& in = cin) : regs(r) {
        int s, t, n;
        if (!(in >> limit >> s >> t >> n) || s < 1 || s > r || r > 1024 ||
            n < 0 || n > 4096 || t < 0 || t > 4096 || limit < 1 ||
            limit > 1'000'000'000'000'000'000LL) throw invalid_argument("input bounds");
        auto read = [&](vector<I>& values, int count) {
            while (count--) {
                I x;
                if (!(in >> x) || x < 1 || x > limit) throw invalid_argument("input value");
                if (find(values.begin(), values.end(), x) == values.end()) values.push_back(x);
            }
        };
        read(starts, s);
        read(targets, t);
        input.resize(n);
        for (auto& e : input) {
            if (!(in >> e.v >> e.op >> e.a >> e.b) || !valid(e))
                throw invalid_argument("input recipe");
        }
    }
    bool valid(Step e) const {
        if (min({e.v, e.a, e.b}) < 1 || max({e.v, e.a, e.b}) > limit) return false;
        switch (e.op) {
            case '+': return e.a + e.b == e.v;
            case '-': return e.a - e.b == e.v;
            case '*': return Wide(e.a) * e.b == e.v;
            case '/': return Wide(e.v) * e.b == e.a;
            default: return false;
        }
    }
    void write(const Graph& g) const {
        unordered_set<I> done(starts.begin(), starts.end());
        cout << g.size() << '\n';
        for (auto e : g) {
            if (!valid(e) || !done.count(e.a) || !done.count(e.b) || !done.insert(e.v).second)
                throw logic_error("invalid output graph");
            cout << e.v << ' ' << e.op << ' ' << e.a << ' ' << e.b << '\n';
        }
        if (!g.empty()) for (I x : targets) if (!done.count(x)) throw logic_error("missing target");
    }
};

struct Node {
    int a = -1, b = -1;
    bool target = false;
    int users = 0;
    I value;
    char op = 0;
    explicit Node(I v) : value(v) {}
};

// Number vertices in topological order. Seeds are a fixed prefix and carry no cost.
struct Network {
    int s, n;
    vector<Node> v;
    unordered_map<I,int> id;
    Network(const Puzzle& p, const Graph& g) : s(p.starts.size()), n(s + g.size()) {
        v.reserve(n);
        id.reserve(n * 2);
        for (I x : p.starts) {
            id.emplace(x, v.size());
            v.emplace_back(x);
        }
        for (auto e : g) {
            int a = id.at(e.a), b = id.at(e.b);
            if (!id.emplace(e.v, v.size()).second) throw logic_error("repeated output");
            v.emplace_back(e.v);
            v.back().op = e.op;
            v.back().a = a;
            v.back().b = b;
            ++v[a].users;
            if (a != b) ++v[b].users;
        }
        for (I x : p.targets) v[id.at(x)].target = true;
    }
    Step edge(int k) const {
        auto x = v[k];
        return {x.value, v[x.a].value, v[x.b].value, x.op};
    }
    vector<int> topo() const {
        vector<int> out(n - s);
        iota(out.begin(), out.end(), s);
        return out;
    }
    Graph export_order(const vector<int>& order) const {
        Graph g;
        for (int k : order) g.push_back(edge(k));
        return g;
    }
    int peak(const vector<int>& order) const {
        vector<int> left(n);
        int live = 0, pk = 0;
        for (int j = 0; j < n; ++j) {
            left[j] = v[j].users;
            live += j < s && left[j] > 0;
        }
        for (int j : order) {
            const auto& x = v[j];
            live -= --left[x.a] == 0;
            if (x.b != x.a) live -= --left[x.b] == 0;
            pk = max(pk, live + 1); // Even a dead output needs a write slot.
            live += left[j] > 0;
        }
        return pk;
    }
};

// Merge two fixed subsequences. At prefixes (i,j), live = produced - last-use-
// completed. Both terms are sums of rectangles. Cross-axis arcs constrain
// individual transitions. This is an O(n^2) implementation of interleave.py.
class OrderSearch {
    const Network& net;
    int r;
    vector<int> left, right, pos, lastL, lastR;
    vector<int> delta, needL, needR, cost;
    vector<uint8_t> back;
    static constexpr int INF = 1000000000;
public:
    OrderSearch(const Network& graph, int registers) : net(graph), r(registers) {}
    bool improve(vector<int>& order, Random& rng, int block, int mode = 0) {
        left.assign(1, -1);
        right.assign(1, -1);
        pos.assign(net.n, 0);
        int side = 0, run = 0;
        for (int x : order) {
            if (!run) {
                side = rng(2);
                run = block == 1 ? 1 : 1 + rng(2 * block);
            }
            --run;
            pos[x] = side ? -int(right.size()) : int(left.size());
            (side ? right : left).push_back(x);
        }
        const int h = int(left.size()), w = int(right.size());
        delta.assign(h*w, 0);
        back.resize(h*w);
        needL.assign(h, 0);
        needR.assign(w, 0);
        lastL.assign(net.n, 0);
        lastR.assign(net.n, 0);
        for (int x : order) {
            for (int z : {net.v[x].a, net.v[x].b}) {
                if (pos[x] > 0) {
                    lastL[z] = pos[x];
                    needL[pos[x]] = max(needL[pos[x]], -pos[z]);
                } else {
                    lastR[z] = -pos[x];
                    needR[-pos[x]] = max(needR[-pos[x]], pos[z]);
                }
            }
        }
        for (int x = 0; x < net.n; ++x) if (net.v[x].users) {
            ++delta[pos[x] > 0 ? pos[x] * w : -pos[x]];
            --delta[lastL[x]*w + lastR[x]];
        }
        cost.assign(w, INF);
        cost[0] = 0;
        const int threshold = mode == 0 ? r : r - 3;
        for (int i = 0; i < h; ++i) {
            int live = 0;
            for (int j = 0; j < w; ++j) {
                const int k = i*w + j;
                if (i) delta[k] += delta[k - w];
                live += delta[k];
                if (i + j == 0) continue;
                int a = INF, b = INF;
                auto extra = [&](int x) {
                    int over = max(0, live + int(!net.v[x].users) - threshold);
                    return live + (mode ? 5 : 800) * over * over;
                };
                if (i && j >= needL[i] && cost[j] < INF) a = cost[j] + extra(left[i]);
                if (j && i >= needR[j] && cost[j-1] < INF) b = cost[j-1] + extra(right[j]);
                back[k] = a <= b;
                cost[j] = min(a, b);
            }
        }
        if (cost.back() >= INF) return false;
        int i = h-1, j = w-1;
        while (i || j) {
            int k = i + j - 1;
            if (back[i*w+j]) order[k] = left[i--];
            else order[k] = right[j--];
        }
        return net.peak(order) <= r;
    }
    bool arrange(vector<int>& order, Random& rng, int rounds) {
        if (net.peak(order) <= r) return true;
        const int widths[] = {1, 5, 14, 3, 1, 9, 20, 2};
        for (int j = 0; j < rounds; ++j) {
            if (improve(order, rng, widths[j % 8], j % 12 == 8)) return true;
        }
        return false;
    }
};

// Discard unreachable instructions and order by the old positions wherever
// dependencies permit. A patch supplies one or more replacement subprograms.
inline Graph patch(const Puzzle& p, const Graph& current, const Graph& change) {
    unordered_map<I,Step> edges;
    edges.reserve(2 * (current.size() + change.size()));
    for (auto e : current) edges.emplace(e.v, e);
    for (auto e : change) edges[e.v] = e;
    unordered_map<I,int> seen;
    seen.reserve(2 * edges.size());
    for (I x : p.starts) seen.emplace(x, 2);
    auto mark = [&](auto&& self, I v) -> bool {
        auto [it, fresh] = seen.emplace(v, 1);
        if (!fresh) return it->second == 2;
        auto e = edges.find(v);
        if (e == edges.end() || !self(self, e->second.a) || !self(self, e->second.b)) return false;
        seen[v] = 2;
        return true;
    };
    for (I x : p.targets) if (!mark(mark, x)) return {};
    Graph g;
    auto emit = [&](auto&& self, I v) -> void {
        auto it = seen.find(v);
        if (it == seen.end() || it->second != 2 || !edges.count(v)) return;
        Step e = edges.at(v);
        it->second = 3;
        self(self, e.a);
        self(self, e.b);
        g.push_back(e);
    };
    for (auto e : current) emit(emit, e.v);
    for (I x : p.targets) emit(emit, x);
    return g;
}

inline bool schedule(const Puzzle& p, Graph& g, Random& rng, int rounds) {
    Network net(p, g);
    auto order = net.topo();
    if (!OrderSearch(net, p.regs).arrange(order, rng, rounds)) return false;
    g = net.export_order(order);
    return true;
}
} // namespace joint
