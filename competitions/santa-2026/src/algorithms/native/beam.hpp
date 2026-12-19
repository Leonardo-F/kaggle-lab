#pragma once
#include "shelf.hpp"

namespace joint {
// Solve a single still-missing integer from the current paid dictionary.
// A queue entry represents one unknown operand and a suffix. Both the
// quotient and the remainder can be the next unresolved integer.
class InverseBeam {
    friend class Refine;
    struct Pending {
        I value;
        double estimate;
        Graph suffix;
    };
    const Shelf& a;
    const vector<double>& penalties;
    Random& rng;
    int width, policy;
    double slope, offset, noise;
    Graph winner;
    double best = 1e6;
    I target;
    vector<Pending> beam;
    vector<I> visited;
    double worst = 1e6;

    double price(const Graph& g) const {
        double value = g.size();
        vector<int> busy;
        for (auto e : g) for (I x : {e.a, e.b}) {
            int i = a.find(x);
            if (i < 0 || i >= a.n || !penalties[i]) continue;
            if (find(busy.begin(), busy.end(), i) == busy.end()) {
                busy.push_back(i);
                value += penalties[i];
            }
        }
        return value;
    }
    void consider(const Graph& prefix, const Graph& suffix) {
        Graph g;
        auto write = [&](const Graph& path) {
            for (auto e : path) {
                if (!g.empty() && g.back().v == target) break;
                int i = a.find(e.v);
                if (i >= 0 && i < a.n) continue;
                if (none_of(g.begin(),g.end(),[&](auto f) {return e.v == f.v;})) g.push_back(e);
            }
        };
        write(prefix);
        write(suffix);
        if (g.empty() || g.back().v != target || g.size() > best) return;
        double score = price(g) + rng.unit() * noise;
        if (score < best) {
            best = score;
            winner = std::move(g);
        }
    }
    void enqueue(I v, Graph g, const Graph& suffix) {
        if (v >= target || v <= 1 || g.size()+suffix.size()+2 > best) return;
        double rank = double(g.size()+suffix.size()) + max(2., slope*log2(double(v)) + offset);
        if (rank > worst) return;
        if (find(visited.begin(),visited.end(),v) != visited.end()) return;
        g.insert(g.end(),suffix.begin(),suffix.end());
        rank += .82 * (price(g)-g.size()) + noise * rng.unit();
        if (rank > worst) return;
        auto old = find_if(beam.begin(),beam.end(),[&](const Pending& z){return z.value == v;});
        if (old != beam.end()) {
            if (old->estimate <= rank) return;
            beam.erase(old);
        }
        auto it = lower_bound(beam.begin(),beam.end(),rank,
                              [](const Pending& x, double y){return x.estimate < y;});
        beam.insert(it, {v,rank,std::move(g)});
        if (int(beam.size()) > width) beam.pop_back();
        if (int(beam.size()) == width) worst = beam.back().estimate;
    }
    // Try a charged multiplier m and either sign of the residue. When the
    // product is already available, a shorter direct join also exists.
    void split(I v, int i, I q, I r, char op, const Graph& tail, bool deep) {
        I m = a.d[i].v;
        int d = int(tail.size()) + a.cost(i) + 1 + int(r != 0);
        if (q < 2 || d > best || Wide(q)*m > a.limit) return;
        int iq = a.find(q), ir = r ? a.find(r) : 0;
        if (iq < 0 && ir < 0 && (!deep || i >= a.n || d+4 > best)) return;
        if (d + (iq == i ? 0 : a.cost(iq)) +
            (ir == i || ir == iq ? 0 : a.cost(ir)) > best) return;
        Graph g;
        if (iq < 0 && ir < 0) {
            if (!a.two(r,g)) return;
            ir = 0;
        }
        a.amend(g,i);
        if (iq != i) a.amend(g,iq);
        if (r && ir != i && ir != iq) a.amend(g,ir);
        g.push_back({m*q,m,q,'*'});
        if (r) g.push_back({v, m*q, r, op});
        if (iq >= 0 && ir >= 0) consider(g,tail);
        else enqueue(iq < 0 ? q : r, std::move(g), tail);
    }

