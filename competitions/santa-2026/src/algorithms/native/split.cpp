// Inverse synthesis with a charged multiplier and residual dictionary.
#include "shelf.hpp"
#include "arrange.hpp"
using namespace joint;

struct Cone {
    int root;
    vector<int> lost;
    vector<I> anchors;
    Cone(const Network& g, int x) : root(x) {
        vector<int> uses(g.n);
        vector<bool> blocked(g.n);
        for (int j = 0; j < g.n; ++j) uses[j] = g.v[j].users + g.v[j].target;
        lost.push_back(x);
        for (size_t k = 0; k < lost.size(); ++k) {
            auto z = g.v[lost[k]];
            blocked[lost[k]] = true;
            if (z.a >= g.s && !--uses[z.a]) lost.push_back(z.a);
            if (z.a != z.b && z.b >= g.s && !--uses[z.b]) lost.push_back(z.b);
        }
        for (int i = 0; i < g.n; ++i) {
            auto v = g.v[i];
            if (i >= g.s && (blocked[v.a] || blocked[v.b])) blocked[i] = true;
            if (!blocked[i]) anchors.push_back(v.value);
        }
    }
};

class SplitSearch {
    const Shelf& a;
    int bound, width, mode;
    I target;
    // Paths are tails: the first still missing value is paid by a new prefix.
    struct Tail {
        I v;
        Graph g;
        double rank;
    };
    vector<vector<Tail>> tails;
    vector<int> sorted;
    int keep;
    void offer(Graph g) {
        Graph out;
        for (auto e : g) {
            if (e.v == e.a || e.v == e.b || e.a == target || e.b == target) return;
            bool paid = false;
            for (auto before : out) if (before.v == e.v) paid = true;
            if (!paid) out.push_back(e);
        }
        int size = out.size();
        if (!size || out.back().v != target || size > bound) return;
        if (size < bound) {
            plans.clear();
            bound = size;
        }
        if (int(plans.size()) >= keep) return;
        for (auto& known : plans) {
            bool same = true;
            for (int i = 0; i < size; ++i) {
                if (out[i].v != known[i].v) { same = false; break; }
            }
            if (same) return;
        }
        plans.push_back(std::move(out));
    }

    void finish(I x, Graph& g, bool deep = false) {
        int depth = g.size();
        if (depth > bound) return;
        Graph prefix;
        int id = a.find(x);
        if (id >= 0) {
            if (depth + a.cost(id) > bound) return;
            a.amend(prefix, id);
        } else {
            if (depth + 2 > bound) return;
            if (!a.two(x, prefix)) {
                if (depth + 3 > bound) return;
                if (deep) {
                    if (!a.three(x, prefix)) return;
                } else {
                    double rank = log2(double(x));
                    for (int i = 0; i < a.n; ++i) {
                        I k = a.d[i].v;
                        if (k > 1 && x > k && !(x % k))
                            rank = min(rank, log2(double(x/k)) + 4.5);
                    }
                    tails[depth].push_back({x, g, rank});
                    return;
                }
            }
        }
        prefix.insert(prefix.end(), g.begin(), g.end());
        offer(std::move(prefix));
    }

    void expand(I t, const Graph& tail, bool root) {
        int depth = tail.size();
        int cap = bound - depth;
        if (cap < 3) return;
        if (root) {
            Graph g;
            if (a.three(t, g)) offer(g);
            if (bound <= 3) return;
        }
        auto append = [&](Graph& g) { g.insert(g.end(), tail.begin(), tail.end()); };
        int count = root ? int(a.d.size()) : a.n;
        for (int i = 0; i < count; ++i) {
            I m = a.d[i].v;
            int mc = a.cost(i);
            cap = bound - depth;
            if (m <= 1 || m >= t || 1 + mc >= cap) continue;
            auto split = [&](I q, I r, char op) {
                int price = mc + 1 + int(r > 0);
                if (q <= 1 || price > cap || Wide(q)*m > a.limit) return;
                I y = m*q;
                int ir = r ? a.find(r) : 0, iq = a.find(q);
                int cr = ir == i ? 0 : a.cost(ir), cq = iq == i ? 0 : a.cost(iq);
                if (price + cr + cq > cap) return;
                if (ir < 0 && iq < 0) {
                    if (!root || !(mode & 1)) return;
                    Graph g;
                    if (!a.two(r,g) || !a.two(q,g)) return;
                    a.amend(g,i);
                    g.push_back({y,m,q,'*'});
                    g.push_back({t,y,r,op});
                    append(g);
                    offer(std::move(g));
                } else {
                    Graph g;
                    a.amend(g, i);
                    if (ir >= 0 && ir != i) a.amend(g, ir);
                    if (iq >= 0 && iq != i) a.amend(g, iq);
                    g.push_back({y, m, q, '*'});
                    if (r) g.push_back({t, y, r, op});
                    append(g);
                    if (iq < 0 || ir < 0) finish(iq < 0 ? q : r, g);
                    else offer(std::move(g));
                }
            };
            I q = t/m, r = t-q*m;
            split(q, r, '+');
            if (r) split(q+1, m-r, '-');
            if (i >= a.n) continue;
            // Non-centred residues: enumerate existing offsets, and the
            // nearest one-instruction quotients on both sides.
            for (int j = 0; j < a.n; ++j) {
                I z = a.d[j].v;
                if (z > m && z < t && !((t-z)%m)) split((t-z)/m, z, '+');
                if (z > m && z <= a.limit-t && !((t+z)%m)) split((t+z)/m, z, '-');
            }
            if (!sorted.empty() && root) {
                auto it = lower_bound(sorted.begin(), sorted.end(), q,
                                      [&](int j, I x) { return a.d[j].v < x; });
                int mid = it - sorted.begin();
                for (int j = max(0, mid-8); j < min(int(sorted.size()), mid+9); ++j) {
                    I u = a.d[sorted[j]].v;
                    if (u == q || u == q+1 || Wide(m)*u > a.limit) continue;
                    split(u, abs(u*m-t), u*m>t ? '-' : '+');
                }
            }
        }
        // An anchored plus/minus move before solving another smaller cone.
        for (int j = 0; j < a.n; ++j) {
            a.inverse(t, a.d[j].v, [&](I x, Step e) {
                if (x != target && (x < t || (mode & 2))) {
                    Graph g = {e};
                    append(g);
                    finish(x, g);
                }
                return false;
            });
        }
    }

