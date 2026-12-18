#pragma once
#include "refine.hpp"
#include "walk.hpp"

namespace joint {
// A boundary is a group of roots that will be resynthesized jointly.
// Mark all of their incoming edges absent before counting the released
// instructions. A paid vertex is not a usable operand until both of its
// own parents are ready, even when it lies outside the deleted part.
class Boundary {
    const Network& net;
    const Puzzle& puzzle;
    Random& rng;
    vector<uint8_t> marked, needed, ready;
    vector<int> last, roots;
    vector<I> anchors;
    Graph replacement;
    int budget = 0;
    int oldPrivate(int v,int depth=0) const {
        if (depth>9 || v<net.s) return 0;
        auto x=net.v[v];
        auto add=[&](int a) {
            return net.v[a].users==1 && !net.v[a].target ? oldPrivate(a,depth+1) : 0;
        };
        return 1+add(x.a)+(x.b==x.a ? 0 : add(x.b));
    }
    int draw(int attempts,bool preferTarget) {
        double high=-1;
        int choice=-1;
        for (int i=0;i<attempts;++i) {
            int v=net.s+rng(net.n-net.s);
            if (marked[v]) continue;
            double w=rng.unit()*(1+min(7,oldPrivate(v)));
            if (preferTarget && net.v[v].target) w+=1.75;
            if (w>high) { high=w; choice=v; }
        }
        return choice;
    }
    void cut(int v) { if (v>=net.s) marked[v]=1; }
    void add(I value) {
        auto match=net.id.find(value);
        if (match!=net.id.end()) {
            int i=match->second;
            if (ready[i]) return;
            ready[i]=true;
        }
        anchors.push_back(value);
    }
    void close() {
        for (int k=net.s;k<net.n;++k) if (needed[k] && !marked[k] && !ready[k]) {
            auto e=net.v[k];
            if (ready[e.a] && ready[e.b]) add(e.value);
        }
    }
    // Randomize equal-cost derivations. Scanning reversed triples first
    // does not always choose a sum of two first-order terms.
    Graph small(const Shelf& a, I v,int limit) {
        Graph g;
        if (a.two(v,g)) return g;
        if (limit<3) return {};
        auto pairJoin=[&]() {
            return a.join(v,a.n,a.d.size(),[&](int i,int j,Step e) {
                a.amend(g,i);
                if (i!=j) a.amend(g,j);
                g.push_back(e);
                return true;
            });
        };
        auto chain=[&]() {
            for (int i=0;i<a.n;++i) {
                if (a.inverse(v,a.d[i].v,[&](I y,Step e) {
                    if (!a.two(y,g)) return false;
                    g.push_back(e);
                    return true;
                })) return true;
            }
            return false;
        };
        if (rng(2)) { if (!pairJoin()) chain(); }
        else if (!chain()) pairJoin();
        return g;
    }
    Graph solve(int root,int left,int width,int mode) {
        auto t=net.v[root].value;
        rng.shuffle(anchors);
        double charge=rng.unit()*.85;
        auto price=[&](I x) {
            auto it=net.id.find(x);
            if (it==net.id.end()) return 0.;
            int k=it->second, gap=max(k-root,root-last[k]);
            return charge*min(1.,max(0.,double(gap-15)/85));
        };
        if ((mode&1) && rng(3)) {
            stable_sort(anchors.begin(),anchors.end(),[&](I x,I y) {return price(x)<price(y);});
        }
        Shelf shelf(anchors,puzzle.limit);
        bool trySmall=left<=3 || ((t<100000000000LL || left<=5) && rng(4));
        if (trySmall) {
            auto g=small(shelf,t,left);
            if (!g.empty() || left<=3) return g;
        }
        vector<double> duty;
        for (I x:anchors) duty.push_back(price(x));
        InverseBeam beam(shelf,duty,rng,width,3,.138+.058*rng.unit(),.12+.7*rng.unit());
        auto path=beam.solve(t);
        if ((mode&2) && path.size()>=4 && (int(path.size())>=left || !rng(3)))
            path=Refine(beam,40).improve(7);
        return path;
    }
public:
    int erased=0, count=0;
    Boundary(const Puzzle& p,const Network& graph,Random& random)
        : net(graph),puzzle(p),rng(random),marked(net.n),needed(net.n),
          ready(net.n),last(net.n) {}
    bool prepare(int maxRoots,int mode) {
        if (net.n<=net.s) return false;
        int style=rng(10);
        if (mode&8) style=5+rng(2);  // V17 R16: bias to multi-root boundaries
        int a=draw(2+rng(8),rng(2));
        if (a<net.s) return false;
        if (style<5 || maxRoots<2) cut(a);
        else if (style<7) {
            cut(a);
            int r=2+rng(maxRoots-1);
            for (int j=1;j<r;++j) cut(draw(4,rng(3)));
        } else {
            // Evacuate a common operand by cutting its consumers together.
            int pivot=-1;
            for (int i=0;i<40;++i) {
                int k=net.s+rng(net.n-net.s);
                const auto x=net.v[k];
                if (!x.target && x.users>1 && x.users<=maxRoots) { pivot=k; break; }
            }
            if (pivot<0) return false;
            for (int k=pivot+1;k<net.n;++k) {
                auto x=net.v[k];
                if (x.a==pivot || x.b==pivot) cut(k);
            }
            if ((mode&4) && rng(2)) {
                for (int k=pivot+1;k<net.n;++k) if (marked[k] && !net.v[k].target &&
                                                    net.v[k].users==1 && rng(2)) {
                    for (int j=k+1;j<net.n;++j) if (net.v[j].a==k || net.v[j].b==k) {
                        marked[k]=0;
                        cut(j);
                        break;
                    }
                }
            }
        }
        for (int k=net.n-1;k>=net.s;--k) {
            auto x=net.v[k];
            if (x.target) needed[k]=1;
            if (!needed[k] || marked[k]) {
                ++erased;
                if (needed[k]) roots.push_back(k);
            } else {
                needed[x.a]=needed[x.b]=1;
                last[x.a]=max(last[x.a],k);
                last[x.b]=max(last[x.b],k);
            }
        }
        count=roots.size();
        if (!count || erased<=count) return false;
        for (int k=0;k<net.s;++k) add(net.v[k].value);
        close();
        rng.shuffle(roots);
        if (count>1 && rng(2))
            stable_sort(roots.begin(),roots.end(),[&](int x,int y){return oldPrivate(x)<oldPrivate(y);});
        return true;
    }
    Graph repair(int extra,int width,int mode) {
        budget=erased+extra;
        for (int j=0;j<count;++j) {
            int root=roots[j];
            if (ready[root]) continue;
            int left=budget;
            for (int l=j+1;l<count;++l) left-=!ready[roots[l]];
            if (left<=0) return {};
            Graph path=solve(root,left,width,mode);
            if (path.empty() || int(path.size())>left+1) return {};
            for (auto e:path) {
                replacement.push_back(e);
                add(e.v);
            }
            budget-=path.size();
            if (!ready[root]) return {};
            if (j+1<count) close();
        }
        return replacement;
    }
};

struct ReconnectStats {
    int cuts=0, multi=0, proposals=0, accepted=0, uphill=0, wins=0;
};

inline uint64_t valueSet(const Graph& g) {
    uint64_t h=0;
    for (auto e:g) {
        uint64_t x=uint64_t(e.v)*0x9e3779b97f4a7c15ULL;
        h^=(x^(x>>33))*0xbf58476d1ce4e5b9ULL;
    }
    return h;
}

inline Graph reconnect(const Puzzle& p,Graph seed,Random& rng,ReconnectStats& stats,
                       int trials,int width,int mode,int roots,int slack,int polish,int restart) {
    Graph best=seed;
    if (!rescue(p,best,rng,35000)) best.clear();
    Graph state=best.empty() ? seed : best;
    Network net(p,state);
    array<uint64_t,2048> tabu{};
    uint64_t key=valueSet(state);
    tabu[key%tabu.size()]=key;
    int stale=0;
    for (int i=0;i<trials;++i) {
        if (restart && ++stale>=restart && !best.empty()) {
            state=best;
            net=Network(p,state);
            key=valueSet(state);
            stale=0;
        }
        Boundary b(p,net,rng);
        if (!b.prepare(roots,mode)) continue;
        ++stats.cuts;
        stats.multi+=b.count>1;
        int pay=slack && !rng(4) ? 1+rng(slack) : 0;
        int cap=best.empty() ? state.size()+slack : best.size()+slack;
        int spend=min(pay,cap-int(state.size()));
        auto changes=b.repair(spend,width,mode);
        if (changes.empty()) continue;
        Graph next=patch(p,state,changes);
        if (next.empty() || int(next.size())>cap) continue;
        uint64_t cand=valueSet(next);
        if (cand==key || (next.size()>=state.size() && tabu[cand%tabu.size()]==cand)) continue;
        ++stats.proposals;
        tabu[cand%tabu.size()]=cand;
        if (polish && (next.size()!=state.size() || !rng(3))) {
            WalkStats walkStats;
            int n=next.size()>state.size() ? polish+2 : max(1,polish/2);
            for (int step=0;step<n;++step)
                next=Walk(p,next,rng,step ? 0 : 3,walkStats).run(950,1,12);
        }
        bool lower=best.empty() || next.size()<best.size();
        Network probe(p,next);
        auto order=probe.topo();
        bool ok=OrderSearch(probe,p.regs).arrange(order,rng,lower ? 21 : 5);
        if (!ok && lower) ok=Relocate(probe,p.regs).run(order,rng,26000);
        int peak=probe.peak(order);
        if (peak>p.regs+8 || (!ok && !lower && rng(2))) continue;
        if (!lower && next.size()>state.size() && rng(3)) continue;
        ++stats.accepted;
        stats.uphill+=next.size()>state.size();
        state=probe.export_order(order);
        net=Network(p,state);
        key=valueSet(state);
        if (ok && lower) {
            ++stats.wins;
            best=state;
            stale=0;
        }
    }
    return best;
}
} // namespace joint
