// v60: choose a value to evict first, then seek fresh bridges across the
// actual damage set. Only commit a removal after exact closure succeeds.
#include "common.hpp"
using namespace lab;

struct Eject : Search {
    using Search::Search;
    int age[65536]{};
    int tick=0, shifts=0, climbs=0, fixes=0, skipped=0, drops=0;
    int damaged[MV]{};
    int epoch=0;
    vector<int> pending;
    vector<u64> original;
    int recent(u64 v) {return age[mix(v)&65535];}
    void forbid(u64 v,int ttl) {age[mix(v)&65535]=tick+ttl;}
    void mark(int x){
        ++epoch;
        pending.clear();
        for(int i:e->L1)damaged[i]=epoch;
        for(auto [i,t]:e->ns)damaged[i]=0;
        for(int i:e->L1)if(damaged[i]==epoch && i!=x)pending.push_back(i);
    }
    // Temporarily insert w if it has a recipe outside the damaged component.
    int seed(u64 w,int x,int r) {
        auto &E=*e;
        if(w<=1||E.look(w)>=0||recent(w)>tick)return -1;
        E.enumerate(w);
        if(E.nrel<2)return -1;
        int i=-1;
        for(int j=0;j<E.nrel;++j) {
            auto [a,b,k]=E.rel[j];
            if(k<4 && damaged[a]!=epoch && damaged[b]!=epoch){i=j;break;}
        }
        if(i<0)return -1;
        int u=E.addLight(w);
        E.sup[u]=E.inc[u][i];
        E.posv[u]=E.posv[r]-0.01;
        return u;
    }
    bool eject(int x,bool uphill) {
        auto &E=*e;
        E.zeroed.clear();
        if(E.tryRemove(x)) {
            forbid(E.val[x],8);
            E.commitRemove(x); E.pruneZeroed(-1); ++drops;
            return true;
        }
        mark(x);
        if(pending.size()>16 && rng(4))return false;
        bool multi=E.crit[x]>1;
        if(multi && !uphill && rng(5))return false;
        int tries=min<int>(pending.size(),uphill?5:2);
        for(int idx=0;idx<tries;++idx) {
            if(rng(2))swap(pending[idx],pending[idx+rng(pending.size()-idx)]);
            int r=pending[idx];
            int off=rng(E.nal);
            u64 y=E.val[r];
            for(int j=0;j<E.nal;++j) {
                int i=j+off; if(i>=E.nal)i-=E.nal;
                if(damaged[E.al[i]]==epoch)continue;
                bool accepted=false;
                Engine::inv(y,E.av[i],E.L,[&](u64 w){
                    if(accepted||w==E.val[x])return;
                    if(E.pt.cnt[E.pt.find(w)]<2)return;
                    int u=seed(w,x,r);
                    if(u<0)return;
                    if(E.crit[x]==0 && E.tryRemove(x)){
                        E.pairs<true>(w);
                        forbid(E.val[x],6+rng(9));
                        E.commitRemove(x);
                        ++shifts;
                        accepted=true;
                        int n=E.pruneZeroed(u);
                        if(n)++fixes;
                    } else if(uphill && E.cost()<=E.best+E.cfg.cap) {
                        E.pairs<true>(w);
                        E.buildSupport();
                        E.zeroed.clear();
                        E.pruneAll(u);
                        ++climbs;
                        accepted=true;
                    } else {
                        E.delLight(u); ++skipped;
                    }
                });
                if(accepted)return true;
            }
        }
        return false;
    }
    int donor() {
        auto &E=*e;
        for (int tries=0;tries<10;++tries) {
            int u=E.al[rng(E.nal)];
            if(E.removable(u) && u!=E.one && (E.crit[u]<2||tries>=6))return u;
        }
        return -1;
    }
    void run(){
        auto &E=*e;
        if(!replayValueSet(parent,best,original))throw runtime_error("invalid parent");
        E.bestProg=best; E.best=best.size(); E.bestSet=original;
        E.loadSet(original); E.feasSet=E.bestSet;
        E.runDeadline=deadline;
        E.cfg.pMultiExit=0; E.cfg.pHubCascade=0;
        E.cfg.deepP=0.05; E.cfg.beamP=0.15;
        E.cfg.cap=3;
        int last=0;
        double phase=0;
        while(!expired()) {
            phase=fmod(now_sec()-start,1.4);
            E.coolingPhase=phase>0.91;
            if((tick&255)==0) {
                if(!E.closureOK(-1))throw runtime_error("inconsistent state");
                if(E.cost()<=E.best && E.initSchedule(false)) E.feasSet=E.orderedSet();
                if(tick-last>=8000 && E.cost()>E.best) {
                    E.loadSet(rng(3)?E.feasSet:E.bestSet);
                    last=tick;
                }
            }
            for(int j=0;j<32;++j) {
                ++tick;
                if(E.pt.used*5>E.pt.mask*3) E.rebuildPairs();
                if((tick&31)==0) {
                    E.rebuildMove();
                } else {
                    int u=donor();
                    if(u<0) continue;
                    bool uphill=!E.coolingPhase && E.cost()<E.best+E.cfg.cap && rng(25)==0;
                    if(eject(u,uphill) && uphill && E.alive[u])eject(u,false);
                }
                if((tick&127)==0) E.pruneBitParallel(-1);
                if(E.cost()<E.best) E.onState();
                if(E.best<(int)best.size()){
                    best=E.bestProg; ++wins;
                    cerr<<"win tick="<<tick<<" steps="<<best.size()<<" t="<<now_sec()-start<<"\n";
                }
            }
        }
        cerr<<"ticks="<<tick<<" shifts="<<shifts<<" climbs="<<climbs<<" drops="<<drops
            <<" fixes="<<fixes<<" skipped="<<skipped<<" rebuilds="<<E.stRbAcc<<"\n";
    }
};

int main(int argc,char**argv){return cli<Eject>(argc,argv);}