    // Search v = a*b +/- c for unrestricted b,c in the one-step shelf.
    // Also test a paid product after a free offset. Cost up to 4.
    void four(I v, const Graph& tail) {
        if (tail.size()+4 > size_t(bound)) return;
        for (int i = 0; i < a.n; ++i) {
            I m = a.d[i].v;
            if (m < 2) continue;
            for (int j = a.n; j < int(a.d.size()); ++j) {
                I b = a.d[j].v;
                if (Wide(m)*b > a.limit) continue;
                I y = m*b;
                auto hit = [&](I r, char op, bool rev) {
                    int l = a.find(r);
                    if (l < 0) return;
                    Graph g = {a.d[j]};
                    if (l != j) a.amend(g,l);
                    g.push_back({y,m,b,'*'});
                    g.push_back({v,rev ? r : y,rev ? y : r,op});
                    g.insert(g.end(),tail.begin(),tail.end());
                    offer(std::move(g));
                };
                if (y != v) hit(abs(v-y), y < v ? '+' : '-', false);
                if (v <= a.limit-y) hit(y+v, '-', true);
            }
        }
    }

public:
    vector<Graph> plans;
    SplitSearch(const Shelf& shelf, I v, int budget, int w, int m)
        : a(shelf), bound(budget), width(w), mode(m), target(v), tails(bound+1), keep(16) {
        if (bound >= 4 && (mode & 4)) {
            sorted.resize(a.d.size());
            iota(sorted.begin(), sorted.end(), 0);
            sort(sorted.begin(), sorted.end(), [&](int x, int y) {return a.d[x].v < a.d[y].v;});
        }
        if (bound < 3) {
            Graph g;
            if (a.two(v,g)) offer(g);
            return;
        }
        expand(v, {}, true);
        for (int j = 1; j + 3 <= bound; ++j) {
            auto& layer = tails[j];
            sort(layer.begin(), layer.end(), [](const Tail& a, const Tail& b) {
                return tie(a.rank, a.v) < tie(b.rank, b.v);
            });
            unordered_set<I> visited;
            int trials = 0;
            for (auto& z : layer) {
                if (j+3 > bound || trials >= width) break;
                if (!visited.insert(z.v).second) continue;
                ++trials;
                finish(z.v, z.g, true);
                if (j+4 <= bound) expand(z.v, z.g, false);
            }
        }
        if ((mode & 8) && bound >= 4 && plans.empty()) four(v,{});
    }
};

int main(int argc, char** argv) try {
    if (argc != 7) throw invalid_argument("seed regs passes width mode cuts");
    Random rng(stoull(argv[1]));
    Puzzle p(stoi(argv[2]));
    int passes = stoi(argv[3]), width = stoi(argv[4]), mode = stoi(argv[5]), cuts = stoi(argv[6]);
    Graph g = patch(p, p.input, {});
    if (g.empty() && !p.input.empty()) throw invalid_argument("invalid seed");
    int tested = 0, proposed = 0, accepted = 0, unscheduled = 0;
    bool feasible = g.empty() || ((mode & 16) ? rescue(p,g,rng,32000) : schedule(p,g,rng,64));
    for (int pass = 0; pass < passes; ++pass) {
        Network net(p,g);
        vector<pair<int,I>> queue;
        for (int x = net.s; x < net.n; ++x) {
            int n = Cone(net,x).lost.size();
            if (n >= 3) queue.emplace_back(-n,net.v[x].value);
        }
        rng.shuffle(queue);
        stable_sort(queue.begin(), queue.end(), [](auto a, auto b) {return a.first < b.first;});
        int start = accepted, attempted = 0;
        for (auto [_,v] : queue) {
            if (cuts && attempted >= cuts) break;
            if (!net.id.count(v)) continue;
            Cone cut(net,net.id.at(v));
            int budget = int(cut.lost.size())-1;
            if (budget < 2) continue;
            ++tested;
            ++attempted;
            rng.shuffle(cut.anchors);
            Shelf shelf(cut.anchors, p.limit);
            SplitSearch search(shelf, v, budget, width, mode);
            if (search.plans.empty()) continue;
            ++proposed;
            for (const auto& plan : search.plans) {
                Graph next = patch(p,g,plan);
                if (next.empty() || next.size() >= g.size()) continue;
                if (!((mode & 16) ? rescue(p,next,rng,16000) : schedule(p,next,rng,48))) { ++unscheduled; continue; }
                g = std::move(next);
                net = Network(p,g);
                feasible = true;
                ++accepted;
                break;
            }
        }
        if (accepted == start) break;
    }
    p.write(feasible ? g : Graph{});
    cerr << "{\"tested\":" << tested << ",\"proposed\":" << proposed
         << ",\"accepted\":" << accepted << ",\"unscheduled\":" << unscheduled << "}\n";
} catch (const exception& e) {
    cerr << e.what() << '\n';
    return 1;
}
