// v75: retire a shared value one user at a time. An alternative path must
// avoid the selected hub as well as its still-dependent region. Other users
// keep the actual hub until a succession of edits makes it disposable.
#define SANTA_USE_GUIDE
#include "guide.cpp"
struct Retire : Guide {
    using Guide::Guide;
    int vlist[MV]{},degree[MV]{};
    bool directUse[MV]{};
    long long pushes=0,passes=0,spent=0,reduced=0,partial=0,evicted=0,trials=0;
    int choose(){
        auto &m=*e;
        int top=-1;
        double rank=-1e5;
        for(int j=0;j<16;++j){
            int p=m.al[rng(m.nal)];
            if(!m.removable(p)||m.crit[p]>4)continue;
            int uses=0;
            for(int t:m.inc[p])
                for(int s:{m.ta[t],m.tb[t],m.tc[t]})if(s!=p&&m.sup[s]==t)++uses;
            if(uses<2||uses>5)continue;
            double w=rng.u()+0.3*(uses==2)+0.1*(m.crit[p]<=1);
            if(w>rank){rank=w;top=p;}
        }
        return top;
    }
    bool shift(int p,bool extra) {
        auto &m=*e;
        ++trials;
        m.computeKClosure(p,-1);
        int lost=m.nal-m.nk;
        if(lost<=1||lost>m.nal*3/4)return false;
        memset(directUse,0,sizeof(directUse));
        memset(degree,0,sizeof(degree));
        int n=0;
        for(int i=0;i<m.nal;++i){
            int y=m.al[i];
            if(y==p||m.vis[y])continue;
            vlist[n++]=y;
            int t=m.sup[y];
            if(t<0)continue;
            for(int u:{m.ta[t],m.tb[t],m.tc[t]})if(u!=y){
                directUse[y]|=u==p;
                ++degree[u];
            }
        }
        if(n==0)return false;
        int x=-1;double score=-1e10;
        for(int i=0;i<n;++i) {
            int y=vlist[i],t=m.sup[y];
            if(t<0)continue;
            double w=rng.u()*1.4+0.4*m.isT[y]+0.15*(degree[y]>1);
            for(int a:{m.ta[t],m.tb[t],m.tc[t]})if(a!=y && a!=p && m.removable(a)){
                if(directUse[a])w+=1.1;
                if(degree[a]==1)w+=0.6;
            }
            if(directUse[y])w+=extra?0.65:0.15;
            if(w>score){score=w;x=y;}
        }
        if(x<0)return false;
        pile.clear();erased.clear();undo.clear();
        m.freeX=x;push(x);
        while(!pile.empty()&&erased.size()<4) {
            int j=rng(pile.size()),u=pile[j];
            pile[j]=pile.back();pile.pop_back();
            if(u==p||m.gone[u]||!m.tryRemove(u))continue;
            for(auto [i,t]:m.ns){
                undo.emplace_back(i,m.sup[i]);push(i);m.sup[i]=t;
            }
            push(u);erased.push_back(u);m.gone[u]=m.lost[u]=true;
        }
        if(erased.empty()&&!extra){revert();return false;}
        m.freeMask[p]=true;
        bool ok=repair(x,erased.size(),extra);
        m.freeMask[p]=false;
        if(!ok){revert();return false;}
        ++passes;if(extras.size()>erased.size())++spent;
        m.freeX=-1;
        for(int u:erased) {
            m.gone[u]=m.lost[u]=false;
            recent[hid(m.val[u])]=tick+55;
            m.delFull(u);
        }
        for(auto w:extras){m.addFull(w);m.posv[m.look(w)]=m.posv[x]-0.01;}
        m.buildSupport();
        if(!m.closureOK(-1))throw runtime_error("unclosed reroute");
        m.computeKClosure(p,-1);
        if(!m.vis[x])throw runtime_error("dependent reroute");
        if(m.nal-m.nk<lost)++reduced;
        if(m.nk+1==m.nal){
            ++evicted;
            m.delFull(p);m.buildSupport();m.pruneAll(-1);
        }else ++partial;
        return true;
    }
    void episode(){
        auto &m=*e;
        int p=choose();
        if(p<0)return;
        ++pushes;
        int stale=0;
        for(int j=0;j<9&&m.alive[p]&&stale<3;++j) {
            ++tick;
            if(m.pt.used*5>m.pt.mask*3)m.rebuildPairs();
            if(shift(p,!m.coolingPhase&&m.cost()<m.best+m.cfg.cap&&!rng(3)))stale=0;
            else ++stale;
        }
        m.pruneAll(-1);
    }
    void run(){
        auto &m=*e;
        replayValueSet(parent,best,m.bestSet);
        m.best=best.size();m.bestProg=best;m.feasSet=m.bestSet;m.runDeadline=deadline;
        m.loadSet(m.bestSet);
        m.cfg.pMultiExit=0.06;m.cfg.pHubCascade=0.025;m.cfg.deepP=0.2;m.cfg.beamP=0.23;
        int rounds=0;
        while(!expired()){
            m.cfg.cap=1+((rounds/97)%2);
            m.coolingPhase=(rounds%97)>=61;
            for(int j=0;j<136&&!expired();++j){
                ++tick;
                if(m.pt.used*5>m.pt.mask*3)m.rebuildPairs();
                int act=rng(100);
                bool hot=!m.coolingPhase && m.cost()<m.best+m.cfg.cap;
                if(act<2)episode();
                else if(act<5)m.rebuildMove();
                else if(act<11)change(hot&&!rng(10));
                else swapMove(hot&&!rng(20));
                if(m.cost()<m.best)m.onState();
                if(captureEngineBest())cerr<<"win steps="<<best.size()<<" t="<<now_sec()-start<<"\n";
            }
            if(++rounds%11==0){
                m.pruneBitParallel(-1);
                if(m.cost()==m.best&&m.initSchedule(false))m.feasSet=m.orderedSet();
            }
            if(rounds%97==0&&m.cost()>m.best)m.loadSet(m.feasSet);
            if(rounds%970==0)m.loadSet(m.bestSet);
        }
        check();
        cerr<<"episodes="<<pushes<<" trials="<<trials<<" shifts="<<passes<<" paid="<<spent
            <<" reduced="<<reduced<<" partial="<<partial<<" retirements="<<evicted<<"\n";
    }
};
int main(int argc,char**argv){return cli<Retire>(argc,argv);}
