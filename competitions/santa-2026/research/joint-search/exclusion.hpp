#pragma once
#include "walk.hpp"

namespace joint {
// In a fixed set A of paid values, compute exact single deletions for every
// choice of one extra helper h. Bit f in blocked[v] means there is no proof
// of v with f excluded. One machine word solves 64 cuts in parallel.
struct ExclusionStats {
    int direct=0, switches=0, pairs=0, paired=0, grouped=0, accepted=0, wins=0;
};

struct SetMemory {
    array<uint64_t,8192> visited{};
    uint64_t key(I v) const {
        uint64_t h=uint64_t(v)*0xd6e8feb86659fd93ULL;
        h=(h^(h>>32))*0x94d049bb133111ebULL;
        return h^(h>>31);
    }
    uint64_t code(const Graph& g) const {
        uint64_t h=0;
        for (auto e:g) h^=key(e.v);
        return h;
    }
    bool seen(uint64_t h) const { return visited[h%visited.size()]==h; }
    void add(uint64_t h) { visited[h%visited.size()]=h; }
};

class Exclusion : public Catalog {
    using Word=uint64_t;
    struct Rule { int v; Pair e; };
    struct Extra {
        vector<Rule> rules;
        vector<int> drops;
    };
    struct Move { int x,h; };
    vector<vector<Rule>> out;
    vector<vector<Pair>> core;
    vector<Extra> extra;
    vector<Word> blocked, own, base;
    vector<int> changed, singles;
    vector<Move> neutral;
    vector<uint8_t> ready, wanted, removed;
    vector<Pair> recipe;
    SetMemory& recent;
    ExclusionStats& stats;
    uint64_t initial=0;

    void index() {
        build(0);
        out.resize(n);
        core.resize(n);
        extra.resize(u.size());
        for (int v=s;v<n;++v) {
            initial^=recent.key(u[v].value);
            for (int j=0;j<u[v].count;++j) {
                Pair e=all[u[v].begin+j];
                int h=max(e.a,e.b);
                if (h<n) {
                    core[v].push_back(e);
                    out[e.a].push_back({v,e});
                    if (e.a!=e.b) out[e.b].push_back({v,e});
                } else if (min(e.a,e.b)<n || e.a==e.b) extra[h].rules.push_back({v,e});
            }
        }
        ready.resize(u.size());
        wanted.resize(u.size());
        removed.resize(n);
        recipe.resize(u.size());
        own.resize(n);
        blocked.resize(u.size());
        base.resize(n);
    }

    // Initialize from a real DAG, then take the least forward closure
    // (greatest fixed point of blocked). A cycle alone cannot prove a value.
    void block(int first) {
        Word usable=0;
        fill(own.begin(),own.end(),0);
        for (int i=first;i<min(first+64,n);++i) if (!u[i].keep)
            usable|=own[i]=Word(1)<<(i-first);
        if (!usable) return;
        for (int v=s;v<n;++v) {
            auto e=u[v].selected;
            blocked[v]=own[v]|blocked[e.a]|blocked[e.b];
        }
        bool more;
        do {
            more=false;
            for (int v=s;v<n;++v) if (blocked[v]!=own[v]) {
                Word m=blocked[v];
                for (Pair e:core[v]) m&=blocked[e.a]|blocked[e.b];
                m|=own[v];
                more|=m!=blocked[v];
                blocked[v]=m;
            }
        } while (more);
        Word free=usable;
        for (int v:targets) free&=~blocked[v];
        for (Word bits=free;bits;bits&=bits-1) singles.push_back(first+__builtin_ctzll(bits));
        if (!singles.empty()) return;
        copy_n(blocked.begin(),n,base.begin());
        // Until h becomes reachable there is no change to A. Test each
        // recipe of h against the unmodified closure before propagation.
        for (int h=n;h<int(u.size());++h) {
            auto& options=extra[h];
            if (options.rules.empty()) continue;
            Word m=usable;
            for (int j=0;j<u[h].count;++j) {
                Pair e=all[u[h].begin+j];
                if (e.a<n && e.b<n) m&=base[e.a]|base[e.b];
            }
            if (m==usable) continue;
            blocked[h]=m;
            changed.clear();
            auto improve=[&](Rule r) {
                Word old=blocked[r.v];
                Word now=old&(own[r.v]|blocked[r.e.a]|blocked[r.e.b]);
                if (now!=old) {
                    blocked[r.v]=now;
                    changed.push_back(r.v);
                }
            };
            size_t cursor=0;
            while (true) {
                for (Rule r:options.rules) improve(r);
                if (cursor==changed.size()) break;
                while (cursor<changed.size())
                    for (Rule r:out[changed[cursor++]]) improve(r);
            }
            if (changed.empty()) continue;
            Word success=usable&~m;
            for (int v:targets) success&=~blocked[v];
            for (int v:changed) blocked[v]=base[v];
            for (;success;success&=success-1) {
                int x=first+__builtin_ctzll(success);
                options.drops.push_back(x);
                neutral.push_back({x,h});
            }
        }
    }

