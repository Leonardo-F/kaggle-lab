// v62: remove required outputs from the problem, mix the remaining graph,
// then solve the missing outputs against the changed set. Conditional scores
// are never exported; the full puzzle must pass closure and scheduling.
#include "common.hpp"
using namespace lab;

struct Defer : Search {
    using Search::Search;
    int episodes=0, missing=0, fits=0, ties=0, retained=0;
    vector<u64> current, base;
    Puzzle sub;
    unique_ptr<Engine> aux;
    vector<u64> holes, removed;
    int ncuts=0;
    vector<u64> values(Engine &m) {
        vector<u64> s;
        for(int i=0;i<m.nal;i++)if(!m.isS[m.al[i]])s.push_back(m.av[i]);
        return s;
    }
    bool has(Engine&m,u64 w) {
        if(!m.pt.cnt[m.pt.find(w)])return false;
        m.enumerate(w);
        for(int z=0;z<m.nrel;++z) if(m.rel[z].k<4)return true;
        return false;
    }
    bool fill(Engine&m,u64 x,int cap){
        if(m.look(x)>=0)return true;
        if(cap<=0)return false;
        if(has(m,x)){m.addFull(x);return true;}
        if(cap<2)return false;
        u64 a=0,b=0;
        int choices=0;
        auto one=[&](u64 z){
            if(z==x||m.look(z)>=0)return;
            if(has(m,z) && rng(++choices)==0)a=z;
        };
        Engine::invUnary(x,one);
        for(int i=0;i<m.nal;++i)Engine::inv(x,m.av[i],m.L,one);
        if(!a && cap>=3){
            int off=rng(m.nal);
            auto two=[&](u64 z){
                if(z==x||m.look(z)>=0)return;
                auto check=[&](u64 t){
                    if(t==z||t==x||m.look(t)>=0)return;
                    if(has(m,t) && rng(++choices)==0){a=t;b=z;}
                };
                Engine::invUnary(z,check);
                for(int j=0;j<m.nal;j++)Engine::inv(z,m.av[j],m.L,check);
            };
            for(int i=0;i<m.nal && choices<4;++i)Engine::inv(x,m.av[(off+i)%m.nal],m.L,two);
            // Fork completions with one independent pair on each side.
            if(!a) {
                for(int i=0; i<m.nal && !a; ++i) for(int j=0;j<=i && !a;++j) {
                    Engine::inv(m.av[i],m.av[j],m.L,[&](u64 w){
                        if(a||w==x||m.look(w)>=0)return;
                        Engine::inv(x,w,m.L,[&](u64 z){
                            if(!a&&z!=x&&z!=w&&m.look(z)<0&&has(m,z)) {a=w;b=z;}
                        });
                    });
                }
            }
        }
        if(!a)return false;
        m.addFull(a);
        if(b)m.addFull(b);
        if(!has(m,x))return false;
        m.addFull(x);
        return true;
    }
    bool evaluate(vector<u64> &s) {
        auto &m=*e;
        // A removed target can still be present in the initial residual if
        // another sink uses it, then disappear later. Restore every requirement.
        s.insert(s.end(),holes.begin(),holes.end());
        m.loadSet(s);
        if(!m.closureOK(-1))return false;
        m.pruneBitParallel(-1);
        if(m.cost()>(int)best.size())return false;
        ++fits;
        s=values(m);
        if(s.size()<best.size()){
            if(attempt(s,"defer",-1)){
                replayValueSet(parent,best,base); current=base;
                return true;
            }
        }else if(s.size()==best.size() && s!=current) {
            ++ties;
            if(rng(3)){current=s;return true;}
        }
        return false;
    }
    bool restore(const vector<u64>&s) {
        auto &m=*aux;
        // Re-enable the original cone without locking its recipe. If its
        // boundary disappeared try constructing the missing outputs anew.
        vector<u64> trial=s;
        trial.insert(trial.end(),removed.begin(),removed.end());
        if(evaluate(trial)) {++retained;return true;}
        m.loadSet(s);
        int limit=best.size();
        vector<u64> want;
        for(u64 x:holes)if(m.look(x)<0)want.push_back(x);
        if(want.empty())return false;
        int left=want.size();
        for(u64 x:want) {
            if(!fill(m,x,limit-m.cost()-(--left)))return false;
        }
        trial=values(m);
        return evaluate(trial);
    }
    void run(){
        if(!replayValueSet(parent,best,base))throw runtime_error("baseline");
        current=base; sub=parent;
        aux=make_unique<Engine>(sub,rng.next());
        auto &m=*aux;
        m.relaxMode=true;m.cfg.relaxRegs=384; m.cfg.chkEvery=-1;
        m.cfg.pMultiExit=0.03;m.cfg.pHubCascade=0.02;
        m.cfg.deepP=0.1;m.cfg.beamP=0.1;
        while(!expired()){
            ++episodes;
            if(episodes%37==0)current=base;
            sub.targets=parent.targets;
            holes.clear();
            int count=min<int>(sub.targets.size()-1,1+(rng(5)==0?rng(5):rng(2)));
            if(count<1)break;
            while((int)holes.size()<count) {
                size_t j=rng(sub.targets.size());
                holes.push_back(sub.targets[j]);
                sub.targets[j]=sub.targets.back();
                sub.targets.pop_back();
            }
            m.loadSet(current);
            m.pruneBitParallel(-1);
            removed.clear();
            for(u64 x:current)if(m.look(x)<0)removed.push_back(x);
            if(removed.size()<2 || removed.size()>15)continue;
            ++ncuts;
            missing+=removed.size();
            m.bestSet=m.feasSet=values(m); m.best=m.cost();
            m.cfg.cap=1+rng(2);
            m.cfg.T=0.20+rng.u()*0.12;
            // Separate cursors across phases. No score of the transient
            // task is accepted, even when the conditional solution shrinks.
            for(int t=0;t<3 && !expired();++t){
                auto saved=m.bestSet;
                m.rbTime=m.beamTime=m.schedTime=0;
                m.runCore(min(deadline-now_sec(),0.002*(1<<t)),1.0);
                if(!m.closureOK(-1))throw runtime_error("damaged residual");
                auto cur=values(m);
                auto champion=m.bestSet;
                if(champion.size()<saved.size() && restore(champion)) break;
                if(cur.size()<=saved.size() && restore(cur))break;
                m.loadSet(cur);
            }
        }
        cerr<<"episodes="<<episodes<<" cuts="<<ncuts<<" removed="<<missing<<" fits="<<fits
            <<" ties="<<ties<<" oldboundary="<<retained<<"\n";
    }
};

int main(int argc,char**argv){return cli<Defer>(argc,argv);}
