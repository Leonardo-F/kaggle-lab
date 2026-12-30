// v80. Temporarily make a newly constructed operand mandatory. Pay for it
// up front, even if it cannot yet displace a single old node. During the
// protected interval, actively reroute other roots through the new operand.
#define SANTA_USE_GUIDE
#include "guide.cpp"
struct Pin : Guide {
    using Guide::Guide;
    int exposure[65536]{},epoch=0;
    long long planted=0,paid=0,stable=0,shared=0,sticks=0,aims=0,shifts=0;
    vector<u64> checkpoint;
    u64 plant(){
        auto &m=*e;
        auto &pool=m.pt.cand2;
        if(pool.empty())return 0;
        u64 w=0;
        double top=-1e10;
        for(int a=0;a<30;++a){
            u64 v=pool[rng(pool.size())];
            if(v<=1||m.look(v)>=0||!read(v))continue;
            int edges=0,can=0,use=0,heavy=0;
            auto assess=[&](int r){
                if(m.fre(r)||m.sup[r]<0)return;
                int t=m.sup[r];++edges;
                for(int z:{m.ta[t],m.tb[t],m.tc[t]})if(r!=z&&m.removable(z)){
                    ++use;
                    if(m.crit[z]<=1&&m.deg[z]<=3)++heavy;
                }
            };
            for(int i=0;i<m.nrel;++i){
                auto [y,z,k]=m.rel[i];
                if(k<4){++can;assess(y);}
                assess(z);
            }
            if(!can||!use)continue;
            double freq=log1p(exposure[hid(v)]);
            double val=0.14*min(6,edges)+0.14*min(5,heavy)+rng.u()*1.5-freq;
            if(val>top){w=v;top=val;}
        }
        if(!w)return 0;
        ++exposure[hid(w)];
        m.enumerate(w);
        int j=-1,c=0;
        for(int i=0;i<m.nrel;++i)if(m.rel[i].k<4&&!rng(++c))j=i;
        if(j<0)throw runtime_error("missing construction");
        int s=m.addLight(w);m.sup[s]=m.inc[s][j];
        m.posv[s]=max(m.posv[m.rel[j].y],m.posv[m.rel[j].z])+0.01;
        m.pairs<true>(w);
        m.isT[s]=true;
        ++planted;
        if(!m.pruneAll(s))++paid;
        return w;
    }
    // Look for a second path linking the protected operand to an existing
    // root. Links here need not have been present at the time of insertion.
    void reroute(int s,bool heat){
        auto &m=*e;
        u64 w=0;int weight=0;
        for(int j=0;j<14;++j){
            int i=m.al[rng(m.nal)];if(i==s)continue;
            Engine::inv(m.val[i],m.val[s],m.L,[&](u64 x){
                if(x<=1||m.look(x)>=0)return;
                int n=m.pt.cnt[m.pt.find(x)];if(n<2)return;
                int k=min(n,6)+(m.isT[i]?3:0);
                weight+=k;
                if((int)rng(weight)<k)w=x;
            });
        }
        if(w){
            ++aims;auto a=moves+repairWins;
            swapMove(heat,w);
            shifts+=moves+repairWins>a;
        }else swapMove(heat&&!rng(4));
    }
    void improve(){
        auto &m=*e;
        if(m.cost()<m.best)m.onState();
        if(m.best<(int)best.size()&&captureEngineBest())
            cerr<<"win steps="<<best.size()<<" t="<<now_sec()-start<<" epoch="<<epoch<<"\n";
    }
    void run(){
        auto &m=*e;
        replayValueSet(parent,best,m.bestSet);
        m.best=best.size();m.bestProg=best;m.runDeadline=deadline;
        checkpoint=m.feasSet=m.bestSet;
        m.loadSet(m.bestSet);
        m.cfg.beamP=0.29;m.cfg.deepP=0.15;m.cfg.pMultiExit=0.10;m.cfg.pHubCascade=0.08;
        while(!expired()){
            ++epoch;
            if(epoch%31==0)for(int &v:exposure)v/=2;
            if(epoch%73==0)checkpoint=m.bestSet;
            if(m.cost()>m.best||epoch%73==0)m.loadSet(checkpoint.size()>m.bestSet.size()?m.bestSet:checkpoint);
            m.cfg.cap=2+(epoch%3==0);
            u64 v=plant();improve();
            int duration=800+rng(2600);
            for(int i=0;i<duration&&!expired();++i){
                ++tick;
                if(m.pt.used*5>m.pt.mask*3)m.rebuildPairs();
                int s=v?m.look(v):-1;
                if(s>=0)m.isT[s]=true;
                m.coolingPhase=i>duration*2/3;
                bool heat=!m.coolingPhase&&m.cost()<m.best+m.cfg.cap;
                int a=rng(100);
                if(a<3){
                    if(s>=0&&!rng(3)&&!m.inc[s].empty()){
                        int t=m.inc[s][rng(m.inc[s].size())];
                        m.rebuildMove(m.ta[t]==s?m.tc[t]:m.ta[t]);
                    }else m.rebuildMove();
                }else if(a<6)change(heat&&!rng(18));
                else if(s>=0&&a<36)reroute(s,heat&&!rng(13));
                else swapMove(heat&&!rng(24));
                if(!(i&255))m.pruneAll(-1);
                improve();
            }
            int s=v?m.look(v):-1;
            if(s>=0){
                ++sticks;
                m.isT[s]=false;
                int c=0;
                for(int t:m.inc[s])for(int r:{m.ta[t],m.tb[t],m.tc[t]})if(r!=s&&m.sup[r]==t)++c;
                if(c>=2)++shared;
                if(m.cost()<=m.best)++stable;
            }
            m.pruneBitParallel(-1);improve();
            if(epoch%13==0)check();
            if(m.cost()<=m.best&&m.initSchedule(false))checkpoint=m.feasSet=m.orderedSet();
        }
        check();
        cerr<<"ticks="<<tick<<" planted="<<planted<<" paid="<<paid<<" sticks="<<sticks
            <<" shared="<<shared<<" recovered="<<stable<<" aimed="<<aims<<" linked="<<shifts<<"\n";
    }
};
int main(int argc,char**argv){return cli<Pin>(argc,argv);}
