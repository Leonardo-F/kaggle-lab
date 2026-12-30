// v70: directional rotations in a live support DAG, interleaved with a
// multiple-choice replacement for a removable branch. Explicitly prefer
// alternative supports that open additional uses outside the current branch.
#define SANTA_USE_PIVOT
#include "../v63-search/pivot.cpp"
struct Spin : Pivot {
    using Pivot::Pivot;
    int child[MV]{},users[MV]{};
    int tabu[65536]{};
    vector<int> children;
    long long shortCuts=0,twists=0,spins=0,emitted=0;
    int hot=-1;
    void count(){
        auto &m=*e;
        memset(users,0,sizeof(users)); children.clear();
        for(int j=0;j<m.nal;++j) {
            int s=m.al[j],t=m.sup[s];
            if(t<0)continue;
            auto use=[&](int p){if(p!=s){child[p]=s;++users[p];}};
            use(m.ta[t]);if(m.tb[t]!=m.ta[t])use(m.tb[t]);use(m.tc[t]);
        }
        for(int j=0;j<m.nal;++j) {
            int s=m.al[j];
            if(m.removable(s)&&users[s]==1&&m.sup[s]>=0)children.push_back(s);
        }
    }
    int partner(int t,int a,int b){
        auto &m=*e;
        for(int s:{m.ta[t],m.tb[t],m.tc[t]})if(s!=a&&s!=b)return s;
        return b;
    }
    void improve(){
        auto &m=*e;
        if(m.cost()>=m.best)return;
        if(!m.closureOK(-1))throw runtime_error("open");
        m.onState();
        if(m.best<(int)best.size()){
            if(!verifyProgExact(parent,m.bestProg))throw runtime_error("illegal");
            best=m.bestProg;++wins;
            cerr<<"win steps="<<best.size()<<" tick="<<tick<<" t="<<now_sec()-start<<"\n";
        }
    }
    void spin(){
        auto &m=*e;
        count();if(children.empty())return;
        int p=children[rng(children.size())];
        for(int j=0;j<3;++j){
            int q=children[rng(children.size())];
            if(tabu[hid(m.val[p])]>tick || (hot>=0 && m.alive[hot] && m.sup[hot]>=0 && (child[q]==hot || q==hot)))p=q;
        }
        int x=child[p];
        int t=m.sup[x],z=m.sup[p];
        if(t<0||z<0)return;
        ++spins;
        // Reassociate a chain whenever two of its three leaves can support
        // a reciprocal arithmetic identity. Mix add/sub and multiply/divide.
        int a=partner(z,p,p), b=partner(z,p,a), c=partner(t,x,p);
        u64 w=0;double bestKey=-1e20;
        auto take=[&](u64 y,int anchor){
            if(y<=1||y==m.val[p]||y==m.val[x]||y>m.L||anchor==p)return;
            if(tabu[hid(y)]>tick&&rng(30))return;
            bool ok=false;
            Engine::inv(m.val[x],m.val[anchor],m.L,[&](u64 f){ok|=y==f;});
            if(!ok)return;
            int d=m.pt.cnt[m.pt.find(y)];
            if(d<2)return;
            int r=m.look(y);
            double score= rng.u()+min(d,8)*0.12+((r>=0)?2:0);
            if(score>bestKey){bestKey=score;w=y;}
        };
        if(c!=p){
            Engine::inv(m.val[a],m.val[c],m.L,[&](u64 y){take(y,b);});
            Engine::inv(m.val[b],m.val[c],m.L,[&](u64 y){take(y,a);});
        }
        // Try a wider change even where reassociation is possible.
        if(!w||rng(3)==0) {
            m.computeKClosure(x,p);
            if(!m.nk)return;
            int off=rng(m.nk);
            for(int j=0;j<m.nk;++j) {
                Engine::inv(m.val[x],m.kv[(off+j)%m.nk],m.L,[&](u64 y){
                    if(y<=1||m.look(y)>=0||tabu[hid(y)]>tick)return;
                    int d=m.pt.cnt[m.pt.find(y)];if(d<2)return;
                    double score=rng.u()+min(d,8)*0.12+0.15;
                    if(score>bestKey&&direct(y)) {bestKey=score;w=y;}
                });
                if(w && j>14)break;
            }
        }
        if(!w)return;
        int r=m.look(w);
        if(r>=0) {
            if(!m.tryRemove(p))return;
            m.commitRemove(p);++shortCuts;m.pruneZeroed(-1);hot=x;return;
        }
        // Use the active support to validate the edit before committing it.
        m.enumerate(w);
        int index=-1,n=0;
        for(int j=0;j<m.nrel;++j) {
            auto [u,v,k]=m.rel[j];
            if(k<4&&u!=x&&v!=x&&u!=p&&v!=p&&!rng(++n))index=j;
        }
        if(index<0)return;
        r=m.addLight(w);m.sup[r]=m.inc[r][index];m.posv[r]=m.posv[p];
        // r may have other derivations going through descendants. Reorient
        // both affected supports from the proved reachable set before deletion.
        int xt=-1;
        m.computeKClosure(x,p);
        if(m.vis[r]) {
            for(int u:m.inc[r]){
                int i=m.ta[u],j=m.tb[u],k=m.tc[u];
                auto have=[&](int v){return v==x||m.vis[v];};
                if((i==x||j==x||k==x)&&m.derives(u,x)&&have(i)&&have(j)&&have(k))xt=u;
            }
        }
        if(xt<0){m.delLight(r);return;}
        m.pairs<true>(w);tabu[hid(m.val[p])]=tick+12;
        m.delFull(p);m.buildSupport();
        if(!m.vis[x])throw runtime_error("rotation");
        ++twists;hot=r;
        if(m.inc[r].size()>=3||!rng(8)){int n=m.pruneAll(-1);if(n>0)++emitted;}
    }
    void run(){
        auto &m=*e;
        replayValueSet(parent,best,m.bestSet);
        m.best=best.size();m.bestProg=best;m.feasSet=m.bestSet;m.runDeadline=deadline;
        m.loadSet(m.bestSet);m.cfg.pHubCascade=0.10;m.cfg.pMultiExit=0.11;
        m.cfg.beamP=0.15;m.cfg.deepP=0.08;
        int loops=0;
        while(!expired()){
            m.coolingPhase=loops%107>61;
            m.cfg.cap=1+(loops%3==0);
            for(int j=0;j<100;++j){
                if(m.pt.used*5>m.pt.mask*3)m.rebuildPairs();
                ++tick;
                int action=rng(100);
                if(action<10)m.rebuildMove();
                else if(action<68)spin();
                else change(!m.coolingPhase && m.cost()<m.best+m.cfg.cap && !rng(5));
                if(m.cost()<m.best)improve();
            }
            m.pruneBitParallel(-1);improve();
            if(m.cost()==m.best&&m.initSchedule(false))m.feasSet=m.orderedSet();
            if(++loops%107==0&&m.cost()>m.best)m.loadSet(m.feasSet);
            if(loops%1049==0)m.loadSet(m.bestSet);
        }
        cerr<<"spins="<<spins<<" rotations="<<twists<<" old="<<shortCuts<<" frees="<<emitted
            <<" ticks="<<tick<<"\n";
    }
};
int main(int argc,char**argv){return cli<Spin>(argc,argv);}
