#pragma once
#include "network.hpp"
#include <map>

namespace joint {
// Model observations as t = k*(x*y + d) + e. Search integer x,y before
// emitting any instructions. A fitted product is a hint, never a free leaf.
class Products {
    const Puzzle& p;
    struct Fit {
        I k = 0, d = 0, e = 0;
        double gain = 0;
    };
    struct Pair {
        I x, y;
        double sum = 0;
        vector<Fit> fits;
    };
    vector<Pair> pairs;
    vector<I> obs;
    map<I,double> votes;
    vector<I> factors;
    static I near(I t, I m) {return (t + m/2)/m;}
    static I radius(I x, I y) {
        return max<I>(4,min<I>(32768,min(x,y)/24));
    }
    static bool valid(I x, I y) {
        return min(x,y) >= 24 && max(x,y) <= min<I>(1000000000,100*min(x,y));
    }
    static double bits(I x) { return log2(double(abs(x))+1.); }
    void vote(I x, I y, double weight) {
        if (!valid(x,y)) return;
        votes[x] += weight;
        votes[y] += weight;
    }
    // Three close products determine a vertex by their ratio. Allow for a
    // small multiplicity attached to the third edge, or to either incident edge.
    void infer() {
        for (I t : p.targets) if (t >= 4096 &&
            (obs.empty() || t-obs.back() > max<I>(5,min<I>(4000,I(sqrt(double(t)))/100))))
            obs.push_back(t);
        if (obs.size() > 24) obs.resize(24);
        for (I t : obs) for (I k = 1; k <= 48; ++k) {
            I x = I(sqrt(double(t)/k)+.5);
            if (x < 24 || abs(near(t,k)-x*x) > radius(x,x)) continue;
            vote(x,x,k == 1 ? 4 : 1);
            for (I u : obs) {
                I y = near(u,x);
                if (valid(x,y) && abs(u-x*y) <= radius(x,y)) vote(x,y,2);
            }
        }
        int n = obs.size();
        for (int i = 0; i < n; ++i) for (int j = 0; j < i; ++j) {
            I a = obs[i], b = obs[j];
            if (a/b > 100) continue;
            for (int h = 0; h < n; ++h) if (h != i && h != j) {
                I c = obs[h];
                if (max(c,a)/min(c,b) > 300) continue;
                for (int r : {1,2,3,4,5,6,8,10,12,16,-2,-3,-4,-5,-6,-8,-10,-12,-16}) {
                    I num = r < 0 ? 1 : r, den = r < 0 ? -r : 1;
                    double root = sqrt((double(a)*double(b)/double(c))*num/den);
                    if (root < 24 || root > 1e9) continue;
                    I x = I(root+.5), y = near(a,x), z = near(b,x);
                    if (!valid(x,y) || !valid(x,z)) continue;
                    if (abs(x*y-a) > radius(x,y) || abs(x*z-b) > radius(x,z)) continue;
                    Wide delta = Wide(y)*z*num-Wide(c)*den;
                    I tol = max(num,den) * radius(y,z)*2;
                    if (delta > tol || delta < -tol) continue;
                    vote(x,y,r == 1 ? 6 : 1);
                    vote(x,z,r == 1 ? 6 : 1);
                }
            }
        }
        if (votes.empty()) return;
        auto top = [&](int count) {
            vector<pair<double,I>> rank;
            for (auto [x,v] : votes) rank.emplace_back(-v,x);
            sort(rank.begin(),rank.end());
            vector<I> picks;
            for (auto [v,x] : rank) {
                if (int(picks.size()) >= count) break;
                picks.push_back(x);
            }
            return picks;
        };
        auto seeds = top(24);
        for (I x : seeds) {
            for (I t : obs) {
                I y = near(t,x);
                if (!valid(x,y) || abs(x*y-t) > 2*radius(x,y)) continue;
                vote(x,y,3.5);
                for (I d : {2,3,4,5,6,8}) if (!(y%d)) vote(x,y/d,1);
            }
            for (I d : {2,3,4,5,6,8}) if (!(x%d)) votes[x/d] += 1.5;
        }
        factors = top(52);
    }

    Fit fit(I t, I x, I y) const {
        if (!valid(x,y)) return {};
        I z = x*y;
        I k = near(t,z);
        if (k < 1 || k > 100000000 || z > p.limit) return {};
        I r = t-z*k;
        I d = near(t,k)-z, e = r-k*d;
        Fit best;
        for (int j = 0; j < 2; ++j) {
            I a = j ? d : 0, b = j ? e : r;
            if (abs(a)>2*radius(x,y) || abs(b)>2*radius(x,y) ||
                z+a <= 0 || Wide(z+a)*k > p.limit) continue;
            double gain = bits(z)-bits(a)-bits(b)-7.5-.14*bits(k)
                          + (k==1 ? 2.7 : 0) - (a && b ? 2. : 0.);
            if (gain > best.gain && gain > 2.4) best = {k,a,b,gain};
        }
        return best;
    }

