#pragma once
#include "arrange.hpp"

namespace joint {
// Search several replacements before committing a graph. An epoch freezes
// the available identities, not the chosen values or their reference counts.
struct WalkStats {
    int changed = 0, uphill = 0, downhill = 0, triple = 0, deleted = 0;
    int lower = 0, certified = 0, rescue_calls = 0, rescued = 0;
};

class Catalog {
protected:
    struct Pair {
        int a = -1, b = -1;
        char op = 0;
        bool operator==(Pair o) const { return a == o.a && b == o.b && op == o.op; }
    };
    struct Entry {
        I value;
        Pair selected;
        int refs = 0, loc = -1, stamp = 0;
        int begin = 0, count = 0;
        bool keep = false;
        explicit Entry(I x) : value(x) {}
    };
    struct Slot { I key = 0; int index = -1; Pair first; };
    vector<Slot> table;
    vector<Entry> u;
    vector<int> targets;
    vector<Pair> all;
    const Puzzle& p;
    Random& rng;
    int s, n;
    size_t mask;
    struct Proposal { int v; Pair e; };
    vector<Proposal> raw;

    Slot& slot(I v) {
        uint64_t h = v * 0x9e3779b97f4a7c15ULL;
        size_t j = (h ^ (h >> 32)) & mask;
        while (table[j].key && table[j].key != v) j = (j+1)&mask;
        return table[j];
    }
    void recipe(int v, Pair edge) {
        if (v < s || edge.a == v || edge.b == v) return;
        if ((edge.op == '+' || edge.op == '*') && edge.a > edge.b) swap(edge.a, edge.b);
        raw.push_back({v,edge});
        ++u[v].count;
    }
    void relate(int v, Pair e) {
        int a = e.a, b = e.b;
        recipe(v, e);
        switch (e.op) {
            case '+': recipe(a, {v,b,'-'}); if (a != b) recipe(b, {v,a,'-'}); break;
            case '-': recipe(a, {v,b,'+'}); recipe(b, {a,v,'-'}); break;
            case '*': recipe(a, {v,b,'/'}); if (a != b) recipe(b, {v,a,'/'}); break;
            case '/': recipe(a, {v,b,'*'}); recipe(b, {a,v,'/'}); break;
        }
    }
    int materialize(Slot& bucket) {
        if (bucket.index < 0) {
            bucket.index = u.size();
            u.emplace_back(bucket.key);
            relate(bucket.index,bucket.first);
        }
        return bucket.index;
    }
    void offer(I v, Pair edge) {
        if (u[edge.a].value == v || u[edge.b].value == v) return;
        auto& z = slot(v);
        if (!z.key) {
            z.key = v;
            z.first = edge;
        } else if (z.index >= 0 && z.index < n) {
            recipe(z.index, edge);
        } else {
            relate(materialize(z),edge);
        }
    }