    // Complete a promising partial chain even if the global beam is full.
    // A reducing radix is always available while 1 and 2 remain in A.
    bool complete(I x, Graph& out, int depth = 0) {
        if (a.two(x,out)) return true;
        if (depth > 60) return false;
        if (x <= (I(1)<<min(29,8+3*int(log2(a.n)))) && a.three(x,out)) return true;
        double least = 1e5;
        I quotient = 0, remainder = 0, m = 0;
        int which = -1, ir = -1;
        char op = '+';
        for (int i = 0; i < int(a.d.size()); ++i) {
            I v = a.d[i].v;
            if (v <= 1 || v >= x) continue;
            auto test = [&](I q, I r, char sign) {
                if (q < 2 || Wide(q)*v > a.limit) return;
                int id = r ? a.find(r) : 0;
                if (id < 0) return;
                int iq = a.find(q);
                double estimate = iq >= 0 ? a.cost(iq) : max(2., .205*log2(double(q))+offset);
                double score = a.cost(i) + (r ? 1 + a.cost(id) : 0) + estimate + .004*log2(double(q));
                if (score < least) {
                    least = score;
                    quotient = q; remainder = r; m = v;
                    which = i; ir = id; op = sign;
                }
            };
            I q = x/v, r = x%v;
            test(q,r,'+');
            if (r) test(q+1,v-r,'-');
        }
        if (!quotient || !complete(quotient,out,depth+1)) return false;
        a.amend(out,which);
        if (remainder) a.amend(out,ir);
        out.push_back({m*quotient,m,quotient,'*'});
        if (remainder) out.push_back({x,m*quotient,remainder,op});
        return true;
    }
    void expand(I x, const Graph& tail, int turn) {
        int depth = tail.size();
        if (depth+2 > best) return;
        int wide = turn == 0 ? 1 : 0;
        auto anchored = [&](int i) {
            I m = a.d[i].v;
            a.inverse(x,m,[&](I v, Step e) {
                int j = a.find(v);
                if (j >= 0) {
                    Graph g;
                    a.amend(g,i);
                    if (i != j) a.amend(g,j);
                    g.push_back(e);
                    consider(g,tail);
                } else if ((e.op == '*' || v < x/3) && depth + a.cost(i) + 3 <= best) {
                    Graph g;
                    a.amend(g,i);
                    g.push_back(e);
                    enqueue(v,std::move(g),tail);
                }
                return false;
            });
        };
        for (int i = 0; i < a.n; ++i) anchored(i);
        if (depth+3 > best) return;
        if ((wide && x < 1'000'000'000'000LL) ||
            (turn < max(3,width/4) && x < (I(1)<<min(34,10+3*int(log2(a.n)))))) {
            Graph g;
            if (a.three(x,g)) {
                consider(g,tail);
                if (depth+4 > best) return;
            }
        }
        int total = a.d.size();
        auto centered = [&](int i) {
            I m = a.d[i].v;
            if (m == 1 || m >= x) return;
            I q = x/m, r = x-q*m;
            split(x,i,q,r,'+',tail,wide && (policy & 1));
            if (r) split(x,i,q+1,m-r,'-',tail,wide && (policy & 1));
        };
        for (int i = 0; i < a.n; ++i) centered(i);
        if (depth+4 > best) return;
        if (wide || total < 1000) {
            for (int i = a.n; i < total; ++i) centered(i);
        } else {
            int draw = min(320,total-a.n);
            for (int i = 0; i < draw; ++i) centered(a.n+rng(total-a.n));
        }
        if (wide && (policy&2)) {
            // Offset need not be canonical. Probe a short list of actual
            // quotients and all zero-price single offsets.
            for (int i = 0; i < a.n; ++i) {
                I m = a.d[i].v;
                if (m < 2) continue;
                for (int j = 0; j < a.n; ++j) {
                    I z = a.d[j].v;
                    if (z >= m && z < x && !((x-z)%m)) split(x,i,(x-z)/m,z,'+',tail,false);
                    if (z >= m && z <= a.limit-x && !((x+z)%m)) split(x,i,(x+z)/m,z,'-',tail,false);
                }
            }
        }
    }
public:
    InverseBeam(const Shelf& dic, const vector<double>& charge, Random& random,
                int w, int mode, double weight, double temp)
        : a(dic), penalties(charge), rng(random), width(w), policy(mode),
          slope(weight), offset(1.5-.32*log2(a.n)), noise(temp) {}
    Graph solve(I x) {
        target = x;
        int hit = a.find(x);
        if (hit >= 0) {
            Graph g;
            a.amend(g,hit);
            return g;
        }
        winner.clear();
        beam.clear();
        visited.clear();
        best = worst = 1e6;
        Graph initial;
        if (complete(target,initial)) consider(initial,{});
        expand(target, {}, 0);
        for (int step = 1; step <= width && !beam.empty(); ++step) {
            Pending current = std::move(beam.front());
            beam.erase(beam.begin());
            worst = 1e6;
            if (current.estimate > best + 1.1) break;
            visited.push_back(current.value);
            expand(current.value,current.suffix,step);
            if (step <= 3 || winner.empty()) {
                Graph rest;
                if (complete(current.value,rest)) consider(rest,current.suffix);
            }
        }
        return winner;
    }
};

class Builder {
    friend class Orchard;
    const Puzzle& p;
    Random& rng;
    int width, variant, window, shortlist;
    double slope, pressure, noise;
    Graph g;
    vector<I> pool;
    unordered_map<I,int> last;
    bool contains(I v) const { return last.find(v) != last.end(); }
    void append(Step e) {
        if (contains(e.v)) return;
        if (!contains(e.a) || !contains(e.b) || !p.valid(e)) throw logic_error("dependency");
        g.push_back(e);
        last[e.v] = last[e.a] = last[e.b] = g.size();
        pool.push_back(e.v);
    }
    void binary(I v) {
        if (contains(v)) return;
        if (v == 1) return append({1,p.starts[0],p.starts[0],'/'});
        if (v&1) {
            binary(v-1);
            binary(1);
            append({v,v-1,1,'+'});
        } else {
            binary(v/2);
            append({v,v/2,v/2,'+'});
        }
    }
    void basis() {
        binary(1);
        if (p.limit >= 2) binary(2);
        int mode = variant % 6;
        if (mode == 1 || mode == 2) {
            for (I i = 3; i <= min<I>(p.limit,mode == 1 ? 16 : 8); ++i) binary(i);
        }
        if (mode != 5) {
            for (I i : {4,8,16,64,256,4096,65536}) {
                if (i > p.limit || contains(i)) continue;
                if (i == 64) append({i,8,8,'*'});
                else if (i == 256) append({i,16,16,'*'});
                else if (i == 4096) append({i,64,64,'*'});
                else if (i == 65536) append({i,256,256,'*'});
                else binary(i);
            }
        }
        if (mode == 3 || mode == 4) {
            for (int j = 0; j < 7; ++j) {
                I a = pool[rng(pool.size())], b = pool[rng(pool.size())];
                if (a < b) swap(a,b);
                if (a > b && rng(2)) append({a-b,a,b,'-'});
                else if (Wide(a)*b <= min<I>(p.limit,10000000)) append({a*b,a,b,'*'});
                else if (a+b <= p.limit) append({a+b,a,b,'+'});
            }
        }
    }