    // Individual removability is necessary but not sufficient for a joint
    // deletion. Check each trial set by closure and emit a new ordered proof.
    Graph reconstruct(const vector<int>& drop,const vector<int>& add) {
        fill(removed.begin(),removed.end(),0);
        for (int v:drop) removed[v]=true;
        fill_n(ready.begin(),n,0);
        fill_n(ready.begin(),s,1);
        for (int h:add) ready[h]=0;
        auto possible=[&](Pair e) {
            // Only active and explicitly added values can be ready.
            return ready[e.a] && ready[e.b];
        };
        auto enable=[&](int v,Pair e) {
            recipe[v]=e;
            ready[v]=true;
        };
        bool again=true;
        while (again) {
            again=false;
            for (int h:add) if (!ready[h]) {
                for (int j=0;j<u[h].count;++j) {
                    Pair e=all[u[h].begin+j];
                    if (possible(e)) {enable(h,e); again=true; break;}
                }
            }
            for (int v=s;v<n;++v) if (!ready[v] && !removed[v]) {
                auto e=u[v].selected;
                if (possible(e)) enable(v,e);
                else for (auto f:core[v]) if (possible(f)) {enable(v,f);break;}
                again|=bool(ready[v]);
            }
            for (int h:add) if (ready[h]) for (auto r:extra[h].rules)
                if (!ready[r.v] && !removed[r.v] && possible(r.e)) {
                    enable(r.v,r.e);
                    again=true;
                }
        }
        bool ok=true;
        for (int v:targets) ok&=bool(ready[v]);
        for (int h:add) ready[h]=0;
        if (!ok) return {};
        fill_n(wanted.begin(),n,0);
        for (int h:add) wanted[h]=0;
        auto trace=[&](auto&& self,int v)->void {
            if (v<s || wanted[v]) return;
            wanted[v]=true;
            Pair e=recipe[v];
            self(self,e.a);
            self(self,e.b);
        };
        for (int v:targets) trace(trace,v);
        Graph g;
        auto emit=[&](auto&& self,int v)->void {
            if (v<s || !wanted[v]) return;
            wanted[v]=false;
            Pair e=recipe[v];
            self(self,e.a);
            self(self,e.b);
            g.push_back({u[v].value,u[e.a].value,u[e.b].value,e.op});
        };
        for (int v=s;v<n;++v) emit(emit,v);
        return g;
    }
public:
    Exclusion(const Puzzle& p,const Graph& g,Random& rng,SetMemory& memory,ExclusionStats& log)
        : Catalog(p,g,rng),recent(memory),stats(log) {
        index();
        for (int first=s;first<n && singles.empty();first+=64) block(first);
        stats.direct+=singles.size();
        stats.switches+=neutral.size();
    }

    Graph choose(int group,int pairBudget) {
        if (!singles.empty()) return reconstruct({singles[rng(singles.size())]},{});
        if (neutral.empty()) return {};
        rng.shuffle(neutral);
        // Every strict replacement by exactly one new value must be in
        // this list. Test at least up to the requested pair budget.
        int tests=0;
        for (auto [x,h]:neutral) {
            if (tests>=pairBudget) break;
            for (int y:extra[h].drops) if (y<x) {
                if (tests++>=pairBudget) break;
                ++stats.pairs;
                auto g=reconstruct({x,y},{h});
                if (!g.empty()) {++stats.paired; return g;}
            }
        }
        vector<int> drop,add;
        uint64_t key=initial;
        for (auto [x,h]:neutral) {
            uint64_t next=key^recent.key(u[x].value)^recent.key(u[h].value);
            if (recent.seen(next) || find(drop.begin(),drop.end(),x)!=drop.end() ||
                find(add.begin(),add.end(),h)!=add.end()) continue;
            drop.push_back(x);
            add.push_back(h);
            key=next;
            if (int(drop.size())>=group) break;
        }
        while (!drop.empty()) {
            auto g=reconstruct(drop,add);
            if (!g.empty()) {
                stats.grouped+=drop.size()>1;
                return g;
            }
            drop.pop_back();
            add.pop_back();
        }
        return {};
    }
    vector<pair<I,I>> witnesses() const {
        vector<pair<I,I>> out;
        if (!singles.empty()) {
            for (int v:singles) out.emplace_back(u[v].value,0);
        } else {
            for (auto [x,h]:neutral) out.emplace_back(u[x].value,u[h].value);
        }
        return out;
    }
};

inline Graph exclusion(const Puzzle& p,Graph seed,Random& rng,ExclusionStats& stats,
                       int epochs,int group,int pairs,int jumps,int restart,int pressure) {
    SetMemory memory;
    Graph best=seed;
    if (!rescue(p,best,rng,30000)) best.clear();
    Graph state=best.empty() ? seed : best;
    memory.add(memory.code(state));
    int stale=0;
    for (int i=0;i<epochs;++i) {
        if (restart && !best.empty() && ++stale>restart) {state=best; stale=0;}
        int count=1+rng(group);
        Graph g=Exclusion(p,state,rng,memory,stats).choose(count,pairs);
        if (jumps && (g.empty() || i%jumps==0)) {
            WalkStats log;
            g=Walk(p,g.empty() ? state : g,rng,6,log).run(1400,2,pressure);
        }
        if (g.empty()) continue;
        uint64_t code=memory.code(g);
        if (!best.empty() && g.size()>=best.size() && memory.seen(code)) continue;
        bool gain=best.empty() || g.size()<best.size();
        Network net(p,g);
        auto order=net.topo();
        bool ok=OrderSearch(net,p.regs).arrange(order,rng,gain ? 13 : 2);
        if (!ok && gain && !(i%6)) ok=Relocate(net,p.regs).run(order,rng,20000);
        if (!ok && net.peak(order)>p.regs+pressure) continue;
        state=net.export_order(order);
        memory.add(code);
        ++stats.accepted;
        if (ok && gain) {best=state; ++stats.wins; stale=0;}
    }
    return best;
}
} // namespace joint
