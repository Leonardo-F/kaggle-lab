// v67: amortise a synthesized value over two unrelated roots. Compile inverse
// circuits t -> w with up to three arithmetic nodes apiece. A match may pay
// for one or two new nodes before the branches diverge. Test the actual DAG.
#define SANTA_USE_PIVOT
#include "pivot.cpp"

struct Shared : Pivot {
    using Pivot::Pivot;
    struct Edge {int a,b,next;};
    struct Arm {
        int r,a,b,c,credit,next;
        u64 x,y;
    };
    struct Cell { u64 w; int edge,arm; bool deep; };
    struct Atom {u64 v;int a,b;};
    vector<Cell> ht;
    vector<Edge> edges;
    vector<Arm> arms;
    vector<Atom> atoms;
    vector<Mask> banned;
    vector<int> leaves;
    vector<Atom> freePairs;
    vector<u64> add;
    int hmask=0;
    u64 L;
    long long tours=0, roots=0, probes=0, alternatives=0, hits=0, coupled=0, deep=0, directCount=0, drift=0;
    int slot(u64 w) {
        int a=mix(w)&hmask;
        while(ht[a].w && ht[a].w!=w)a=(a+1)&hmask;
        return a;
    }
    template<class F> inline void inv(u64 x,u64 a,F f){
        Engine::inv(x,a,L,f);
    }
    bool supply(Cell &h,const Mask &cut) {
        for(int i=h.edge;i>=0;i=edges[i].next)
            if(!cut[edges[i].a]&&!cut[edges[i].b])return true;
        return false;
    }
    void seed(const Graph &g) {
        int n=g.n;
        int b=15;while((1<<b)<8*n*n)++b;
        hmask=(1<<b)-1;
        ht.assign(hmask+1,{0,-1,-1,false});
        edges.clear();arms.clear();atoms.clear();
        banned.assign(n,{});
        for(int i=0;i<n;++i)for(int j=0;j<=i;++j){
            auto emit=[&](u64 v){
                if(v<=1||g.idx.count(v))return;
                auto &h=ht[slot(v)];
                if(!h.w){h.w=v;atoms.push_back({v,i,j});}
                edges.push_back({i,j,h.edge});h.edge=edges.size()-1;
            };
            inv(g.v[i],g.v[j],emit);
            // inv filters product when the second input is 1; it is in g.
        }
        for(int r:g.roots) {
            auto &f=banned[r];f=g.drop(r,g.cone[r].size());
            for(int i=0;i<n;++i)if(g.anc[i][r])f.set(i);
            if(g.cone[r].size()<3)continue;
            for(int i=0;i<n;++i)if(!f[i])
                inv(g.v[r],g.v[i],[&](u64 w){
                    if(w>1&&!g.idx.count(w)){
                        auto &h=ht[slot(w)];h.w=w;h.deep=true;
                    }
                });
        }
    }
    bool clear(const Mask &f,const Arm &a){
        return !f[a.a]&&!f[a.b]&&!f[a.c];
    }
    // A and B specify a derivation of their root from w plus a few
    // intermediate results and old leaves. Exclude all circular supports.
    void join(const Graph&g,Cell &h,const Arm &a,const Arm &b){
        if(a.r==b.r||banned[a.r][b.r]||banned[b.r][a.r]||
           !clear(banned[a.r],b)||!clear(banned[b.r],a))return;
        ++hits;
        Mask f=banned[a.r]|banned[b.r];
        add.clear();
        if(!supply(h,f)) {
            if(a.credit+b.credit<=2)return;
            for(int i=0;i<g.n&&add.empty();++i)if(!f[i]){
                inv(h.w,g.v[i],[&](u64 w){
                    if(!add.empty()||w==h.w)return;
                    auto &q=ht[slot(w)];
                    if(q.w && supply(q,f))add.push_back(w);
                });
            }
            if(add.empty())return;
            ++deep;
        }
        add.push_back(h.w);
        for(auto w:{a.x,a.y,b.x,b.y})
            if(w&&find(add.begin(),add.end(),w)==add.end())add.push_back(w);
        auto erased=g.drop(a.r,g.cone[a.r].size())|g.drop(b.r,g.cone[b.r].size());
        if(erased.count()<=add.size())return;
        ++coupled;
        attempt(g,min(a.r,b.r),erased,add,"amortised");
    }
    void consider(const Graph&g,const Arm &a,u64 w) {
        ++probes;
        if(w<=1||w==a.x||w==a.y)return;
        auto &h=ht[slot(w)];
        if(!h.w)return;
        if(h.edge>=0&&a.credit>1&&supply(h,banned[a.r])){
            add={w};if(a.x)add.push_back(a.x);if(a.y)add.push_back(a.y);
            ++directCount;
            attempt(g,a.r,g.drop(a.r,g.cone[a.r].size()),add,"one-side");
        }
        int n=0;
        for(int k=h.arm;k>=0;k=arms[k].next){
            const auto &b=arms[k];
            if(b.r==a.r){
                if((b.x==a.x&&b.y==a.y&&b.a==a.a&&b.b==a.b&&b.c==a.c)||++n>=3)return;
            }else if(h.edge>=0 || a.credit+b.credit>=3)join(g,h,a,b);
        }
        ++alternatives;
        arms.push_back(a); arms.back().next=h.arm;h.arm=int(arms.size())-1;
    }
    void scan(const Graph &g,int r) {
        ++roots;
        int k=g.cone[r].size()-1;
        u64 t=g.v[r];
        leaves.clear();
        for(int i=0;i<g.n;++i)if(!banned[r][i])leaves.push_back(i);
        for(int i:leaves) inv(t,g.v[i],[&](u64 w){consider(g,{r,i,i,i,k,-1,0,0},w);});
        if(k<2)return;
        freePairs.clear();
        for(auto p:atoms)if(!banned[r][p.a]&&!banned[r][p.b]) {
            freePairs.push_back(p);
            inv(t,p.v,[&](u64 w){consider(g,{r,p.a,p.b,p.a,k-1,-1,p.v,0},w);});
        }
        for(int i:leaves)inv(t,g.v[i],[&](u64 x){
            if(x<=1||g.idx.count(x))return;
            for(int j:leaves)inv(x,g.v[j],[&](u64 w){consider(g,{r,i,j,i,k-1,-1,x,0},w);});
        });
        if(k<3)return;
        int top=min<int>(leaves.size(),g.n>155?8:28);
        int off=rng(leaves.size());
        for(int l=0;l<top && !expired();++l) {
            int i=leaves[(l+off)%leaves.size()];
            u64 a=g.v[i];
            inv(t,a,[&](u64 x){
                if(x<=1||g.idx.count(x))return;
                for(int j:leaves)inv(x,g.v[j],[&](u64 y){
                    if(y<=1||g.idx.count(y))return;
                    for(int q:leaves)inv(y,g.v[q],[&](u64 w){
                        consider(g,{r,i,j,q,k-2,-1,x,y},w);
                    });
                });
                for(auto p:freePairs)
                    inv(x,p.v,[&](u64 w){consider(g,{r,i,p.a,p.b,k-2,-1,x,p.v},w);});
            });
            for(auto p:freePairs) {
                inv(t,p.v,[&](u64 x){
                    if(x<=1||g.idx.count(x))return;
                    inv(x,a,[&](u64 w){consider(g,{r,i,p.a,p.b,k-2,-1,x,p.v},w);});
                });
                inv(a,p.v,[&](u64 x){
                    if(x<=1||g.idx.count(x))return;
                    inv(t,x,[&](u64 w){consider(g,{r,i,p.a,p.b,k-2,-1,x,p.v},w);});
                });
            }
        }
    }
    void run(){
        auto &m=*e;
        L=m.L;
        Puzzle p=parent;
        m.best=best.size();m.bestProg=best;m.runDeadline=deadline;
        replayValueSet(parent,best,m.bestSet);
        m.feasSet=m.bestSet;
        while(!expired()){
            ++tours;
            Graph g(p);seed(g);
            for(int r:g.roots) {
                if(expired()||best.size()<p.prog.size())break;
                scan(g,r);
            }
            if(expired())break;
            if(best.size()<(size_t)m.best) {
                m.best=best.size();m.bestProg=best;
                replayValueSet(parent,best,m.bestSet);
                m.feasSet=m.bestSet;p.prog=best;
            }
            m.loadSet(tours%13?m.feasSet:m.bestSet);
            for(int s=0;s<1300 && !expired();++s) {
                ++tick;
                if(m.pt.used*5>m.pt.mask*3)m.rebuildPairs();
                if(!rng(17))m.rebuildMove();
                else change(s<420 && m.cost()<=m.best && !rng(10));
                if((tick&127)==0)m.pruneBitParallel(-1);
                if(m.cost()<m.best)m.onState();
                if(m.best<(int)best.size()){
                    best=m.bestProg;p.prog=best;++wins;++drift;
                    cerr<<"drift win t="<<now_sec()-start<<" steps="<<best.size()<<"\n";
                }
            }
            Prog q;
            if(m.cost()<=m.best && m.schedule(q,2,4000,false,m.best) && verifyProgExact(parent,q)) {
                p.prog=q;replayValueSet(p,q,m.feasSet);
                if(q.size()<best.size()){best=q;m.bestProg=q;m.best=q.size();m.bestSet=m.feasSet;++wins;++drift;}
            }
        }
        cerr<<"tours="<<tours<<" roots="<<roots<<" probes="<<probes<<" alternatives="<<alternatives
            <<" hits="<<hits<<" coupled="<<coupled<<" deep="<<deep<<" direct="<<directCount<<" drift="<<drift<<"\n";
    }
};
int main(int argc,char**argv){return cli<Shared>(argc,argv);}
