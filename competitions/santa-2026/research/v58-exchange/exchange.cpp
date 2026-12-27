// Jointly spend neutral changes on distinct roots. The extra operand stored in
// an atom can only be used together with its complete generating exchange.
#include "common.hpp"
using namespace lab;

struct Step {
    u64 v;
    int a,b;
};

struct Pairs {
    vector<Step> tab, list;
    size_t mask;
    int shift;
    vector<u64> bits;
    void init(int n) {
        shift=63;
        while ((1ULL << (64-shift)) < 3ULL*n*n) --shift;
        mask=(1ULL<<(64-shift))-1;
        tab.assign(mask+1,{0,0,0});
        bits.assign((mask+1)/4+1,0);
        list.clear();
    }
    void add(u64 x,int a,int b) {
        u64 h=hsh(x);
        size_t i=h>>shift;
        bits[i>>2]|=1ULL<<((h>>(shift-4))&63);
        while(tab[i].v && tab[i].v!=x) i=(i+1)&mask;
        if(!tab[i].v) {
            tab[i]={x,a,b};
            list.push_back(tab[i]);
        }
    }
    inline const Step* get(u64 x) const {
        u64 h=hsh(x);
        size_t i=h>>shift;
        if (!((bits[i>>2]>>((h>>(shift-4))&63))&1ULL)) return nullptr;
        while(tab[i].v) {
            if(tab[i].v==x) return &tab[i];
            i=(i+1)&mask;
        }
        return nullptr;
    }
};

struct Patch {
    Mask drop, roots, need;
    vector<u64> extra;
    void append(u64 x) {
        if (find(extra.begin(),extra.end(),x)==extra.end()) extra.push_back(x);
    }
};

struct Solver : Search {
    using Search::Search;
    vector<Patch> atom;
    vector<u64> val;
    unordered_set<u64> known;
    vector<Mask> dead;
    Pairs pairs;
    int limit=1350;
    long long offers=0, compatible=0;
    bool changed=false;

    // For both forward and reverse search, a+b=c and a*b=c give the same
    // unordered set of values reachable from the two known entries.
    template<class F>
    inline void gen(u64 x,u64 y,F f) {
        if (x+y<=parent.L) f(x+y);
        if (x>y) f(x-y); else if (x<y) f(y-x);
        if (x>1 && y>1 && (u128)x*y<=parent.L) f(x*y);
        if (x<y) swap(x,y);
        if (y>1 && x%y==0) f(x/y);
    }

    void rebuild(int n) {
        pairs.init(n);
        for (int i=0;i<n;++i) for(int j=0;j<=i;++j) {
            // Skip pairs of incompatible alternatives.
            if (i>=initial && j>=initial && (atom[i].drop & atom[j].drop).any()
                && atom[i].roots!=atom[j].roots) continue;
            gen(val[i],val[j],[&](u64 x) {
                if (!base.count(x)) pairs.add(x,i,j);
            });
        }
    }

    int initial=0;
    unordered_set<u64> base;

    void offer(const Graph& g,int r,initializer_list<int> leaves,
               initializer_list<u64> made,bool expand,const char *tag) {
        if (changed || (expand && (int)val.size()>=limit)) return;
        ++offers;
        Patch p;
        for (int i:leaves) {
            auto &q=atom[i];
            if (q.need[r] || q.roots[r] || q.drop[r]) return;
            p.need|=q.need;
            if(i>=initial) {
                p.roots|=q.roots; p.drop|=q.drop;
                for (u64 x:q.extra) p.append(x);
            }
        }
        if ((p.need&p.drop).any()) return;
        p.roots.set(r);
        p.drop|=dead[r]&~p.need;
        if ((p.drop&p.roots).any()) return;
        for(u64 v:made) {
            if (v==g.v[r] || base.count(v)) return;
            p.append(v);
        }
        int diff=int(p.drop.count())-int(p.extra.size());
        if (diff<0) return;
        ++compatible;
        if (diff>0) {
            changed=attempt(g,r,p.drop,p.extra,tag);
        } else if(expand) {
            for (u64 x:made) if (known.insert(x).second) {
                val.push_back(x); atom.push_back(p);
            }
        }
    }

    void two(const Graph&g,int r,int n,bool expand) {
        u64 x=g.v[r];
        for (int i=0;i<n;++i) {
            if(atom[i].need[r]) continue;
            gen(x,val[i],[&](u64 y){
                if(auto m=pairs.get(y)) offer(g,r,{m->a,m->b,i},{y},expand,"two");
            });
        }
    }

    void three(const Graph&g,int r,int n,bool expand) {
        u64 x=g.v[r];
        for (int i=0; i<n; ++i) {
            if(atom[i].need[r]) continue;
            gen(x,val[i],[&](u64 y){
                if(base.count(y)) return;
                for(int j=0;j<n;++j) {
                    gen(y,val[j],[&](u64 z){
                        if(auto m=pairs.get(z))
                            offer(g,r,{i,j,m->a,m->b},{z,y},expand,"chain3");
                    });
                }
            });
        }
        for (auto [a,i,j]:pairs.list) gen(x,a,[&](u64 b){
            if(b<a) return;
            if(auto m=pairs.get(b)) offer(g,r,{i,j,m->a,m->b},{a,b},expand,"fork3");
        });
    }

    // Meet two 1-step expressions after moving a third operand across root.
    void four(const Graph&g,int r,int n,bool expand) {
        u64 x=g.v[r];
        for (int i=0;i<n && !changed;++i) {
            if (atom[i].need[r]) continue;
            gen(x,val[i],[&](u64 y){
                if (base.count(y) || expired()) return;
                for (auto [a,j,k]:pairs.list) gen(y,a,[&](u64 b){
                    if(b<a) return;
                    if (auto m=pairs.get(b))
                        offer(g,r,{i,j,k,m->a,m->b},{a,b,y},expand,"fork4");
                });
            });
        }
    }

    void pass(const Graph &g) {
        changed=false;
        val=g.v;
        initial=g.n;
        known.clear(); known.insert(val.begin(),val.end());
        base=known;
        atom.assign(g.n,{}); dead.assign(g.n,{});
        for(int i=0;i<g.n;++i) atom[i].need=g.anc[i];
        for(int r:g.roots) dead[r]=g.drop(r,g.cone[r].size());
        for (int layer=0;layer<3;++layer) {
            int n=val.size();
            rebuild(n);
            bool expand=n<limit && layer<2;
            for(int r:g.roots) {
                two(g,r,n,expand);
                if(changed||expired()) return;
            }
            for(int r:g.roots) {
                if (g.cone[r].size()<(expand?3:4)) break;
                three(g,r,n,expand);
                if(changed||expired()) return;
            }
            cerr<<"layer="<<layer<<" n="<<n<<" next="<<val.size()<<" pairs="<<pairs.list.size()
                <<" offers="<<offers<<" compatible="<<compatible<<" t="<<now_sec()-start<<"\n";
            if (val.size()==(size_t)n) break;
        }
        int n=val.size();
        for(int r:g.roots) {
            if(g.cone[r].size()<5) break;
            four(g,r,n,false);
            if(changed || expired()) return;
        }
    }
    void run(){
        do {
            Puzzle p=parent; p.prog=best;
            Graph g(p);
            pass(g);
        } while(changed && !expired());
        cerr<<"atoms="<<val.size()<<" offers="<<offers<<" compatible="<<compatible<<"\n";
    }
};

int main(int argc,char**argv){ return cli<Solver>(argc,argv); }
