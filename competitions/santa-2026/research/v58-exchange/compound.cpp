// v61: insert a connected pair (or triple) of bridge values; test all of
// the displaced supports in one transaction and roll back unhelpful bundles.
#include "common.hpp"
#include <ranges>
using namespace lab;

struct Compound : Search {
    using Search::Search;
    int tries=0, single=0, pairmoves=0, triple=0, uphill=0, improved=0;
    int mark[MV]{}, generation=0, taboo[1<<16]{};
    vector<int> cand, drop, add;
    vector<pair<int,int>> undo;
    vector<u64> base;
    int tick=0;

    bool old(int s){return s>=0 && e->alive[s] && !e->isS[s] && !e->isT[s];}
    void parents(int s) {
        auto &E=*e;
        int t=E.sup[s];
        if(t<0)return;
        for(int a:{E.ta[t],E.tb[t],E.tc[t]}) {
            if(a!=s && old(a) && mark[a]!=generation) {
                mark[a]=generation; cand.push_back(a);
            }
        }
    }
    bool insert(u64 w) {
        auto &E=*e;
        if(w<=1||E.look(w)>=0||taboo[mix(w)&65535]>tick)return false;
        E.enumerate(w);
        if(!E.nrel)return false;
        int s=E.addLight(w);
        int chosen=-1,n=0;
        for(int t:E.inc[s])if(E.derives(t,s) && rng(++n)==0)chosen=t;
        if(chosen<0){E.delLight(s);return false;}
        E.sup[s]=chosen;
        double pos=0;
        for(int a:{E.ta[chosen],E.tb[chosen],E.tc[chosen]})if(a!=s)pos=max(pos,E.posv[a]);
        E.posv[s]=pos+0.01;
        mark[s]=generation;
        add.push_back(s);
        return true;
    }

    void roll() {
        auto &E=*e;
        for(auto [i,t]:undo | std::views::reverse) E.sup[i]=t;
        for(int i:drop)E.gone[i]=E.lost[i]=false;
        for(int i:add | std::views::reverse)E.delLight(i);
    }
    bool bundle(u64 a,u64 b,u64 c,bool allow) {
        auto &E=*e;
        ++tries; ++generation;
        cand.clear(); add.clear(); undo.clear(); drop.clear();
        if(!insert(a)||(b&&!insert(b))||(c&&!insert(c))){roll();return false;}
        int need=add.size();
        for(int s:add)for(int t:E.inc[s]) {
            for(int y:{E.ta[t],E.tb[t],E.tc[t]})if(E.derives(t,y))parents(y);
        }
        // Temporarily exclude each successfully removed vertex from later
        // closures; sup[] changes are saved until the whole bundle is accepted.
        for(int j=0;j<(int)cand.size();++j) {
            swap(cand[j],cand[j+rng(cand.size()-j)]);
            int u=cand[j];
            if(E.crit[u]!=0 || !E.tryRemove(u))continue;
            for(auto [x,t]:E.ns) {
                undo.emplace_back(x,E.sup[x]);
                parents(x); E.sup[x]=t;
            }
            parents(u);
            drop.push_back(u);
            E.gone[u]=E.lost[u]=true;
        }
        int gain=(int)drop.size()-need;
        if(gain<0 && (!allow || gain < -1)){roll();return false;}
        int total=E.nal;
        E.nal-=need;
        for(int s:add) {
            ++E.nal; E.pairs<true>(E.val[s]);
        }
        if(E.nal!=total)throw runtime_error("pair table");
        for(int u:drop){
            E.gone[u]=E.lost[u]=false;
            taboo[mix(E.val[u])&65535]=tick+3+rng(18);
            E.delFull(u);
        }
        if(gain<0) ++uphill;
        if(gain>0) ++improved;
        if(need==1) ++single;
        else if(need==2) ++pairmoves;
        else ++triple;
        E.zeroed.clear();
        return true;
    }
    // Seek u op v = w. u is multiply incident, v has its own old recipe,
    // w is a live operand or a third candidate with an old pair.
    bool suggest(bool allow,int mode) {
        auto &E=*e;
        auto &pool=(!E.pt.cand3.empty() && rng(8)==0)?E.pt.cand3:E.pt.cand2;
        if(pool.empty())return false;
        u64 u=pool[rng(pool.size())];
        if(u<=1||E.look(u)>=0)return false;
        if(mode==0)return bundle(u,0,0,allow);
        int off=rng(E.nal);
        for(int i=0;i<(mode==2?10:30);++i) {
            u64 w=mode==2?pool[rng(pool.size())]:E.av[(i+off)%E.nal];
            if(w==u || (mode==2 && E.look(w)>=0))continue;
            bool ok=false;
            Engine::inv(u,w,E.L,[&](u64 v){
                if(ok||v==u||v==w||v<=1||E.pt.cnt[E.pt.find(v)]==0)return;
                if(E.look(v)>=0)return;
                ok=bundle(u,v,(mode==2?w:0),allow);
            });
            if(ok)return true;
        }
        return false;
    }
    void run(){
        auto &E=*e;
        if(!replayValueSet(parent,best,base))throw runtime_error("parent");
        E.bestSet=E.feasSet=base; E.bestProg=best; E.best=best.size();
        E.loadSet(base); E.runDeadline=deadline;
        E.cfg.pMultiExit=0.02; E.cfg.pHubCascade=0.01;
        E.cfg.deepP=0.08; E.cfg.beamP=0.12;
        int epoch=0; double t0=now_sec();
        while(!expired()) {
            if(!E.closureOK(-1)) throw runtime_error("lost closure");
            double elapsed=now_sec()-t0;
            if(elapsed>1.2) {
                t0=now_sec(); ++epoch;
                E.loadSet((epoch%4)?E.feasSet:E.bestSet);
                elapsed=0;
            }
            E.cfg.cap=1+(epoch%3);
            E.coolingPhase=elapsed>0.7;
            for(int it=0;it<64;++it) {
                ++tick;
                if(E.pt.used*5>E.pt.mask*3)E.rebuildPairs();
                int r=rng(100);
                if(r<3)E.rebuildMove();
                else suggest(!E.coolingPhase && E.cost()<E.best+E.cfg.cap && rng(120)==0,
                             r<10?2:(r<46?1:0));
                if((tick&127)==0)E.pruneBitParallel(-1);
                if(E.cost()<E.best)E.onState();
                if(E.best<(int)best.size()){
                    best=E.bestProg;++wins;
                    cerr<<"win t="<<now_sec()-start<<" size="<<best.size()<<"\n";
                }
            }
            if(E.cost()==E.best && E.initSchedule(false))E.feasSet=E.orderedSet();
        }
        cerr<<"tries="<<tries<<" single="<<single<<" pairs="<<pairmoves<<" triple="<<triple
            <<" climbs="<<uphill<<" improved="<<improved<<" rebuilds="<<E.stRbAcc<<"\n";
    }
};

int main(int argc,char**argv){return cli<Compound>(argc,argv);}
