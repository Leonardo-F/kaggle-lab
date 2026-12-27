// v66: temporarily allow one unsupported vertex. Move that obligation through
// the blocked component while the other vertices exchange their supports.
#define SANTA_USE_PIVOT
#include "pivot.cpp"
struct Gate : Pivot {
    using Pivot::Pivot;
    long long probes=0, paths=0, turned=0, settled=0, cheap=0, bestDebt=0;
    vector<u64> anchor;
    void lend(int x){
        auto &m=*e;
        if(m.fre(x))throw runtime_error("bad loan");
        if(m.deg[x]==1)m.critAdd(m.sole(x),x,-1);
        m.isS[x]=true;m.startSlots.push_back(x);++m.nStart;
        m.sup[x]=-1;
    }
    void release(int x){
        auto &m=*e;
        if(m.startSlots.back()!=x || !m.alive[x])throw runtime_error("lost loan");
        m.startSlots.pop_back();--m.nStart;m.isS[x]=false;
        if(m.deg[x]==1)m.critAdd(m.sole(x),x,1);
    }
    int gateway(int x) {
        auto &m=*e;
        vector<int> pool;
        for(int j=0;j<m.nal;++j){
            int y=m.al[j];
            if(y!=x&&!m.vis[y])pool.push_back(y);
        }
        for(int j=0;j<6&&!pool.empty();++j){
            int i=rng(pool.size()),y=pool[i]; pool[i]=pool.back();pool.pop_back();
            lend(y);bool ok=m.closureOK(-1);release(y);
            if(ok){++turned;return y;}
        }
        return x;
    }
    void remember(){
        auto &m=*e;
        if(m.cost()<m.best){
            if(!m.closureOK(-1))throw runtime_error("invalid closure");
            m.onState();
            if(m.best<(int)best.size()){
                if(!verifyProgExact(parent,m.bestProg))throw runtime_error("invalid program");
                best=m.bestProg;++wins;
                cerr<<"win steps="<<best.size()<<" t="<<now_sec()-start<<" loans="<<paths<<"\n";
            }
        }
        if(m.cost()<=m.best && m.initSchedule(false))m.feasSet=m.orderedSet();
    }
    void room(){
        auto &m=*e;
        if(m.pt.used*5>m.pt.mask*3)m.rebuildPairs();
        ++tick;
    }
    void borrow() {
        auto &m=*e;
        int x=-1;
        for(int i=0;i<12;++i){
            int a=m.al[rng(m.nal)];
            if(m.fre(a)||m.sup[a]<0)continue;
            int t=m.sup[a];
            for(int y:{m.ta[t],m.tb[t],m.tc[t]})
                if(y!=a && m.removable(y) && m.crit[y]<=1)x=a;
            if(x>=0)break;
        }
        if(x<0)return;
        ++probes;
        anchor.clear();
        for(int i=0;i<m.nal;++i)if(!m.isS[m.al[i]])anchor.push_back(m.av[i]);
        lend(x);
        if(!m.pruneAll(-1)) {release(x);m.buildSupport();return;}
        ++paths;
        int rounds=3+rng(7);
        for(int r=0;r<rounds;++r) {
            int limit=r==0?5+rng(10):10+rng(25);
            for(int j=0;j<limit;++j) {
                room();
                change(m.cost()+1<m.best && rng(10)==0);
            }
            release(x);
            m.computeKClosure(-1,-1);
            if(m.nk==m.nal){++settled; ++cheap;m.buildSupport();m.pruneAll(-1);remember();return;}
            int budget=m.best-m.cost();
            if(budget>0)++bestDebt;
            if(rng(3))x=gateway(x);
            room();
            int allowance=budget+(r+1==rounds && rng(5)==0);
            if(allowance>0 && repair(x,min(3,allowance),false)){
                for(u64 w:extras){m.addFull(w);m.posv[m.look(w)]=m.posv[x]-0.1;}
                if(!m.closureOK(-1))throw runtime_error("invalid repair");
                m.buildSupport();m.pruneAll(-1);
                ++settled;remember();return;
            }
            if(expired()||r+1==rounds)break;
            lend(x);m.buildSupport();m.pruneAll(-1);
        }
        m.loadSet(anchor);
    }
    void run(){
        auto &m=*e;
        if(!replayValueSet(parent,best,m.bestSet))throw runtime_error("input");
        m.feasSet=m.bestSet;m.loadSet(m.bestSet);
        m.best=best.size();m.bestProg=best;m.runDeadline=deadline;
        m.cfg.pHubCascade=0.06;m.cfg.pMultiExit=0.05;
        int cycle=0;
        while(!expired()){
            m.cfg.cap=1+((cycle>>7)&1);
            m.coolingPhase=(cycle&127)>=90;
            for(int j=0;j<25;++j) {
                room();
                if(!rng(9))m.rebuildMove();
                else change(!m.coolingPhase && m.cost()<m.best+1 && !rng(12));
                if(m.cost()<m.best)remember();
            }
            if(cycle%4==0)m.pruneBitParallel(-1);
            remember();
            if(m.cost()<=m.best)borrow();
            if(++cycle%128==0 && m.cost()>m.best)m.loadSet(m.feasSet);
            if(cycle%2048==0)m.loadSet(m.bestSet);
        }
        cerr<<"probes="<<probes<<" loans="<<paths<<" shifted="<<turned<<" discharged="<<settled
            <<" zero="<<cheap<<" credit="<<bestDebt<<" ticks="<<tick<<"\n";
    }
};
int main(int argc,char**argv){return cli<Gate>(argc,argv);}
