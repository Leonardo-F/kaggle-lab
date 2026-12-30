// v76. Partition a solution into mandatory targets, shared operands and
// private arithmetic trees. Give every tree its own budget, compile alternative
// derivations and jointly reselect the trees by acyclic reachability.
#define SANTA_USE_GUIDE
#include "guide.cpp"
struct Skeleton: Search {
    using Search::Search;
    struct Recipe { Mask deps;vector<u64> nodes; };
    struct Atom {u64 w;int a,b,next;};
    struct Slot {u64 w=0;int first=-1;};
    vector<Slot> table;
    vector<Atom> atoms;
    vector<Recipe> ways[384];
    int price[384]{},selection[384]{};
    vector<int> roots,leaves,eligible;
    Mask core,initial;
    u64 L;
    int mask;
    long long builds=0,formulas=0,visits=0,complete=0,diverse=0,longer=0,sized=0,originalWins=0;
    int slot(u64 v){
        int i=mix(v)&mask;
        while(table[i].w && table[i].w!=v)i=(i+1)&mask;
        return i;
    }
    void split(const Graph &g){
        ++builds;
        core=g.target;initial.reset();roots.clear();leaves.clear();eligible.clear();
        int splitRate=rng(4)==0?4:0;
        for(int i=0;i<g.n;++i){
            ways[i].clear();
            if(i<g.starts){core.set(i);initial.set(i);}
            if(g.refs[i]>1 || (splitRate && !rng(splitRate)))core.set(i);
            if(core[i]) {
                leaves.push_back(i);
                if(i>=g.starts) {
                    roots.push_back(i);
                    if(!g.target[i])eligible.push_back(i);
                }
            }
        }
        for(int r:roots) {
            Recipe old;
            Mask used;
            auto collect=[&](auto &&self,int x)->void{
                if(core[x]){old.deps.set(x);return;}
                if(used[x])return;
                used.set(x);
                self(self,g.a[x]);self(self,g.b[x]);old.nodes.push_back(g.v[x]);
            };
            collect(collect,g.a[r]);collect(collect,g.b[r]);
            price[r]=old.nodes.size();
            ways[r].push_back(std::move(old));
        }
        int b=10,n=leaves.size();
        while((1<<b)<6*n*n)++b;
        mask=(1<<b)-1;table.assign(mask+1,{});atoms.clear();
        for(int i:leaves)for(int j:leaves){
            if(j>i)break;
            Engine::inv(g.v[i],g.v[j],L,[&](u64 w){
                if(w<=1)return;
                auto it=g.idx.find(w);
                if(it!=g.idx.end()&&core[it->second])return;
                auto &s=table[slot(w)];
                atoms.push_back({w,i,j,s.first});s.w=w;s.first=atoms.size()-1;
            });
        }
    }
    void add(int r,Mask deps,initializer_list<u64> vals) {
        if(deps[r])return;
        auto &a=ways[r];
        for(auto &z:a) {
            if(z.deps==deps&&z.nodes.size()<=vals.size())return;
        }
        if(a.size()>=32 && int(vals.size())>=price[r])return;
        ++formulas;
        if(int(vals.size())>price[r])++longer;
        a.push_back({deps,vector<u64>(vals)});
    }
    void enumerate(const Graph &g,int r){
        int budget=price[r]+1;
        u64 target=g.v[r];
        auto hit=[&](u64 w,int a,int b,int c,u64 x,u64 y){
            if(w<=1||w==x||w==y||w==target)return;
            auto &s=table[slot(w)];
            if(!s.w)return;
            for(int j=s.first;j>=0;j=atoms[j].next){
                auto &v=atoms[j];
                if(v.a==r||v.b==r)continue;
                Mask dep;dep.set(a);dep.set(b);dep.set(c);dep.set(v.a);dep.set(v.b);
                if(y)add(r,dep,{w,y,x});
                else if(x)add(r,dep,{w,x});
                else add(r,dep,{w});
            }
        };
        for(int a:leaves)if(a!=r) {
            Engine::inv(target,g.v[a],L,[&](u64 x){
                auto i=g.idx.find(x);
                if(i!=g.idx.end()&&core[i->second]){
                    Mask dep;dep.set(a);dep.set(i->second);add(r,dep,{});return;
                }
                hit(x,a,a,a,0,0);
            });
        }
        if(budget<2||ways[r].size()>28)return;
        int n=leaves.size(),off=rng(n);
        int steps=budget>=3?n:min(n,18);
        for(int j=0;j<steps;++j){
            int a=leaves[(off+j)%n];if(a==r)continue;
            Engine::inv(target,g.v[a],L,[&](u64 x){
                if(x<=1||x==target)return;
                for(int b:leaves)if(b!=r){
                    Engine::inv(x,g.v[b],L,[&](u64 y){
                        hit(y,a,b,b,x,0);
                        if(price[r]<2||y<=1||ways[r].size()>26||j>4)return;
                        int beg=rng(n),times=price[r]>=3?n:min(5,n);
                        for(int l=0;l<times;++l){
                            int c=leaves[(beg+l)%n];if(c==r)continue;
                            Engine::inv(y,g.v[c],L,[&](u64 w){hit(w,a,b,c,x,y);});
                        }
                    });
                }
            });
            if(ways[r].size()>=30||expired())break;
        }
        if(atoms.empty()||expired())return;
        int limit=budget>=3?int(atoms.size()):min<int>(atoms.size(),1400);
        int start=rng(atoms.size());
        for(int j=0;j<limit && ways[r].size()<30;++j){
            auto &v=atoms[(start+j)%atoms.size()];
            if(v.a==r||v.b==r)continue;
            Engine::inv(target,v.w,L,[&](u64 w){hit(w,v.a,v.b,v.a,v.w,0);});
        }
    }
    virtual void alternate(const Graph &,const vector<u64>&,int){}
    void choose(const Graph &g,int forbid,int bonus){
        ++visits;
        Mask have=initial;
        int debt=0;
        for(;;){
            bool changed;
            do{
                changed=false;
                for(int r:roots)if(!have[r]&&r!=forbid){
                    int chosen=-1,k=price[r]+1,n=0;
                    auto &a=ways[r];
                    for(int i=0;i<(int)a.size();++i) {
                        int w=a[i].nodes.size();
                        if(w>price[r]||w>k||(a[i].deps&~have).any())continue;
                        if(w<k){n=0;k=w;}
                        if(!rng(++n))chosen=i;
                    }
                    if(chosen>=0){selection[r]=chosen;have.set(r);changed=true;}
                }
            }while(changed);
            if((g.target&~have).none())break;
            if(debt>=bonus)return;
            int rr=-1,ii=-1,count=0;
            for(int r:roots)if(r!=forbid&&!have[r]){
                auto &a=ways[r];
                for(int i=1;i<(int)a.size();++i)
                    if(int(a[i].nodes.size())==price[r]+1&&(a[i].deps&~have).none()&&!rng(++count)){
                        rr=r;ii=i;
                    }
            }
            if(rr<0)return;
            selection[rr]=ii;have.set(rr);++debt;
        }
        ++complete;
        vector<u64> z;
        Mask used=initial;
        int changes=0;
        auto restore=[&](auto &&self,int x)->void{
            if(used[x])return;
            used.set(x);
            auto &a=ways[x][selection[x]];
            changes+=selection[x]!=0;
            for(int i:leaves)if(a.deps[i])self(self,i);
            z.insert(z.end(),a.nodes.begin(),a.nodes.end());
            z.push_back(g.v[x]);
        };
        for(int r:roots)if(g.target[r])restore(restore,r);
        if(!changes)return;
        ++diverse;
        if(z.size()>=best.size()){
            unordered_set<u64> seen;
            z.erase(remove_if(z.begin(),z.end(),[&](u64 w){return !seen.insert(w).second;}),z.end());
        }
        if(z.size()<=best.size()+2)alternate(g,z,forbid);
        if(z.size()>=best.size())return;
        ++sized;
        attempt(z,"private-trees",forbid);
    }
    void run(){
        L=parent.L;Puzzle p=parent;
        while(!expired()){
            Graph g(p);split(g);
            int off=rng(roots.size());
            for(int i=0;i<(int)roots.size();++i){
                if(expired())break;
                enumerate(g,roots[(off+i)%roots.size()]);
            }
            for(int j=0;j<6&&!expired();++j){
                for(int i=roots.size();i>1;--i)swap(roots[i-1],roots[rng(i)]);
                choose(g,-1,0);
                for(int r:eligible){
                    choose(g,r,1+price[r]+(j>1));
                    if(expired())break;
                }
            }
            double left=deadline-now_sec();
            if(left<0.001)break;
            if(builds%7==0||p.prog.size()>best.size())p.prog=best;
            Guide walk(p,rng.next(),min(0.026,left),"");
            walk.run();
            if(walk.best.size()<best.size()){
                best=walk.best;++wins;++originalWins;
            }
            p.prog=best;
            if(walk.e->feasSet.size()<=best.size()&&!expired()){
                auto &m=*walk.e;m.loadSet(m.feasSet);
                Prog q;
                if(m.schedule(q,2,1400,false,best.size())&&verifyProgExact(parent,q)){
                    p.prog=q;
                    if(q.size()<best.size()){best=q;++wins;++originalWins;}
                }
            }
        }
        cerr<<"builds="<<builds<<" formulas="<<formulas<<" extra="<<longer<<" searches="<<visits
            <<" feasible="<<complete<<" distinct="<<diverse<<" shorter="<<sized<<" walk="<<originalWins<<"\n";
    }
};
#ifndef SANTA_USE_SKELETON
int main(int argc,char**argv){return cli<Skeleton>(argc,argv);}
#endif
