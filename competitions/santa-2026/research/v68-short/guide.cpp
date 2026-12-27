// v71: cache short arithmetic relation lists, recheck the operand values and
// current pair count, then attack a blocking consumer of the proposed parent.
// Uses v21 Engine (Apache-2.0, see ../v21/NOTICE.md) and the v63 inverse move.
#define SANTA_USE_PIVOT
#include "../v63-search/pivot.cpp"
struct Guide: Pivot {
    using Pivot::Pivot;
    struct Pattern {
        u64 w=0;
        int n=0,ban=0;
        Engine::Rel link[3];
        u64 y[3],z[3];
    };
    vector<Pattern> memo=vector<Pattern>(16384);
    long long accesses=0,hit=0,forced=0,repairWins=0,moves=0,adds=0;
    int consider[MV]{},seen[MV]{},clock=0;
    vector<int> candidates;
    int priority=-1;
    bool read(u64 w) {
        auto &m=*e;
        if(w<=1||m.look(w)>=0)return false;
        ++accesses;
        Pattern &a=memo[mix(w)&16383];
        int n=m.pt.cnt[m.pt.find(w)];
        if(n<2)return false;
        if(a.w==w && a.ban>tick && rng(12))return false;
        bool valid=a.w==w && a.n==n && n<=3;
        for(int i=0;valid && i<n;++i) {
            auto [y,z,k]=a.link[i];
            if(!m.alive[z]||m.val[z]!=a.z[i]||(k<4&&(!m.alive[y]||m.val[y]!=a.y[i])))valid=false;
        }
        if(valid){
            ++hit;
            m.nrel=n;
            for(int i=0;i<n;++i)m.rel[i]=a.link[i];
        }else{
            m.enumerate(w);a.w=w;a.n=m.nrel;a.ban=0;
            if(a.n<=3)for(int i=0;i<a.n;++i) {
                auto [y,z,k]=m.rel[i];a.link[i]=m.rel[i];
                a.y[i]=k<4?m.val[y]:0;a.z[i]=m.val[z];
            }
        }
        return m.nrel>=2;
    }
    void parents(int s){
        auto &m=*e;
        if(consider[s]==clock||m.fre(s))return;
        consider[s]=clock;
        int t=m.sup[s];if(t<0)return;
        for(int p:{m.ta[t],m.tb[t],m.tc[t]})
            if(p!=s && m.removable(p) && seen[p]!=clock){
                seen[p]=clock;candidates.push_back(p);
            }
    }
    // Another mandatory consumer can stop a parent eviction. Synthesize a
    // second support involving the temporary value or reach it from the rest.
    bool patch(int s,int p){
        auto &m=*e;
        int x=-1,n=0;
        for(int t:m.inc[p]){
            for(int q:{m.ta[t],m.tb[t],m.tc[t]})
                if(q!=s&&q!=p&&m.sup[q]==t&&m.deg[q]==1&&!rng(++n))x=q;
        }
        if(x<0)return false;
        ++forced;
        u64 w=0;
        auto visit=[&](u64 v){
            if(v<=1||m.look(v)>=0||w||m.pt.cnt[m.pt.find(v)]==0)return;
            m.enumerate(v);
            for(int j=0;j<m.nrel;++j){
                auto [a,b,k]=m.rel[j];
                if(k<4&&a!=p&&b!=p&&a!=x&&b!=x){w=v;break;}
            }
        };
        Engine::inv(m.val[x],m.val[s],m.L,visit);
        for(int j=0;j<11&&!w;++j)Engine::inv(m.val[x],m.av[rng(m.nal)],m.L,visit);
        if(!w)return false;
        m.enumerate(w);
        int r=m.addLight(w);
        m.sup[r]=-1;
        for(int t:m.inc[r])if(m.derives(t,r)){m.sup[r]=t;break;}
        if(m.sup[r]<0||m.crit[p]||!m.tryRemove(p)){m.delLight(r);return false;}
        m.posv[r]=m.posv[x]-0.05;
        m.pairs<true>(w);m.pairs<true>(m.val[s]);
        // Both newly inserted values were visible to pairs(), so delete
        // the duplicate contributions of their mutual pair.
        u64 u=m.val[s],v=w;
        if(u<v)swap(u,v);
        if(u+v<=m.L)m.pt.dec(u+v);
        if(v>1&&(u128)u*v<=m.L)m.pt.dec(u*v);
        m.pt.dec(u-v);
        if(v>1&&u%v==0)m.pt.dec(u/v);
        m.commitRemove(p);m.pruneZeroed(-1);
        ++repairWins;
        priority=x;
        return true;
    }
    void swapMove(bool heat,u64 w=0){
        auto &m=*e;
        if(!w){
            auto &pool=m.pt.cand3.size()&&rng(7)==0?m.pt.cand3:m.pt.cand2;
            if(pool.empty())return;
            w=pool[rng(pool.size())];
        }
        if(!read(w))return;
        ++clock;candidates.clear();
        int chosen=-1,n=0;
        for(int i=0;i<m.nrel;++i){
            auto [a,b,k]=m.rel[i];
            if(k<4){parents(a);if(!rng(++n))chosen=i;}
            parents(b);
        }
        if(chosen<0)return;
        if(candidates.empty()&&!heat)return;
        m.zeroed.clear();
        int s=m.addLight(w);m.sup[s]=m.inc[s][chosen];
        m.posv[s]=max(m.posv[m.rel[chosen].y],m.posv[m.rel[chosen].z])+0.015;
        int block=-1,count=0;
        for(int i=0;i<(int)candidates.size();++i){
            swap(candidates[i],candidates[i+rng(candidates.size()-i)]);
            int p=candidates[i];
            if(m.crit[p]==1&&heat&&!rng(++count))block=p;
            if(m.crit[p]||!m.tryRemove(p))continue;
            auto &d=memo[mix(m.val[p])&16383];d.w=m.val[p];d.n=0;d.ban=tick+12;
            m.pairs<true>(w);m.commitRemove(p);m.pruneZeroed(s);
            ++moves;
            priority=s;
            return;
        }
        if(heat&&block>=0&&patch(s,block))return;
        if(heat&&rng(5)==0){m.pairs<true>(w);++adds;return;}
        m.delLight(s);
        auto &q=memo[mix(w)&16383];q.ban=tick+17;
    }
    void check(){
        auto &m=*e;
        if(!m.closureOK(-1))throw runtime_error("open graph");
        for(int j=0;j<32&&!m.pt.cand2.empty();++j){
            u64 w=m.pt.cand2[rng(m.pt.cand2.size())];
            if(w<=1||m.look(w)>=0)continue;
            m.enumerate(w);
            if(m.nrel!=m.pt.cnt[m.pt.find(w)])throw runtime_error("inconsistent pair table");
        }
    }
    void run(){
        auto &m=*e;
        replayValueSet(parent,best,m.bestSet);
        m.best=best.size();m.bestProg=best;m.feasSet=m.bestSet;m.runDeadline=deadline;
        m.loadSet(m.bestSet);
        m.cfg.beamP=0.34;m.cfg.deepP=0.17;m.cfg.pMultiExit=0.10;m.cfg.pHubCascade=0.07;
        int loops=0;
        while(!expired()){
            ++loops;
            m.cfg.cap=(loops/170)%3+1;
            m.coolingPhase=(loops%170)>112;
            for(int q=0;q<128&&!expired();++q){
                ++tick;
                if(m.pt.used*5>m.pt.mask*3)m.rebuildPairs();
                bool heat=!m.coolingPhase&&m.cost()<m.best+m.cfg.cap;
                if(!rng(37)){
                    if(priority>=0&&m.alive[priority]&&rng(3)==0)m.rebuildMove(priority);
                    else m.rebuildMove();
                }else if(!rng(25))change(heat&&!rng(18));
                else swapMove(heat&&!rng(16));
                if(m.cost()<m.best || m.best<(int)best.size()){
                    if(m.cost()<m.best)m.onState();
                    if(m.best<(int)best.size()){
                        if(!verifyProgExact(parent,m.bestProg))throw runtime_error("invalid schedule");
                        best=m.bestProg;++wins;
                        cerr<<"win t="<<now_sec()-start<<" steps="<<best.size()<<" tick="<<tick<<"\n";
                    }
                }
            }
            if((loops&3)==0)m.pruneAll(-1);
            if(loops%31==0) {
                m.pruneBitParallel(-1);
                if(m.cost()==m.best && m.initSchedule(false))m.feasSet=m.orderedSet();
            }
            if(loops%170==0 && m.cost()>m.best)m.loadSet(m.feasSet);
            if(loops%1020==0)m.loadSet(m.bestSet);
            if(loops%203==0)check();
        }
        check();
        captureEngineBest();
        cerr<<"ticks="<<tick<<" queries="<<accesses<<" hits="<<hit<<" swaps="<<moves
            <<" forced="<<forced<<" patched="<<repairWins<<" adds="<<adds<<"\n";
    }
};
#ifndef SANTA_USE_GUIDE
int main(int argc,char**argv){return cli<Guide>(argc,argv);}
#endif
