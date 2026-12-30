// v74: delayed all-pairs index. The snapshot is a proposal distribution only.
// The live hypergraph always receives the complete, freshly enumerated relations.
// Compound moves use stale positives only as a cheap filter before exact tests.
#define SANTA_USE_PIVOT
#include "../v63-search/pivot.cpp"
struct Rush: Pivot {
    using Pivot::Pivot;
    int seen[MV]{},acked[MV]{},changed=0,last=-1,tabu[65536]{};
    vector<int> remove;
    long long generations=0,proposals=0,accepted=0,lifts=0,shifts=0,paid=0,projected=0;
    void touch(int t){
        auto &m=*e;
        if(t<0)return;
        m.zeroed.push_back(m.ta[t]);m.zeroed.push_back(m.tb[t]);m.zeroed.push_back(m.tc[t]);
    }
    void erase(int p){
        auto &m=*e;
        for(auto [y,t]:m.ns) {touch(m.sup[y]);m.sup[y]=t;}
        touch(m.sup[p]);
        tabu[hid(m.val[p])]=tick+8;
        m.delLight(p);
        ++changed;
    }
    void peel(int keep){
        auto &m=*e;
        while(!m.zeroed.empty()){
            int s=m.zeroed.back();m.zeroed.pop_back();
            if(s!=keep&&m.alive[s]&&m.removable(s)&&!m.crit[s]&&m.tryRemove(s)){
                erase(s);++projected;
            }
        }
    }
    void collect(int y){
        auto &m=*e;
        if(acked[y]==tick||m.fre(y))return;
        acked[y]=tick;
        int t=m.sup[y];if(t<0)return;
        for(int s:{m.ta[t],m.tb[t],m.tc[t]})if(s!=y&&m.removable(s)&&seen[s]!=tick) {
            seen[s]=tick;remove.push_back(s);
        }
    }
    u64 pick(){
        auto &m=*e;
        if(last>=0&&m.alive[last]&&!rng(4)){
            u64 u=m.val[last];
            for(int j=0;j<7;++j){
                u64 v=m.av[rng(m.nal)],r=0;
                Engine::inv(u,v,m.L,[&](u64 w){
                    if(w>1&&m.pt.cnt[m.pt.find(w)]&&m.look(w)<0)r=w;
                });
                if(r)return r;
            }
        }
        auto &pool=(!m.pt.cand3.empty()&&!rng(9))?m.pt.cand3:m.pt.cand2;
        return pool.empty()?0:pool[rng(pool.size())];
    }
    bool possible(int s){
        auto &m=*e;
        if(!m.crit[s])return true;
        if(m.crit[s]>2*m.nrel)return false;
        for(int t:m.inc[s]){
            for(int x:{m.ta[t],m.tb[t],m.tc[t]}){
                if(x!=s&&m.deg[x]==1&&!m.fre(x)&&m.derives(t,x)&&acked[x]!=tick)return false;
            }
        }
        return true;
    }
    void jump(bool heat){
        auto &m=*e;
        u64 w=pick();
        if(w<=1 || m.look(w)>=0 || tabu[hid(w)]>tick)return;
        ++proposals;m.enumerate(w);
        if(m.nrel<2)return;
        remove.clear();
        int support=-1,n=0;
        for(int i=0;i<m.nrel;++i){
            auto [a,b,k]=m.rel[i];
            if(k<4){collect(a);if(!rng(++n))support=i;}
            collect(b);
        }
        if(support<0)return;
        int count=0;
        for(int s:remove)if(possible(s))remove[count++]=s;
        if(!count&&!heat)return;
        m.zeroed.clear();
        int s=m.addLight(w);m.sup[s]=m.inc[s][support];
        m.posv[s]=max(m.posv[m.rel[support].y],m.posv[m.rel[support].z])+0.01;
        for(int j=0;j<count;++j){
            swap(remove[j],remove[j+rng(count-j)]);
            int p=remove[j];
            if(!m.crit[p]&&m.tryRemove(p)){
                erase(p);peel(s);
                ++accepted;last=s;return;
            }
        }
        if(heat){++lifts;++changed;last=s;return;}
        m.delLight(s);
    }
    void transfer(bool heat){
        auto &m=*e;
        int x=m.al[rng(m.nal)];
        if(last>=0&&m.alive[last]&&!rng(5)&&!m.inc[last].empty()){
            int t=m.inc[last][rng(m.inc[last].size())];
            x=m.ta[t]==last?m.tc[t]:m.ta[t];
        }
        if(m.fre(x))return;
        pile.clear();erased.clear();undo.clear();m.freeX=x;push(x);
        while(!pile.empty() && erased.size()<4) {
            int j=rng(pile.size()),p=pile[j];
            pile[j]=pile.back();pile.pop_back();
            if(m.gone[p]||!m.tryRemove(p))continue;
            for(auto [i,t]:m.ns){undo.emplace_back(i,m.sup[i]);push(i);m.sup[i]=t;}
            push(p);erased.push_back(p);m.gone[p]=m.lost[p]=true;
        }
        if(erased.empty()||!repair(x,erased.size(),heat)){revert();return;}
        m.freeX=-1;
        for(int p:erased){
            m.lost[p]=m.gone[p]=false;
            recent[hid(m.val[p])]=tabu[hid(m.val[p])]=tick+35;
            m.delLight(p);
        }
        for(auto w:extras){m.enumerate(w);last=m.addLight(w);m.posv[last]=m.posv[x]-0.02;}
        m.buildSupport();if(!m.vis[x])throw runtime_error("repair");
        ++shifts;changed+=erased.size();paid+=erased.size()>extras.size();
    }
    void improve(){
        auto &m=*e;
        if(m.cost()>=m.best && m.best>=(int)best.size())return;
        if(!m.closureOK(-1))throw runtime_error("closure");
        if(m.cost()<m.best)m.onState();
        if(m.best<(int)best.size()){
            if(!verifyProgExact(parent,m.bestProg))throw runtime_error("program");
            best=m.bestProg;++wins;
            cerr<<"win t="<<now_sec()-start<<" steps="<<best.size()<<" tick="<<tick<<"\n";
        }
    }
    void run(){
        auto &m=*e;
        replayValueSet(parent,best,m.bestSet);
        m.best=best.size();m.bestProg=best;m.feasSet=m.bestSet;m.runDeadline=deadline;
        m.cfg.beamP=0.37;m.cfg.deepP=0.19;m.cfg.pMultiExit=0.13;m.cfg.pHubCascade=0.09;
        m.loadSet(m.bestSet);
        while(!expired()){
            ++generations;
            m.coolingPhase=(generations%23)>=14;
            m.cfg.cap=1+(generations/23)%3;
            changed=0;
            int count=80+rng(180);
            for(int j=0;j<3100&&changed<count;++j){
                ++tick;
                if((j&31)==0&&expired())break;
                bool heat=!m.coolingPhase && m.cost()<m.best+m.cfg.cap;
                if(!rng(16))transfer(heat&&!rng(7));
                else jump(heat&&!rng(163));
                if(m.cost()<m.best)improve();
            }
            if(expired())break;
            m.rebuildPairs();
            m.pruneBitParallel(-1);improve();
            // Change larger subgraphs while the all-pairs index is exact.
            int repeats=m.nal>180?13:23;
            for(int i=0;i<repeats&&!expired();++i){
                if(m.pt.used*5>m.pt.mask*3)m.rebuildPairs();
                m.rebuildMove();improve();
            }
            m.pruneAll(-1);improve();
            if(!m.closureOK(-1))throw runtime_error("epoch");
            if(m.cost()==m.best&&m.initSchedule(false))m.feasSet=m.orderedSet();
            if(generations%23==0&&m.cost()>m.best)m.loadSet(m.feasSet);
            if(generations%191==0)m.loadSet(m.bestSet);
        }
        cerr<<"cycles="<<generations<<" ticks="<<tick<<" proposals="<<proposals<<" swaps="<<accepted
            <<" lifts="<<lifts<<" shifts="<<shifts<<" down="<<paid<<" pruned="<<projected<<"\n";
    }
};
int main(int argc,char**argv){return cli<Rush>(argc,argv);}