    // Two new helpers can occur side by side ((a+b)*(c-d)), or one can
    // feed the other. The same equality yields all three orientations.
    void cross(Slot& h, int v) {
        if (!h.key || (h.index >= 0 && h.index < n)) return;
        I x = h.key, y = u[v].value;
        auto hit = [&](I z, char op, bool reverse) {
            if (z == x || z == y || z < 1) return;
            auto& j = slot(z);
            if (!j.key || (j.index >= 0 && j.index < n)) return;
            int a = materialize(h);
            int b = materialize(j);
            relate(b, {reverse ? v : a, reverse ? a : v, op});
        };
        if (x <= p.limit-y) hit(x+y,'+',false);
        hit(abs(x-y),'-',x<y);
        if (Wide(x)*y <= p.limit) hit(x*y,'*',false);
        if (!(x%y)) hit(x/y,'/',false);
        if (!(y%x)) hit(y/x,'/',true);
    }
    void enrich(int width) {
        if (width <= 0) return;
        // Each sample addresses one of the actual value pairs. Concentrate
        // a fraction on roots with a private 2-step path to give up.
        for (int i = 0; i < width*n; ++i) {
            Slot& x = table[rng(table.size())];
            if (!x.key || (x.index >= 0 && x.index < n)) continue;
            for (int j = s; j < n; ++j) cross(x,j);
        }
        if (width >= 8) {
            vector<int> focus;
            for (int v = s; v < n; ++v) {
                auto e = u[v].selected;
                int k = 0;
                for (int a : {e.a,e.b}) if (a >= s && !u[a].keep && u[a].refs == 1) {
                    ++k;
                    auto f = u[a].selected;
                    k += (u[f.a].refs == 1 && !u[f.a].keep) || (u[f.b].refs == 1 && !u[f.b].keep);
                }
                if (k >= 2) focus.push_back(v);
            }
            rng.shuffle(focus);
            for (int j = 0; j < min(int(focus.size()),width/8); ++j)
                for (auto& z : table) cross(z, focus[j]);
        }
    }
    void build(int width) {
        for (int i = 0; i < n; ++i) for (int j = 0; j <= i; ++j) {
            int a = i, b = j;
            if (u[a].value < u[b].value) swap(a,b);
            I x = u[a].value, y = u[b].value;
            if (x <= p.limit-y) offer(x+y,{a,b,'+'});
            if (x != y) offer(x-y,{a,b,'-'});
            if (Wide(x)*y <= p.limit) offer(x*y,{a,b,'*'});
            if (!(x%y)) offer(x/y,{a,b,'/'});
        }
        for (int i = s; i < n; ++i) {
            auto repeat = [&](I t, char op) {
                Slot& z = slot(t);
                if (!z.key || (z.index >= 0 && z.index < n)) return;
                int a = materialize(z);
                recipe(i,{a,a,op});
            };
            I x = u[i].value;
            if (!(x&1)) repeat(x/2,'+');
            I root = I(sqrt(double(x))+.5);
            if (root*root == x) repeat(root,'*');
        }
        enrich(width);
        // Store alternatives contiguously and randomize once per epoch.
        int start = 0;
        for (auto& node : u) {
            node.begin = start;
            start += node.count;
            node.count = 0;
        }
        all.resize(raw.size());
        rng.shuffle(raw);
        for (auto prop : raw) {
            auto& node = u[prop.v];
            all[node.begin + node.count++] = prop.e;
        }
    }
    Catalog(const Puzzle& problem, const Graph& g, Random& random)
        : p(problem), rng(random), s(p.starts.size()), n(s + g.size()) {
        size_t size = 16;
        while (size < 3ULL*n*(n+1)) size *= 2;
        mask = size-1;
        table.resize(size);
        auto insert = [&](I x, Pair e, bool fixed) {
            auto& z = slot(x);
            if (z.key) throw logic_error("duplicate node");
            z.key = x;
            z.index = u.size();
            u.emplace_back(x);
            u.back().keep = fixed;
            u.back().refs = fixed;
            u.back().selected = e;
        };
        for (I a : p.starts) insert(a,{},true);
        for (auto e : g) {
            int a = slot(e.a).index, b = slot(e.b).index;
            if (a < 0 || b < 0) throw logic_error("order");
            if ((e.op == '+' || e.op == '*') && a > b) swap(a,b);
            insert(e.v,{a,b,e.op},false);
        }
        for (I v : p.targets) {
            int i = slot(v).index;
            if (i < 0) throw logic_error("missing target");
            if (!u[i].keep) {
                u[i].keep = true;
                targets.push_back(i);
            }
        }
    }
};

class Walk : public Catalog {
    WalkStats& stats;
    vector<int> live, rem, order, scratch;
    uint64_t signature = 0;
    int clock = 0;
    // Only changed sets are tabu. Alternative recipes with the same outputs
    // matter because they make different subgraphs private.
    array<uint64_t,1024> tabu{};
    static uint64_t key(I x) {
        uint64_t v = x * 0xd6e8feb86659fd93ULL;
        return (v ^ (v>>29)) * 0x94d049bb133111ebULL;
    }
    void retain(int k) {
        auto& x = u[k];
        if (x.refs++) return;
        signature ^= key(x.value);
        x.loc = live.size();
        live.push_back(k);
        retain(x.selected.a);
        if (x.selected.b != x.selected.a) retain(x.selected.b);
    }
    void release(int k) {
        auto& x = u[k];
        if (--x.refs) return;
        signature ^= key(x.value);
        live[x.loc] = live.back();
        u[live.back()].loc = x.loc;
        live.pop_back();
        release(x.selected.a);
        if (x.selected.b != x.selected.a) release(x.selected.b);
    }
    void assign(int k, Pair e) {
        Pair old = u[k].selected;
        retain(e.a);
        if (e.b != e.a) retain(e.b);
        u[k].selected = e;
        release(old.a);
        if (old.b != old.a) release(old.b);
    }
    bool clean(int k, int forbidden) {
        if (k == forbidden) return false;
        auto& x = u[k];
        if (k < s || x.stamp == clock) return true;
        if (!clean(x.selected.a,forbidden) || !clean(x.selected.b,forbidden)) return false;
        x.stamp = clock;
        return true;
    }
    bool available(int a) const { return u[a].refs > 0; }
    bool exclusive(int k) const { return u[k].refs == 1 && !u[k].keep; }
    bool alone(int k) const {
        auto e = u[k].selected;
        return exclusive(e.a) || exclusive(e.b);
    }
    // Reconstruct an inactive operand from one or two fresh instructions.
    // Its frontier must already be live and independent of the root.
    bool attach(int k, int root, bool deep, bool& used3) {
        auto& node = u[k];
        int count = node.count;
        if (!count) return false;
        int i = rng(count);
        for (int t = 0; t < min(count,10); ++t) {
            if (i == count) i = 0;
            Pair e = all[node.begin + i++];
            if (!available(e.a) || !available(e.b)) {
                if (!deep || (!available(e.a) && !available(e.b))) continue;
                int missing = available(e.a) ? e.b : e.a;
                if (missing == k || !attach(missing,root,false,used3)) continue;
                used3 = true;
            }
            if (!clean(e.a,root) || !clean(e.b,root)) continue;
            node.selected = e;
            return true;
        }
        return false;
    }

