// v64: population search with adaptive prices on helper values. Grow a
// connected fragment, evict its old supports in a different orientation,
// and keep unusually different states at the same verified logical cost.
#include "../v58-exchange/common.hpp"
using namespace lab;

struct Islands : Search {
    using Search::Search;
    struct Cell {
        vector<u64> s;
        vector<u64> sorted;
        int uses=0;
        double bonus=0;
    };
    vector<Cell> bank;
    int arrivals[65536]{};
    int transitions=0, born=0, forks=0, pulses=0, neutral=0;
    int count(u64 x){return arrivals[mix(x)&65535];}
    vector<u64> snapshot(){
        auto &m=*e;
        vector<u64>s; s.reserve(m.cost());
        for(int i=0;i<m.nal;++i) if(!m.isS[m.al[i]])s.push_back(m.av[i]);
        return s;
    }
    void remember(vector<u64> s) {
        auto &m=*e;
        if((int)s.size()>m.best)return;
        vector<u64> ordered=s;
        sort(ordered.begin(),ordered.end());
        int dist=10000, idx=-1;
        for(int i=0;i<(int)bank.size();++i) {
            const auto &v=bank[i].sorted;
            int match=0;
            for(size_t a=0,b=0;a<ordered.size()&&b<v.size();) {
                if(ordered[a]==v[b]){++match;++a;++b;}
                else if(ordered[a]<v[b])++a;
                else ++b;
            }
            int d=int(ordered.size())-match;
            if(d<dist){dist=d;idx=i;}
        }
        if(dist==0)return;
        ++neutral;
        double value=0;
        for(auto x:s) value+=1.0/(1+count(x));
        Cell item={std::move(s),std::move(ordered),0,value};
        if(dist>=6 && bank.size()<24)bank.push_back(std::move(item));
        else if(dist<6) {
            if(idx>0 && (bank[idx].uses>1 || value>bank[idx].bonus))bank[idx]=std::move(item);
        } else {
            int loser=1+rng(bank.size()-1);
            for(int i=0;i<5;++i) {
                int j=1+rng(bank.size()-1);
                if(bank[j].uses>bank[loser].uses) loser=j;
            }
            bank[loser]=std::move(item);
        }
    }
    void harvest() {
        auto &m=*e;
        if(m.cost()<m.best)m.onState();
        if(m.best<(int)best.size()){
            best=m.bestProg;
            ++wins;
            bank.clear();
            remember(m.bestSet);
            cerr<<"win cost="<<best.size()<<" episode="<<transitions<<" t="<<now_sec()-start<<"\n";
        }
    }
    void kick() {
        auto &m=*e;
        // Bring in a group of supports attached by a common old/new pair.
        // Prefer under-visited values and paths with many old users.
        vector<int> added,affected;
        int size=2+rng(5);
        for(int step=0;step<size;++step) {
            u64 val=0;
            double prize=-1e9;
            auto consider=[&](u64 w){
                if(w<=1 || m.look(w)>=0)return;
                int degree=m.pt.cnt[m.pt.find(w)];
                if(degree<2)return;
                double score=log(1.0+degree)-0.52*log(1.0+count(w))+rng.u();
                if(score>prize){val=w;prize=score;}
            };
            if(added.empty()||rng(6)==0) {
                if(m.pt.cand2.empty())break;
                for(int i=0;i<20;++i)consider(m.pt.cand2[rng(m.pt.cand2.size())]);
            }else{
                u64 a=m.val[added[rng(added.size())]];
                for(int i=0;i<48;++i) Engine::inv(a,m.av[rng(m.nal)],m.L,consider);
            }
            if(!val)break;
            m.enumerate(val);
            int valid=0;
            for(int i=0;i<m.nrel;++i) {
                auto [a,b,k]=m.rel[i];
                if(k<4){++valid;affected.push_back(a);}
                affected.push_back(b);
            }
            if(!valid)break;
            int s=m.addLight(val);m.pairs<true>(val);
            added.push_back(s);m.posv[s]=rng(m.nal);
        }
        if(added.empty())return;
        ++pulses;
        m.buildSupport();
        vector<int> rem;
        m.removableAll(-1,rem);
        while(!rem.empty()) {
            auto priority=[&](int i){
                auto w=m.val[i];
                return 0.37*log(1.0+count(w))+rng.u()
                    -(find(added.begin(),added.end(),i)!=added.end()?1.0:0.0);
            };
            int target=-1;double weight=-1e9;
            for(int i:rem) {
                double p=priority(i);if(p>weight){weight=p;target=i;}
            }
            m.delFull(target);
            rem.clear();m.removableAll(-1,rem);
        }
        m.buildSupport();m.zeroed.clear();
        if(!m.closureOK(-1))throw runtime_error("bad projection");
        if(m.cost()<=m.best+1)++born;
        for(int j=0; j<6 && !affected.empty();++j){
            int x=affected[rng(affected.size())];
            if(m.alive[x] && !m.fre(x))m.rebuildMove(x);
        }
    }
    void run(){
        auto &m=*e;
        m.bestProg=best;m.best=best.size();m.runDeadline=deadline;
        if(!replayValueSet(parent,best,m.bestSet))throw runtime_error("baseline");
        m.feasSet=m.bestSet; m.loadSet(m.bestSet);remember(m.bestSet);
        while(!expired()){
            ++transitions;
            int idx=rng(bank.size());
            for(int i=0;i<4;++i) {
                int j=rng(bank.size());
                if(bank[j].uses<bank[idx].uses)idx=j;
            }
            if(transitions%13==1)idx=0;
            ++bank[idx].uses;
            auto path=bank[idx].s;
            m.loadSet(path);
            m.feasSet=path;
            m.cfg.cap=2; m.coolingPhase=false;
            kick();harvest();
            if(m.cost()>m.best+2)m.loadSet(path);else ++forks;
            // Distinct conditional graph trajectories; perform a projection
            // between exploration and descent, independent of the clock seed.
            for(int phase=0;phase<2 && !expired();++phase){
                m.cfg.cap=phase?0:2;
                m.cfg.T=phase?0.08:0.26;
                m.cfg.rbFrac=phase?0.72:0.48;
                m.cfg.pMultiExit=phase?0.04:0.15;
                m.cfg.pHubCascade=phase?0.02:0.08;
                m.cfg.pCand3=0.17;m.cfg.chkEvery=-1;
                m.runCore(min(deadline-now_sec(),phase?0.015:0.018),0.040);
                harvest();
                if(m.cost()==m.best)remember(snapshot());
            }
            if(m.cost()<=m.best+1) for(auto v:snapshot())++arrivals[mix(v)&65535];
            if((transitions&127)==0)for(int& x:arrivals)x/=2;
        }
        cerr<<"episodes="<<transitions<<" pulses="<<pulses<<" shallow="<<born
            <<" retained="<<forks<<" neutral="<<neutral<<" archive="<<bank.size()<<"\n";
    }
};
int main(int argc,char**argv){return cli<Islands>(argc,argv);}