    void options() {
        for (I x : factors) for (I y : factors) if (x <= y && valid(x,y)) {
            Pair z{x,y,0,{}};
            for (I t : p.targets) {
                auto value = fit(t,x,y);
                z.fits.push_back(value);
                z.sum += value.gain;
            }
            if (z.sum > 0) pairs.push_back(std::move(z));
        }
        stable_sort(pairs.begin(),pairs.end(),[](auto& a, auto& b){return a.sum>b.sum;});
    }

    vector<double> match(const vector<I>& core, vector<Fit>* hits = nullptr) const {
        vector<double> value(p.targets.size());
        for (auto& z : pairs) {
            if (find(core.begin(),core.end(),z.x)==core.end() ||
                find(core.begin(),core.end(),z.y)==core.end()) continue;
            for (size_t i = 0; i < value.size(); ++i) if (z.fits[i].gain > value[i]) {
                value[i] = z.fits[i].gain;
                if (hits) (*hits)[i] = z.fits[i];
            }
        }
        return value;
    }

    // Pay a complexity charge once per distinct factor. Independent maxima
    // across targets prevent several descriptions of one target earning credit.
    void select() {
        for (int j = 0; j < min(int(pairs.size()),10); ++j) {
            auto cost = [&](I x) { return 4.+.78*bits(x); };
            auto& z = pairs[j];
            vector<I> core = {z.x};
            if (z.y != z.x) core.push_back(z.y);
            auto val = match(core);
            double score = accumulate(val.begin(),val.end(),0.);
            for (I x : core) score -= cost(x);
            vector<double> temp;
            while (core.size() < 9) {
                double best = 0;
                I winner = 0;
                vector<double> top;
                for (I x : factors) {
                    if (find(core.begin(),core.end(),x)!=core.end()) continue;
                    temp = val;
                    for (auto& a : pairs) {
                        if (a.x != x && a.y != x) continue;
                        I y = a.x != x ? a.x : a.y;
                        if (y != x && find(core.begin(),core.end(),y)==core.end()) continue;
                        for (size_t i = 0; i < temp.size(); ++i) temp[i] = max(temp[i],a.fits[i].gain);
                    }
                    double profit = -cost(x);
                    for (size_t i = 0; i < temp.size(); ++i) profit += temp[i]-val[i];
                    if (profit > best) {
                        best = profit;
                        winner = x;
                        top = temp;
                    }
                }
                if (!winner) break;
                score += best;
                core.push_back(winner);
                val = std::move(top);
            }
            if (score > quality) {
                quality = score;
                bases = std::move(core);
            }
        }
    }

    void coefficients() {
        vector<Fit> fits(p.targets.size());
        match(bases,&fits);
        map<I,double> count;
        auto add = [&](I v, double w) {
            v = abs(v);
            if (v >= 2 && v <= min<I>(p.limit,4000000)) count[v] += w;
        };
        for (auto f : fits) if (f.gain) {
            ++coverage;
            add(f.k,2.);
            add(f.d,1.1);
            add(f.e,1.);
        }
        for (I t : p.targets) for (I u : p.targets) if (t > u && u >= 2048) {
            I k = near(t,u);
            if (k < 1 || k > 10000000) continue;
            I d = near(t,k)-u, e = t-k*(u+d);
            if (abs(d) <= radius(u,u) && abs(e) <= radius(u,u)) {
                double weight = min(1.,max(.0,(bits(u)-bits(k)-bits(d)-bits(e)-4)/12.));
                add(k,weight); add(d,.55*weight); add(e,.55*weight);
            }
        }
        // Reward factors of multiple observed coefficients and short
        // doubling chains. Count evidence before introducing new hypotheses.
        auto observed = count;
        for (auto [x,w] : observed) {
            for (auto [y,z] : observed) if (x < y) {
                I d = gcd(x,y);
                if (d >= 5 && y/d < 6000) add(d,.48*min(w,z));
                if (abs(y-2*x) <= 3) { add(x,.8*z); add(y,.8*w); }
            }
        }
        for (auto [x,w] : count) {
            if (find(p.starts.begin(),p.starts.end(),x)!=p.starts.end()) continue;
            if (w >= 1.2) helpers.emplace_back(-w/(1+.04*bits(x)),x);
        }
        sort(helpers.begin(),helpers.end());
    }
public:
    double quality = 0;
    int coverage = 0;
    vector<I> bases;
    vector<pair<double,I>> helpers;
    explicit Products(const Puzzle& problem) : p(problem) {
        infer();
        options();
        select();
        coefficients();
    }
    vector<I> hints(Random& rng, int quota, int variant) const {
        auto chosen = bases;
        if (!chosen.empty() && variant%4 == 2 && chosen.size() > 3)
            chosen.erase(chosen.begin()+rng(chosen.size()));
        if (variant%4 == 3) {
            for (I& x : chosen) if (x > 80 && !(x%2) && rng(3)) x /= 2;
        }
        for (auto [_,x] : helpers) {
            if (quota <= 0) break;
            if (variant && rng(5)==0) continue;
            if (find(chosen.begin(),chosen.end(),x) == chosen.end()) {
                chosen.push_back(x);
                --quota;
            }
        }
        return chosen;
    }
};
} // namespace joint
