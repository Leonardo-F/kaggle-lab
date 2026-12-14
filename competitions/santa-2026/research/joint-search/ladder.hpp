#pragma once
#include "latent.hpp"

namespace joint {
// Infer the small common numbers behind many noisy ratios. A vote is
// evidence for a parameter, not permission to use it at zero cost.
class Ladder {
    static constexpr int N = 32768;
    const Puzzle& p;
    const Products& model;
    vector<double> weight, belief;
    vector<I> factors, repeated;
    struct Residue {
        I base = 0, k = 0, a = 0, b = 0;
        double prob = 0;
    };
    static I near(I x, I y) { return (x+y/2)/y; }
    static double bits(I x) { return log2(double(abs(x))+1); }
    static void distinct(vector<I>& a, I x) {
        if (find(a.begin(),a.end(),x)==a.end()) a.push_back(x);
    }
    // Large quotients can amplify an error made before multiplication.
    // Attribute almost all of such an error to the earlier term.
    static Residue fit(I t, I base) {
        if (base<256 || t<base/2) return {};
        I k = near(t,base);
        if (k<1 || k>100000000) return {};
        I rem = t-base*k, d = near(t,k)-base, e = rem-k*d;
        I limit = min<I>(N,max<I>(32,I(sqrt(double(base))*.11)));
        if (abs(d)>limit || abs(e)>limit) return {};
        Residue best;
        for (int i = 0; i < 2; ++i) {
            I x = i ? d : 0, y = i ? e : rem;
            if (abs(y)>limit) continue;
            double rank = bits(base)-bits(x)-bits(y)-.30*bits(k)-6.5
                        - (x && y ? 2 : 0) + (k==1 ? 1.4 : 0);
            if (rank > best.prob) best = {base,k,x,y,rank};
        }
        return best;
    }
    void vote(I x, double w) {
        if (x<0) x = -x;
        if (x>1 && x<=N) weight[x]+=w;
    }
    void collect() {
        for (I x : p.starts) vote(x,1.1);
        vector<I> products;
        for (I x : model.bases) for (I y : model.bases) if (x<=y && Wide(x)*y<=p.limit) {
            distinct(products,x*y);
        }
        for (I t : p.targets) {
            Residue top;
            for (I z : products) {
                auto r = fit(t,z);
                if (r.prob>top.prob) top=r;
            }
            double w = min(2.8,top.prob*.19);
            vote(top.k,1.25*w); vote(top.a,w); vote(top.b,w);
            for (I u : p.targets) if (t>u) {
                auto r = fit(t,u);
                if (r.prob<=3) continue;
                w = min(1.4,.115*(r.prob-3));
                vote(r.k,w); vote(r.a,.55*w); vote(r.b,.55*w);
            }
        }
        for (auto [w,x] : model.helpers) vote(x,min(1.3,-w*.24));
        vector<int> points;
        for (int x = 2; x<=N; ++x) if (weight[x]>.45) points.push_back(x);
        belief = weight;
        // Multiple residuals often differ by a shared atom, or are small
        // multiples of the same parameter.
        for (int x : points) for (int y : points) if (x<y) {
            int g = gcd(x,y);
            double w = min({weight[x],weight[y],2.6});
            if (g>=11) belief[g]+=.32*w;
            if (g==x && y/x<=64) belief[y/x]+=.14*w;
            if (y-x>=11 && weight[y-x]>.7) belief[y-x]+=.12*w;
            if (abs(y-2*x)<=3) {
                belief[x]+=.65*min(3.,weight[y]);
                belief[y]+=.65*min(3.,weight[x]);
            }
        }
        for (int x : points) if (weight[x]>.65)
            for (int j = 2; j<=min(20,x/14); ++j)
                if (!(x%j)) belief[x/j]+=.12*min(3.,weight[x]);
        for (int x = 2; x<=N; ++x) if (belief[x]>=1.3) repeated.push_back(x);
        stable_sort(repeated.begin(),repeated.end(),[&](I x,I y) {
            return belief[x]/(1+.04*bits(x)) > belief[y]/(1+.04*bits(y));
        });
    }
    // Score paths whose elements are 2*x+delta. Low-scoring gaps can be
    // interpolated when supported on both sides. Empty paths are allowed.
    void infer() {
        vector<double> best(N+1);
        vector<int> pred(N+1);
        int end = 0;
        for (int y = 6; y<=N; ++y) {
            double prior = 0;
            for (int delta = -1; delta<=3; ++delta) {
                if ((y-delta)&1) continue;
                int x = (y-delta)/2;
                double value = best[x] - (delta<0 ? .65 : .055*delta);
                if (value>prior) {
                    prior = value;
                    pred[y] = x;
                }
            }
            double payoff = log1p(min(14.,belief[y])) - (y<17 ? .99 : .70);
            best[y]=prior+payoff;
            if (best[y]>best[end]) end=y;
        }
        strength=best[end];
        for (int x = end; x; x=pred[x]) chain.push_back(x);
        reverse(chain.begin(),chain.end());
        if (strength<2.65 || chain.size()<3) chain.clear();
    }
    double penalty(I x) const {
        x=abs(x);
        if (!x || find(p.starts.begin(),p.starts.end(),x)!=p.starts.end()) return 0;
        if (find(chain.begin(),chain.end(),x)!=chain.end()) return .16;
        if (find(factors.begin(),factors.end(),x)!=factors.end()) return .15;
        if (x<=N && belief[x]>2.5) return .5;
        return .6+.13*bits(x);
    }
    Residue describe(I t,I z) const {
        if (z<256 || t<z/2) return {};
        I k=near(t,z);
        if (k<1 || k>100000000) return {};
        I r=t-z*k, d=near(t,k)-z;
        if (abs(d)>N || abs(r-k*d)>N) return {};
        Residue best;
        auto score = [&](I a) {
            if (abs(a)>N || z+a<=0 || Wide(z+a)*k>p.limit) return;
            I b = r-k*a;
            if (abs(b)>N) return;
            double price=1+(k>1 ? 1+penalty(k) : 0)+(a ? 1+penalty(a) : 0)
                       +(b ? 1+penalty(b) : 0);
            double gain=.19*bits(t)+.8-price;
            if (gain>best.prob) best={z,k,a,b,gain};
        };
        score(0);
        score(d);
        if (k>1) for (I u : chain) score(r>=0 ? u : -u);
        return best;
    }
    double rate(const vector<I>& core, vector<Residue>* matches=nullptr) const {
        vector<Residue> found(p.targets.size());
        for (I x:core) for (I y:core) if (x<=y && Wide(x)*y<=p.limit) {
            I z=x*y;
            for (size_t i=0;i<p.targets.size();++i) {
                auto r=describe(p.targets[i],z);
                if (r.prob>found[i].prob) found[i]=r;
            }
        }
        double value=0;
        for (auto r:found) value+=r.prob;
        if (matches) *matches=std::move(found);
        return value;
    }
    void refine() {
        factors=model.bases;
        stable_sort(factors.begin(),factors.end());
        core=factors;
        // Coordinate descent over scale-equivalent factors. Prefer the
        // smaller representation only if it still explains the observations.
        for (size_t i=0;i<core.size();++i) {
            auto test=core;
            I x=core[i];
            double best=rate(core);
            for (int m:{2,3,4,5,6,8,10,12,16,18,20,-2,-3,-4}) {
                if (m>0 && x%m) continue;
                I y=m>0 ? x/m : x*(-m);
                if (y<16 || y>min<I>(p.limit,1000000000) ||
                    find(core.begin(),core.end(),y)!=core.end()) continue;
                test[i]=y;
                double score=rate(test)-.035*log2(double(y)/x);
                if (score>best+.01) {
                    best=score;
                    core[i]=y;
                }
            }
        }
        vector<Residue> found;
        quality=rate(core,&found);
        map<I,int> roots;
        map<I,double> atoms;
        for (auto r:found) if (r.prob>0) {
            ++coverage;
            ++roots[r.base];
            if (r.a) ++roots[r.base+r.a];
            if (r.k>1 && r.b) ++roots[(r.base+r.a)*r.k];
            for (I y:{r.k,abs(r.a),abs(r.b)})
                if (y>1 && y<=p.limit) atoms[y]+=min(2.,r.prob*.65);
        }
        for (auto [x,n]:roots) if (n>=1) groups.emplace_back(-n,x);
        sort(groups.begin(),groups.end());
        for (auto [x,f]:atoms) {
            double w = f+.35*min(6.,x<=N ? belief[x] : 0.);
            if (w>1.) hints.emplace_back(-w/(1+.05*bits(x)),x);
        }
        sort(hints.begin(),hints.end());
    }
public:
    vector<I> chain, core;
    vector<pair<int,I>> groups;
    vector<pair<double,I>> hints;
    double quality=0, strength=0;
    int coverage=0;
    Ladder(const Puzzle& problem,const Products& source)
        : p(problem),model(source),weight(N+1) {
        collect();
        infer();
        refine();
    }
    vector<I> draw(Random& rng,int j,int mode) const {
        bool change=(mode & 4) && j%4!=3;
        vector<I> out=change ? core : model.bases;
        auto add=[&](I x) {
            if (x>0 && x<=p.limit && find(p.starts.begin(),p.starts.end(),x)==p.starts.end())
                distinct(out,x);
        };
        if (j%6==4 && out.size()>3) out.erase(out.begin()+rng(out.size()));
        if (j%7==5) for (auto& x:out) if (!(x%2) && x>120 && rng(3)) x/=2;
        if ((mode&1) && j%7!=2) for (I x:chain)
            if (j%3==0 || rng(4)) add(x);
        int budget=array<int,8>{5,12,15,1,7,3,12,9}[j%8];
        if (mode&8) for (auto [w,x]:hints) {
            if (budget<=0) break;
            if (j && !rng(4)) continue;
            if (w>-.85 && rng(2)) continue;
            add(x);
            --budget;
        }
        if (mode&1) for (I x:repeated) {
            if (budget<=0) break;
            if (j && !rng(5)) continue;
            add(x);
            --budget;
        }
        if ((mode&2) && j%6!=2) {
            int cap=array<int,6>{13,6,0,4,9,16}[j%6];
            for (auto [w,x]:groups) {
                if (!cap || (w==-1 && j%3!=0)) break;
                if (j && !rng(4)) continue;
                if (!change && w>-3) continue;
                add(x);
                --cap;
            }
        }
        return out;
    }
};
} // namespace joint