    // A move either reroutes a single result, or exchanges a paid private
    // path for a newly reachable one. Full recursive cost decides acceptance.
    bool edit(int v, int cap, bool can_pay, bool allow_three) {
        Pair old = u[v].selected;
        int count = u[v].count;
        if (!count) return false;
        int start = rng(count);
        bool left = exclusive(old.a), right = exclusive(old.b);
        int before = live.size();
        uint64_t prior = signature;
        ++clock;
        for (int t = 0; t < min(count,18); ++t) {
            if (start == count) start = 0;
            Pair e = all[u[v].begin + start++];
            if (e == old) continue;
            bool pa = !available(e.a), pb = e.a != e.b && !available(e.b);
            bool third = false;
            if (pa || pb) {
                if (!can_pay && ((!left || e.a == old.a || e.b == old.a) &&
                                 (!right || e.a == old.b || e.b == old.b))) continue;
                if (pa && pb) {
                    if (!allow_three || !attach(e.a,v,false,third) || !attach(e.b,v,false,third)) continue;
                    third = true;
                } else {
                    int a = pa ? e.a : e.b, b = pa ? e.b : e.a;
                    if (a != b && !clean(b,v)) continue;
                    if (!attach(a,v,allow_three,third)) continue;
                }
            } else if (!clean(e.a,v) || !clean(e.b,v)) continue;
            assign(v,e);
            int change = int(live.size()) - before;
            auto& cell = tabu[signature & (tabu.size()-1)];
            if ((change > 0 && (!can_pay || int(live.size()) > cap)) ||
                (signature != prior && change >= 0 && cell == signature)) {
                assign(v,old);
                continue;
            }
            if (prior != signature) {
                cell = signature;
                ++stats.changed;
            }
            stats.uphill += change > 0;
            stats.downhill += change < 0;
            stats.triple += third;
            return true;
        }
        return false;
    }
    // Greedily try every strict bypass. Scan the private boundary and not
    // just the large targets. Rewiring may create a new private boundary.
    void contract() {
        scratch = live;
        rng.shuffle(scratch);
        for (int v : scratch) if (available(v) && alone(v)) {
            Pair old = u[v].selected;
            int j = u[v].begin;
            ++clock;
            for (int i = 0; i < u[v].count; ++i) {
                Pair e = all[j+i];
                if (!available(e.a) || !available(e.b) || e == old) continue;
                if ((!exclusive(old.a) || e.a == old.a || e.b == old.a) &&
                    (!exclusive(old.b) || e.a == old.b || e.b == old.b)) continue;
                if (!clean(e.a,v) || !clean(e.b,v)) continue;
                assign(v,e);
                ++stats.deleted;
                break;
            }
        }
    }
    void visit(int k) {
        if (k < s || u[k].stamp == clock) return;
        u[k].stamp = clock;
        visit(u[k].selected.a);
        visit(u[k].selected.b);
        order.push_back(k);
    }
    int pressure() {
        ++clock;
        order.clear();
        for (int j = s; j < n; ++j) if (available(j)) visit(j);
        int used = 0, peak = 0;
        for (int j = 0; j < s; ++j) used += (rem[j] = u[j].refs-1) > 0;
        for (int j : order) rem[j] = u[j].refs-u[j].keep;
        for (int j : order) {
            auto e = u[j].selected;
            used -= --rem[e.a] == 0;
            if (e.b != e.a) used -= --rem[e.b] == 0;
            peak = max(peak, used+1);
            used += rem[j] > 0;
        }
        return peak;
    }
    Graph snapshot() const {
        Graph g;
        g.reserve(order.size());
        for (int k : order) {
            Pair e = u[k].selected;
            g.push_back({u[k].value, u[e.a].value, u[e.b].value,e.op});
        }
        return g;
    }
public:
    Walk(const Puzzle& p, const Graph& g, Random& rng, int extra, WalkStats& log)
        : Catalog(p,g,rng), stats(log) {
        for (int k : targets) retain(k);
        build(extra);
        rem.resize(u.size());
        tabu[signature & (tabu.size()-1)] = signature;
    }
    Graph run(int steps, int slack, int margin) {
        int low = live.size(), peak = pressure();
        Graph best = snapshot();
        if (live.size() == targets.size()) return best;
        for (int j = 0; j < steps; ++j) {
            int phase = j%192;
            bool prune = phase == 0 || phase == 111 || j+1 == steps;
            if (prune) contract();
            int x = live[rng(live.size())];
            if (rng(3) && !alone(x)) x = live[rng(live.size())];
            int cap = low+slack;
            bool pay = int(live.size()) < cap && phase < 94 && rng(100) < 13;
            if (!edit(x,cap,pay,true) && !prune) continue;
            int m = live.size();
            if (m > low || (m == low && !prune && rng(8))) continue;
            int pk = pressure();
            if (pk > p.regs+margin) continue;
            if (m < low || pk < peak || (pk <= max(peak,p.regs+1) && !rng(2))) {
                low = m;
                peak = pk;
                best = snapshot();
            }
        }
        return best;
    }
};

// Do not reject smaller high-pressure graphs immediately. Retain a separate
// feasible incumbent and try to schedule neutral variants of the smaller DAG.
inline Graph walk(const Puzzle& p, Graph seed, Random& rng, WalkStats& stats,
                  int epochs, int steps, int slack, int width, int margin,
                  int anneal, int restart) {
    Graph best = seed;
    if (!rescue(p,best,rng,anneal)) best.clear();
    Graph state = best.empty() ? seed : best;
    int stale = 0, unscheduled = 0;
    int low = state.size();
    for (int j = 0; j < epochs; ++j) {
        int extra = (width && !(j%4)) ? width : 0;
        Walk graph(p,state,rng,extra,stats);
        Graph next = graph.run(steps,slack,margin);
        bool improved = best.empty() || next.size() < best.size();
        if (int(next.size()) < low) {
            ++stats.lower;
            low = next.size();
        }
        if (improved || !(j%6)) {
            Network net(p,next);
            auto order = net.topo();
            int depth = improved ? 12 : 2;
            bool ok = OrderSearch(net,p.regs).arrange(order,rng,depth);
            if (!ok && improved && anneal && (!(unscheduled%12) || j+1 == epochs)) {
                ++stats.rescue_calls;
                ok = Relocate(net,p.regs).run(order,rng,anneal);
                stats.rescued += ok;
            }
            next = net.export_order(order);
            if (ok && improved) {
                best = next;
                ++stats.certified;
                stale = 0;
                unscheduled = 0;
            } else if (!ok && improved) ++unscheduled;
        }
        state = std::move(next);
        if (!best.empty() && ((restart && ++stale >= restart) || unscheduled > 55)) {
            state = best;
            stale = unscheduled = 0;
        }
    }
    return best;
}
} // namespace joint
