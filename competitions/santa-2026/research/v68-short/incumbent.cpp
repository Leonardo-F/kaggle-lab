// Regression scenario for research/v58-exchange/smoke.py. The engine has
// already accepted a strict win before the outer search sees the new cost.
#include "../v58-exchange/common.hpp"
using namespace lab;
struct Regression: Search {
    using Search::Search;
    void run(){
        auto &m=*e;
        if(parent.start!=vector<u64>({2,3})||parent.targets!=vector<u64>({31}))throw runtime_error("fixture");
        m.bestProg=best;m.best=int(best.size());
        m.loadSet({5,6,25,31});
        m.onState();
        if(m.cost()!=m.best||m.best!=4||best.size()!=5)throw runtime_error("missing scenario");
        auto winner=m.bestProg;
        if(!captureEngineBest()||best!=winner||wins!=1)throw runtime_error("missed");
        if(captureEngineBest())throw runtime_error("duplicate");
        m.bestProg[0][3]=47;
        if(captureEngineBest()||best!=winner)throw runtime_error("tie");
        m.bestProg.resize(1);
        bool invalid=false;
        try{captureEngineBest();}catch(const runtime_error&){invalid=true;}
        if(!invalid||best!=winner)throw runtime_error("invalid");
        // Leave the same scenario to the CLI for the real export.
        m.bestProg=winner;best=parent.prog;wins=0;
    }
};
int main(int argc,char**argv){return cli<Regression>(argc,argv);}