    double readiness(const Shelf& dic, I t) {
        int id = dic.find(t);
        if (id >= 0) return dic.cost(id);
        auto est = [&](I x) {
            int i = dic.find(x);
            return i < 0 ? max(2., slope*log2(double(x))-.45) : double(dic.cost(i));
        };
        double best = max(2., slope*log2(double(t))-.15);
        for (int j = 0; j < dic.n; ++j) {
            I m = dic.d[j].v;
            if (m == t) continue;
            if (m >= t/2 && m < 2*t) best = min(best, 1 + est(abs(t-m)));
            if (m < 2 || m >= t) continue;
            I q = t/m, r = t%m;
            best = min(best,1+est(q)+(r ? 1+est(r) : 0));
            if (r && t <= p.limit-(m-r)) best = min(best,2+est(q+1)+est(m-r));
        }
        return best;
    }

public:
    Builder(const Puzzle& problem, Random& random, int k, int w, int window_size,
            int options, double age, double temp)
        : p(problem), rng(random), width(w), variant(k), window(window_size),
          shortlist(options), slope(.142+.052*rng.unit()), pressure(age), noise(temp),
          pool(p.starts) {
        for (I x : pool) last[x] = 0;
    }
    vector<double> charges(vector<I>& anchors) const {
        // The cost of extending an old value is paid along the interval
        // between its last use and the current end of the program.
        vector<int> delta(g.size()+2);
        for (I x : p.starts) if (last.at(x) > 0) {
            ++delta[0]; --delta[last.at(x)];
        }
        for (int i = 0; i < int(g.size()); ++i) {
            ++delta[i+1]; --delta[last.at(g[i].v)];
        }
        partial_sum(delta.begin(),delta.end(),delta.begin());
        for (int j = int(g.size())-1; j >= 0; --j) delta[j] = max(delta[j],delta[j+1]);
        auto charge = [&](I x) {
            int j = last.at(x);
            double age = max(0., int(g.size())-j-18.);
            double persistence = min(1.,age/75)*min(1.,log2(double(x))*.08);
            if (variant >= 6) {
                double congested = max(0., (delta[j]-p.regs+9)/12.);
                persistence = .32*persistence + congested;
            }
            return pressure*persistence;
        };
        if (variant >= 6 && variant % 3)
            stable_sort(anchors.begin(),anchors.end(),[&](I x, I y) { return charge(x) < charge(y); });
        vector<double> price;
        for (I x : anchors) price.push_back(charge(x));
        return price;
    }
    Graph run(bool fallback = false, const vector<I>& hints = {}) {
        if (fallback) {
            for (I x : p.targets) binary(x);
            return patch(p,g,{});
        }
        basis();
        while (true) {
            vector<I> todo;
            for (I x : hints) if (!contains(x)) todo.push_back(x);
            if (todo.empty()) for (I t : p.targets) if (!contains(t)) todo.push_back(t);
            if (todo.empty()) break;
            auto anchors = pool;
            if (window && int(anchors.size()) > window) {
                stable_sort(anchors.begin(), anchors.end(), [&](I x, I y) {
                    return last.at(x) > last.at(y);
                });
                anchors.resize(window);
                for (I v : {1,2}) if (contains(v) && find(anchors.begin(),anchors.end(),v) == anchors.end())
                    anchors.push_back(v);
            }
            if (variant%2) rng.shuffle(anchors);
            auto price = charges(anchors);
            Shelf dic(anchors,p.limit);
            vector<pair<double,I>> options;
            for (I t : todo) {
                double ready = readiness(dic,t);
                int links = 0;
                for (I y : todo) if (y != t && dic.find(abs(y-t)) >= 0) ++links;
                options.emplace_back(ready-.45*min(links,4)+rng.unit()*noise, t);
            }
            sort(options.begin(),options.end());
            double least = 1e9;
            I selected = options.front().second;
            Graph chosen;
            InverseBeam engine(dic, price, rng, width, 3, slope, noise);
            for (int i = 0; i < min(shortlist,int(todo.size())); ++i) {
                auto [priority,t] = options[i];
                Graph plan = engine.solve(t);
                if (plan.empty()) continue;
                double cost = plan.size()+.23*priority+rng.unit()*noise;
                if (cost < least) {
                    least = cost;
                    selected = t;
                    chosen = std::move(plan);
                }
                if (least < 2.5) break;
            }
            if (chosen.empty()) binary(selected);
            else for (auto e : chosen) append(e);
            if (!contains(selected)) throw logic_error("construction stalled");
        }
        return patch(p,g,{});
    }
};
} // namespace joint
