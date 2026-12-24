#pragma once
#include "walk.hpp"

namespace joint {
// Change the set of paid values. A cut can disable many recipes. Restore
// the whole reachable closure after every addition, without committing to
// which old vertices must survive except for targets.
struct CascadeStats {
    int cuts = 0, reached = 0, swaps = 0, joint = 0;
    int multi = 0, decreased = 0, lower = 0, saved = 0;
};

class Cascade : public Catalog {
    struct Cell {
        int ban = 0, ready = 0, used = 0, last = 0;
        Pair plan;
    };
    vector<Cell> c;
    vector<int> live, order, lost, todo, added, cuts;
    vector<uint64_t> keys;
    uint64_t signature = 0;
    int stamp = 0, missed = 0, peak = 0, victimCap;
    CascadeStats& stats;
    static uint64_t hash(I x) {
        uint64_t y = uint64_t(x) + 0x9e3779b97f4a7c15ULL;
        y = (y ^ (y >> 30)) * 0xbf58476d1ce4e5b9ULL;
        y = (y ^ (y >> 27)) * 0x94d049bb133111ebULL;
        return y ^ (y >> 31);
    }
    bool known(int x) const { return x < s || c[x].ready == stamp; }
    bool forbidden(int x) const { return c[x].ban == stamp; }
    bool possible(Pair e) const { return known(e.a) && known(e.b); }
    void record(int x, Pair e) {
        c[x].plan = e;
        c[x].ready = stamp;
        if (u[x].keep) --missed;
    }
    bool findEdge(int k, Pair& e, int skip = -1) {
        int count = u[k].count;
        if (count <= 0) return false;
        int j = count > 1 ? rng(count) : 0;
        const Pair* begin = &all[u[k].begin];
        for (int i = 0; i < count; ++i) {
            if (j == count) j = 0;
            Pair f = begin[j++];
            if (f.a != skip && f.b != skip && possible(f)) {
                e = f;
                return true;
            }
        }
        return false;
    }
    // The chosen graph supplies a cheap first topological pass. Some
    // alternatives become usable only through a previously later vertex.
    void close() {
        size_t size;
        do {
            size = lost.size();
            int left = 0;
            for (int k : lost) {
                if (known(k)) continue;
                Pair e = u[k].selected;
                if (possible(e) || findEdge(k,e)) record(k,e);
                else lost[left++] = k;
            }
            lost.resize(left);
        } while (missed && size > lost.size());
    }
    bool openCut(int amount, int favor) {
        ++stamp;
        ++stats.cuts;
        missed = targets.size();
        cuts.clear();
        int v = -1;
        for (int j = 0; j < 16; ++j) {
            int x = live[rng(live.size())];
            if (u[x].keep) continue;
            v = x;
            if (u[x].refs == 1 || (u[x].refs == 2 && !rng(2)) || !rng(9)) break;
        }
        if (v < 0) return false;
        cuts.push_back(v);
        c[v].ban = stamp;
        // Remove adjacent private operations, or two inputs of a common
        // consumer. A small component can be rebuilt with a new shared helper.
        for (int t = 0; t < 9 && int(cuts.size()) < amount; ++t) {
            int x = cuts[rng(cuts.size())];
            int y = -1;
            if (t < 4 && rng(3)) {
                Pair e = u[x].selected;
                y = rng(2) ? e.a : e.b;
            } else if (t < 7 && favor) {
                int offset = rng(live.size());
                for (int i = 0; i < int(live.size()); ++i) {
                    if (offset == int(live.size())) offset = 0;
                    int z = live[offset++];
                    auto e = u[z].selected;
                    if (e.a != x && e.b != x) continue;
                    y = (u[z].keep || rng(2)) ? (e.a == x ? e.b : e.a) : z;
                    break;
                }
            } else y = live[rng(live.size())];
            if (y < s || forbidden(y) || u[y].keep) continue;
            if (u[y].refs > 1 && rng(3)) continue;
            cuts.push_back(y);
            c[y].ban = stamp;
        }
        lost.clear();
        added.clear();
        for (int k : live) {
            if (forbidden(k)) continue;
            auto e = u[k].selected;
            if (possible(e)) record(k,e);
            else lost.push_back(k);
        }
        if (missed) close();
        if (u[v].refs > 1) ++stats.multi;
        return true;
    }
    struct Build { int k; Pair edge; };
    struct Path {
        int size = 0;
        array<Build,2> paid{};
        void push(int k, Pair e) { paid[size++] = {k,e}; }
    };
    bool make(int x, Path& path, int budget, int owner) {
        if (known(x)) return true;
        if (forbidden(x) || path.size >= budget) return false;
        Pair e;
        if (findEdge(x,e)) {
            path.push(x,e);
            return true;
        }
        if (budget-path.size < 2) return false;
        int count = u[x].count;
        if (count <= 0) return false;
        int j = rng(count);
        for (int i = 0; i < min(count,18); ++i) {
            if (j == count) j = 0;
            auto f = all[u[x].begin+j++];
            if (!known(f.a) && !known(f.b) && f.a != f.b) continue;
            int h = known(f.a) ? f.b : f.a;
            if (h == owner || forbidden(h) || !findEdge(h,e)) continue;
            path.push(h,e);
            path.push(x,f);
            return true;
        }
        return false;
    }
    bool grow(int budget, bool perturb) {
        // Seek a bridge into any blocked component, with a preference
        // for reactivating an actual target and for one-step bridges.
        if (lost.empty()) return false;
        int chosen = -1;
        Pair pivot;
        Path best;
        double cost = 100;
        int start = rng(lost.size()), viable = 0;
        for (int step = 0; step < int(lost.size()); ++step) {
            if (start == int(lost.size())) start = 0;
            int v = lost[start++];
            int count = u[v].count;
            if (!count) continue;
            int j = rng(count);
            for (int i = 0; i < min(count,48); ++i) {
                if (j == count) j = 0;
                auto e = all[u[v].begin+j++];
                if (forbidden(e.a) || forbidden(e.b)) continue;
                bool pa = !known(e.a), pb = !known(e.b) && e.a != e.b;
                int k = pa + pb;
                if (!k || k > budget) continue;
                Path add;
                if (pa && !make(e.a,add,budget-pb,v)) continue;
                if (pb && !make(e.b,add,budget,v)) continue;
                double weight = add.size + (perturb ? 1.7 : .75)*rng.unit()
                              - .32*u[v].keep - .09*min(4,u[v].refs);
                if (weight < cost) {
                    cost = weight;
                    best = add;
                    chosen = v;
                    pivot = e;
                }
                if (++viable > 9) break;
            }
            if (viable > 9) break;
        }
        if (chosen < 0) return false;
        for (int i = 0; i < best.size; ++i) {
            auto a = best.paid[i];
            if (!known(a.k)) {
                record(a.k,a.edge);
                added.push_back(a.k);
            }
        }
        record(chosen,pivot);
        if (missed) close();
        return true;
    }
    void mark(int k) {
        if (k < s || c[k].used == stamp) return;
        c[k].used = stamp;
        auto e = c[k].plan;
        mark(e.a);
        mark(e.b);
        todo.push_back(k);
    }
    void visit(int k) {
        if (k < s || c[k].used != stamp) return;
        c[k].used = 0;
        auto e = c[k].plan;
        visit(e.a);
        visit(e.b);
        order.push_back(k);
    }
    void materializeOrder() {
        // Retain the previous relative order whenever dependencies permit.
        order.clear();
        for (int k : live) visit(k);
        for (int k : targets) visit(k);
        for (int i = 0; i < s; ++i) c[i].last = 0;
        for (int k : order) c[k].last = 0;
        for (int k : order) {
            auto e = c[k].plan;
            ++c[e.a].last;
            if (e.a != e.b) ++c[e.b].last;
        }
        int used = 0;
        for (int i = 0; i < s; ++i) used += c[i].last > 0;
        peak = 0;
        for (int k : order) {
            auto e = c[k].plan;
            used -= --c[e.a].last == 0;
            if (e.a != e.b) used -= --c[e.b].last == 0;
            peak = max(peak,used+1);
            used += c[k].last > 0;
        }
    }
    void adopt() {
        for (int k : live) u[k].refs = 0;
        for (int k : order) {
            u[k].selected = c[k].plan;
            const auto e = u[k].selected;
            if (e.a >= s) ++u[e.a].refs;
            if (e.b >= s && e.b != e.a) ++u[e.b].refs;
        }
        live.swap(order);
    }
    Graph snapshot() const {
        Graph g;
        g.reserve(live.size());
        for (int k : live) {
            Pair e = u[k].selected;
            g.push_back({u[k].value,u[e.a].value,u[e.b].value,e.op});
        }
        return g;
    }
public:
    Cascade(const Puzzle& p, const Graph& g, Random& random, int width, int cap, CascadeStats& counts)
        : Catalog(p,g,random), victimCap(cap), stats(counts) {
        for (int i = s; i < n; ++i) {
            live.push_back(i);
            auto e = u[i].selected;
            ++u[e.a].refs;
            if (e.a != e.b) ++u[e.b].refs;
        }
        build(width);
        c.resize(u.size());
        keys.resize(u.size());
        for (size_t i = 0; i < u.size(); ++i) keys[i] = hash(u[i].value);
        for (int i : live) signature ^= keys[i];
    }
    Graph run(int steps, int slack, int margin) {
        if (live.size() <= targets.size()) return snapshot();
        array<uint64_t,1024> tabu{};
        tabu[signature&1023] = signature;
        int low = live.size(), bestPeak = p.regs + margin;
        Graph best = snapshot();
        int accepted = 0;
        for (int step = 0; step < steps && accepted < 60; ++step) {
            int size = rng(100) < 40 ? 1 : 1+rng(victimCap);
            if (!openCut(size,rng(5))) continue;
            int cap = low + ((step < steps*3/4 && !rng(4)) ? slack : 0);
            int budget = int(cuts.size()) + max(0,cap-int(live.size()));
            if (missed && int(lost.size()) > 38 && rng(8)) continue;
            while (missed && budget > 0) {
                int before = added.size();
                if (!grow(min(2,budget),!rng(5))) break;
                if (int(added.size()) <= before) break;
                budget -= int(added.size())-before;
            }
            if (missed) continue;
            ++stats.reached;
            todo.clear();
            for (int v : targets) mark(v);
            int sizeNow = todo.size();
            if (sizeNow > cap && sizeNow >= int(live.size())) continue;
            uint64_t key = 0;
            for (int k : todo) key ^= keys[k];
            if (sizeNow >= low && tabu[key&1023] == key) continue;
            materializeOrder();
            if (peak > p.regs + margin && sizeNow >= low) continue;
            ++accepted;
            ++stats.swaps;
            stats.joint += cuts.size()>1;
            stats.decreased += sizeNow<int(live.size());
            tabu[key&1023] = key;
            signature = key;
            adopt();
            if (sizeNow < low || (sizeNow == low && peak <= max(bestPeak,p.regs+2) &&
                                  (peak < bestPeak || !rng(3)))) {
                bestPeak = peak;
                low = sizeNow;
                best = snapshot();
            }
            if (low == int(targets.size())) break;
        }
        return best;
    }
};

inline Graph cascade(const Puzzle& p, Graph g, Random& rng, CascadeStats& stats,
                     int epochs, int steps, int width, int victims, int slack,
                     int margin, int anneal, int restart) {
    Graph best = g;
    if (!rescue(p,best,rng,anneal)) best.clear();
    Graph state = best.empty() ? g : best;
    int low = state.size(), stale = 0;
    for (int j = 0; j < epochs; ++j) {
        Cascade moves(p,state,rng,j%3 ? 0 : width,victims,stats);
        auto next = moves.run(steps,slack,margin);
        bool improving = best.empty() || next.size()<best.size();
        if (int(next.size()) < low) {
            low = next.size();
            ++stats.lower;
        }
        if (improving || !(j%5)) {
            Network net(p,next);
            auto order = net.topo();
            bool ok = OrderSearch(net,p.regs).arrange(order,rng,improving ? 14 : 3);
            if (!ok && improving && anneal && (!(stale%9) || j+1 == epochs))
                ok = Relocate(net,p.regs).run(order,rng,anneal);
            next = net.export_order(order);
            if (ok && improving) {
                ++stats.saved;
                best = next;
                stale = 0;
            }
        }
        state = std::move(next);
        if (!best.empty() && restart && ++stale >= restart) {
            state = best;
            stale = 0;
        }
    }
    return best;
}
} // namespace joint
