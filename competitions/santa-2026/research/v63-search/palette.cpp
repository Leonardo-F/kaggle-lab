// v65. Compile sparse arithmetic relations once per local search epoch.
// Activating an operand updates only incident edges; the walk does not rebuild
// an all-pairs arithmetic table after each accepted swap.
#include "../v58-exchange/common.hpp"
using namespace lab;

struct Palette : Search {
    using Search::Search;
    struct Edge {int a,b,k;};
    struct Vertex {
        u64 w=0;
        int active=-1, count=0, pos=-1;
        vector<Edge> edges;
    };
    vector<Vertex> u;
    vector<int> ready;
    unordered_map<u64,int> where;
    int key[MV]{},mark[MV]{},epoch=0,cap=1;
    long long tested=0,accepted=0,pairs=0,bundles=0,up=0,drops=0,builds=0;
    vector<int> cand,drop,added;
    vector<pair<int,int>> undo;
    vector<u64> lane;
    int cut=0;
    void reserveValue(u64 v){
        if(v==0 || v>parent.L || where.count(v))return;
        where[v]=u.size();
        u.emplace_back();u.back().w=v;
    }
    void enable(int i) {
        auto &z=u[i];
        if(z.pos<0 && z.count>=2 && z.active<0) {
            z.pos=ready.size();ready.push_back(i);
        }
    }
    void disable(int i) {
        auto &z=u[i];
        if(z.pos>=0) {
            int b=ready.back(); ready[z.pos]=b; u[b].pos=z.pos;
            ready.pop_back(); z.pos=-1;
        }
    }
    template<int delta> void bump(int i){
        auto &z=u[i];z.count+=delta;
        if(delta==1 && z.count==2)enable(i);
        if(delta==-1 && z.count==1)disable(i);
    }
    template<int delta> void notify(int i) {
        // For a+a=c, availability of a alone creates c. A live c is only
        // an extra incidence at a; it cannot create the missing operand.
        for(auto [a,b,k]:u[i].edges){
            if(k>=4){bump<delta>(b);continue;}
            if(a==b){bump<delta>(a);continue;}
            if(u[a].active>=0)bump<delta>(b);
            if(u[b].active>=0)bump<delta>(a);
        }
    }
    void activate(int i,int slot) {
        disable(i);u[i].active=slot;key[slot]=i;notify<1>(i);
    }
    void erase(int s) {
        int i=key[s];
        if(u[i].active!=s || !e->alive[s] || e->look(u[i].w)!=s)throw runtime_error("stale erase");
        notify<-1>(i);u[i].active=-1;
        enable(i);e->delLight(s);
    }
    void link(int a,int b,int c,int type){
        // a+b=c (type 0), a*b=c (type 2)
        if(a==c || b==c)return;
        u[c].edges.push_back({a,b,type+1});
        if(a==b)u[a].edges.push_back({-1,c,4+type/2});
        else {
            u[a].edges.push_back({b,c,type});
            u[b].edges.push_back({a,c,type});
        }
    }
    void compile() {
        auto &m=*e;
        ++builds;
        u.clear();where.clear();ready.clear();
        u.reserve(2048);where.reserve(4096);
        for(int i=0;i<m.nal;++i)reserveValue(m.av[i]);
        int n=u.size(), budget=max(360,n*6);
        for(u64 w:m.pt.cand3)if((int)u.size()<budget)reserveValue(w);
        if(!m.pt.cand2.empty()) {
            int j=rng(m.pt.cand2.size());
            for(int k=0;k<(int)m.pt.cand2.size() && (int)u.size()<budget;++k) {
                reserveValue(m.pt.cand2[j]);
                if (++j>=(int)m.pt.cand2.size())j=0;
            }
        }
        // Extra unknowns coupled in pairs at live outputs. Each of these
        // needs just one old pair, so is invisible to a pure count>=2 walk.
        cut=u.size();
        for(int k=0;k<n*35 && (int)u.size()<cut+n*2;++k){
            u64 x=m.av[rng(n)], a=m.av[rng(n)],b=m.av[rng(n)];
            if(!rng(2) && !m.targetSlots.empty()) x=m.val[m.targetSlots[rng(m.targetSlots.size())]];
            Engine::inv(a,b,m.L,[&](u64 p){
                if(p<=1 || m.look(p)>=0)return;
                Engine::inv(x,p,m.L,[&](u64 q){
                    if(q<=1||q==p||m.look(q)>=0||!m.pt.cnt[m.pt.find(q)])return;
                    reserveValue(p);reserveValue(q);
                });
            });
        }
        // Sparse palette. Avoid an overly dense quadratic table for values
        // outside the starting closure by probing each result only once.
        for(int i=0;i<(int)u.size();++i) {
            u64 a=u[i].w;
            for(int j=0;j<=i;++j){
                u64 b=u[j].w;
                auto f=where.find(a+b);if(f!=where.end())link(i,j,f->second,0);
                if(a>1 && b>1 && (u128)a*b<=m.L) {
                    auto h=where.find(a*b);if(h!=where.end())link(i,j,h->second,2);
                }
            }
        }
        for(int i=0;i<n;++i)activate(i,m.al[i]);
    }
    void parents(int y) {
        auto &m=*e;
        int t=m.sup[y];
        if(t<0)return;
        for(int p:{m.ta[t],m.tb[t],m.tc[t]})
            if(p!=y && m.removable(p) && mark[p]!=epoch) {
                mark[p]=epoch;cand.push_back(p);
            }
    }
    bool put(int i) {
        auto &m=*e;
        auto &z=u[i];
        if(z.active>=0 || z.count==0 || z.w==1)return false;
        m.nrel=0;
        int support=-1,n=0;
        for(auto [a,b,k]:z.edges) {
            int x=(k>=4?-1:u[a].active),y=u[b].active;
            if(y<0 || (k<4&&x<0))continue;
            if(k<4 && !rng(++n))support=m.nrel;
            m.rel[m.nrel++]={x,y,k};
        }
        if(support<0)return false;
        if(m.look(z.w)>=0)throw runtime_error("duplicate");
        int s=m.addLight(z.w);
        if((int)m.inc[s].size()!=m.nrel)throw runtime_error("missing relation");
        m.sup[s]=m.inc[s][support];
        m.posv[s]=m.posv[m.rel[support].z]+0.001;
        z.active=s; key[s]=i;
        mark[s]=epoch;added.push_back(s);
        return true;
    }
    void undoTrial() {
        auto &m=*e;
        for(auto it=undo.rbegin();it!=undo.rend();++it)m.sup[it->first]=it->second;
        for(int p:drop)m.gone[p]=m.lost[p]=false;
        for(auto it=added.rbegin();it!=added.rend();++it){
            int s=*it;u[key[s]].active=-1;m.delLight(s);
        }
    }
    bool change(int i,int j,bool climb) {
        ++tested;
        auto &m=*e;
        ++epoch;added.clear();cand.clear();drop.clear();undo.clear();
        if(!put(i))return false;
        if(j>=0&&!put(j)){undoTrial();return false;}
        for(int s:added)for(int t:m.inc[s]){
            int a=m.ta[t],b=m.tb[t],c=m.tc[t];
            if(a!=b){if(a!=s)parents(a);if(b!=s)parents(b);}
            if(c!=s)parents(c);
        }
        for(int q=0;q<(int)cand.size();++q) {
            int pick=q+rng(cand.size()-q);
            swap(cand[q],cand[pick]);
            int p=cand[q];
            if(!m.alive[p] || m.gone[p])throw runtime_error("unavailable parent");
            if(m.crit[p] || !m.tryRemove(p)) continue;
            for(auto [y,t]:m.ns) {
                undo.emplace_back(y,m.sup[y]); parents(y);m.sup[y]=t;
            }
            parents(p);
            drop.push_back(p);m.lost[p]=m.gone[p]=true;
        }
        int delta=int(added.size())-int(drop.size());
        if(delta>int(climb)) {undoTrial();return false;}
        // Apply the two membership changes in sequence to count the linking
        // triple exactly once, while keeping the incidence transaction atomic.
        for(int s:added)u[key[s]].active=-1;
        for(int s:added)activate(key[s],s);
        for(int s:drop){m.lost[s]=m.gone[s]=false;erase(s);}
        ++accepted;if(j>=0)++pairs;
        if(delta>0)++up;
        if(delta<0)++drops;
        return true;
    }
    void prune(){
        auto &m=*e;
        vector<int> del;
        for(;;){
            m.removableAll(-1,del);
            if(del.empty())break;
            erase(del[rng(del.size())]);
        }
        m.buildSupport();
    }
    void pairChoice(bool climb){
        int i=rng(u.size());
        if(u[i].active>=0||!u[i].count ||u[i].edges.empty())return;
        auto &z=u[i];
        int off=rng(z.edges.size());
        int n=min<int>(z.edges.size(),16);
        for(int l=0;l<n;++l){
            auto [a,b,k]=z.edges[off];if(++off==(int)z.edges.size())off=0;
            if(k>=4||a==b)continue;
            if(u[a].active>=0)swap(a,b);
            if(u[b].active<0 ||u[a].active>=0 || u[a].count<=0)continue;
            ++bundles;
            if(change(i,a,climb))break;
        }
    }
    void check(){
        auto &m=*e;
        if(!m.closureOK(-1))throw runtime_error("lost graph");
        for(auto &p:u) {
            int n=0;
            for(auto [a,b,k]:p.edges)if(k<0||k>5)throw runtime_error("relation kind");
            for(auto [a,b,k]:p.edges)
                if(u[b].active>=0 && (k>=4 || u[a].active>=0))++n;
            if(n!=p.count || ((p.pos>=0)!=(n>=2&&p.active<0)))
                throw runtime_error("edge counter");
        }
    }
    void record(){
        auto &m=*e;
        if(m.cost()>m.best)return;
        if(m.cost()<m.best) {
            check();
            Prog out;
            if(m.schedule(out,4,12000,false,m.best-1) && verifyProgExact(parent,out)) {
                m.best=out.size();m.bestProg=out;best=out;m.bestSet=m.orderedSet();
                ++wins;
                cerr<<"win epoch="<<builds<<" steps="<<m.best<<" t="<<now_sec()-start<<"\n";
            }
        }
        if(m.initSchedule(false))lane=m.orderedSet();
    }
    void run(){
        auto &m=*e;
        m.bestProg=best;m.best=best.size();
        replayValueSet(parent,best,m.bestSet);
        lane=m.bestSet;
        while(!expired()) {
            m.loadSet(lane);compile();
            if(builds==1)check();
            cap=1+rng(2);
            int jumps=0;
            long long previous=accepted;
            for(int i=0;i<90000 && !ready.empty();++i) {
                bool climb=(i<53000 && m.cost()<m.best+cap && !rng(260));
                if(!rng(4))pairChoice(climb);
                else change(ready[rng(ready.size())],-1,climb);
                if(!(i&511)){
                    if(expired())break;
                    prune();
                    if(m.cost()<=m.best) {
                        record();++jumps;
                    }
                    if(accepted-previous>3500 && m.cost()<=m.best)break;
                }else if(m.cost()<m.best)record();
            }
            check();
            if(builds%11==0 || jumps==0)lane=m.bestSet;
        }
        cerr<<"epochs="<<builds<<" proposed="<<tested<<" accepted="<<accepted<<" bundled="<<bundles
            <<" pairs="<<pairs<<" climbs="<<up<<" drops="<<drops<<"\n";
    }
};
int main(int argc,char**argv){return cli<Palette>(argc,argv);}
