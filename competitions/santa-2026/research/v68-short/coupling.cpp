// v83. Drive plateau exploration by novel pairs of available operands.
// A value itself can be extremely familiar yet never have coexisted with
// another one. Learn such pairs online, without loading a second program.
#define SANTA_USE_GUIDE
#include "guide.cpp"
struct Coupling:Guide{
    using Guide::Guide;
    static constexpr int B=1<<19;
    vector<unsigned char> exposure=vector<unsigned char>(B);
    u64 encoded[MV]{};
    int aliveN=0,steps=0;
    long long novel=0,paired=0,trials=0,accepted=0,comparisons=0,memory=0,targeted=0;
    vector<u64> values;
    int position(u64 x,u64 y){
        // Same key for both orientations of a pair.
        return (x^y)&(B-1);
    }
    void observe(){
        auto &m=*e;
        ++memory;
        if(memory%167==0)for(auto &v:exposure)v>>=1;
        aliveN=0;
        for(int i=0;i<m.nal;++i){
            int s=m.al[i];if(!m.removable(s))continue;
            encoded[aliveN++]=mix(m.av[i]);
        }
        for(int j=0;j<aliveN;++j)for(int k=0;k<j;++k){
            auto &f=exposure[position(encoded[j],encoded[k])];
            ++paired;
            if(!f)++novel;
            if(f<255)++f;
        }
    }
    int rate(u64 w){
        ++comparisons;
        int a=0;u64 key=mix(w);
        for(int j=0;j<7;++j){
            auto f=exposure[position(key,encoded[rng(aliveN)])];
            a+=(f==0?5:f<=2?3:f<10?1:0);
        }
        return a;
    }
    void proposal(bool heat){
        auto &m=*e;
        auto &p=!m.pt.cand3.empty()&&!rng(6)?m.pt.cand3:m.pt.cand2;
        if(p.empty()||!aliveN)return;
        int score=-1;u64 w=0;
        for(int j=0;j<5;++j){
            u64 u=p[rng(p.size())];
            if(u<=1||m.look(u)>=0)continue;
            int a=rate(u)+rng(26);
            if(a>score){w=u;score=a;}
        }
        if(!w)return;
        ++trials;
        auto n=moves+repairWins;
        swapMove(heat,w);
        accepted+=moves+repairWins>n;
    }
    int context(){
        auto &m=*e;
        if(!aliveN)return -1;
        int who=-1,highest=-100;
        for(int i=0;i<6;++i){
            int r=m.al[rng(m.nal)];
            if(!m.removable(r)||m.inc[r].empty())continue;
            int h=rng(19)-rate(m.val[r]);
            if(h>highest){
                highest=h;
                int t=m.inc[r][rng(m.inc[r].size())];
                who=m.ta[t]==r?m.tc[t]:m.ta[t];
            }
        }
        if(who>=0)++targeted;
        return who;
    }
    void run(){
        auto &m=*e;
        replayValueSet(parent,best,m.bestSet);
        m.best=best.size();m.bestProg=best;m.feasSet=m.bestSet;m.runDeadline=deadline;
        m.cfg.beamP=0.33;m.cfg.deepP=0.13;m.cfg.pHubCascade=0.08;m.cfg.pMultiExit=0.09;
        m.loadSet(m.bestSet);observe();
        while(!expired()){
            ++steps;
            m.cfg.cap=1+(steps/140)%3;m.coolingPhase=steps%140>=91;
            for(int i=0;i<128&&!expired();++i){
                ++tick;
                if(m.pt.used*5>m.pt.mask*3)m.rebuildPairs();
                bool hot=!m.coolingPhase&&m.cost()<m.best+m.cfg.cap;
                int a=rng(1000);
                if(a<24)m.rebuildMove(rng(3)?context():-1);
                else if(a<62)change(hot&&!rng(18));
                else if(a<700)proposal(hot&&!rng(22));
                else swapMove(hot&&!rng(18));
                if(m.cost()<m.best)m.onState();
                if(m.best<(int)best.size()&&captureEngineBest())
                    cerr<<"win steps="<<best.size()<<" t="<<now_sec()-start<<" tick="<<tick<<"\n";
            }
            if(steps%4==0){m.pruneAll(-1);observe();}
            if(steps%29==0){
                m.pruneBitParallel(-1);
                if(m.cost()==m.best&&m.initSchedule(false))m.feasSet=m.orderedSet();
            }
            if(steps%140==0&&m.cost()>m.best)m.loadSet(m.feasSet);
            if(steps%1120==0)m.loadSet(m.bestSet);
            if(steps%205==0)check();
        }
        check();
        cerr<<"ticks="<<tick<<" probes="<<comparisons<<" trials="<<trials<<" accepted="<<accepted
            <<" pairs="<<paired<<" unseen="<<novel<<" targeted="<<targeted<<" samples="<<memory<<"\n";
    }
};
int main(int argc,char**argv){return cli<Coupling>(argc,argv);}
