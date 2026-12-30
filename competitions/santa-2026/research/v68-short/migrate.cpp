// v77: select a diverse budget-feasible set of multi-output derivations.
// A new helper shared between trees is counted only once. Give the selected
// state a short policy that concentrates on consumers of changed values.
#define SANTA_USE_SKELETON
#include "skeleton.cpp"
struct Migrate : Skeleton {
    using Skeleton::Skeleton;
    int seen[65536]{};
    vector<u64> seedState,fallback;
    double top;
    int selected=0,offered=0,active=0,expensive=0,recovered=0;
    long long spread=0;
    void alternate(const Graph &g,const vector<u64>& z,int forbid) override {
        if(z.size()>best.size()+2 || z.size()+parent.start.size()>=MV-5)return;
        int fresh=0;
        double novelty=0;
        for(auto x:z)if(!g.idx.count(x)){
            ++fresh;novelty+=1.0/(1+seen[mix(x)&65535]);
        }
        if(!fresh)return;
        ++offered;
        double score=log1p(fresh)+0.25*novelty-1.2*(int(z.size())-int(best.size()))
            +rng.u()*2.5+(forbid>=0?0.8:0);
        if(score>top){top=score;seedState=z;selected=fresh;}
    }
    void run(){
        L=parent.L;
        Puzzle p=parent;
        Guide walk(parent,rng.next(),deadline-start,"");
        auto &m=*walk.e;
        m.runDeadline=deadline;m.best=best.size();m.bestProg=best;
        replayValueSet(parent,best,m.bestSet);m.feasSet=m.bestSet;
        m.cfg.beamP=0.40;m.cfg.pMultiExit=0.08;m.cfg.pHubCascade=0.10;m.cfg.deepP=0.14;
        while(!expired()){
            if(builds%19==0)p.prog=best;
            Graph g(p);split(g);
            top=-1e10;seedState.clear();selected=0;
            int off=rng(roots.size());
            for(int j=0;j<(int)roots.size()&&!expired();++j)enumerate(g,roots[(off+j)%roots.size()]);
            for(int j=0;j<4&&!expired();++j) {
                for(int i=roots.size();i>1;--i)swap(roots[i-1],roots[rng(i)]);
                choose(g,-1,0);
                for(int r:eligible){
                    choose(g,r,price[r]+2+(j>1));if(expired())break;
                }
            }
            if(best.size()<m.bestProg.size()){
                m.best=best.size();m.bestProg=best;
                replayValueSet(parent,best,m.bestSet);m.feasSet=m.bestSet;
            }
            if(expired())break;
            if(seedState.empty())seedState=m.feasSet;
            else {++active;spread+=selected;}
            for(auto w:seedState)++seen[mix(w)&65535];
            if(builds%17==0)for(int &n:seen)n/=2;
            m.loadSet(seedState);
            if(!m.closureOK(-1))throw runtime_error("bad tree");
            m.pruneBitParallel(-1);
            bool needs=m.cost()>m.best;
            if(needs)++expensive;
            vector<int> pivots;
            for(int i=0;i<m.nal;++i)if(!g.idx.count(m.av[i])){
                int s=m.al[i];pivots.push_back(s);
                for(int t:m.inc[s])for(int y:{m.ta[t],m.tb[t],m.tc[t]})
                    if(y!=s&&!m.fre(y))pivots.push_back(y);
            }
            double from=now_sec(),dt=m.nal>175?0.27:0.115;
            double end=min(deadline,from+dt);
            m.cfg.cap=needs?2:1;
            while(now_sec()<end){
                m.coolingPhase=now_sec()>from+dt*0.6;
                for(int q=0;q<64;++q){
                    ++walk.tick;
                    if(m.pt.used*5>m.pt.mask*3)m.rebuildPairs();
                    int action=rng(100);
                    bool hot=!m.coolingPhase && m.cost()<m.best+m.cfg.cap;
                    if(action<5){
                        int s=-1;
                        if(!pivots.empty()&&!rng(2))s=pivots[rng(pivots.size())];
                        m.rebuildMove(s);
                    }else if(action<10)walk.change(hot&&!rng(12));
                    else walk.swapMove(hot&&!rng(48));
                    if(m.cost()<m.best)m.onState();
                    if(m.best<(int)best.size()){
                        if(!verifyProgExact(parent,m.bestProg))throw runtime_error("invalid");
                        ++wins;best=m.bestProg;
                        cerr<<"win steps="<<best.size()<<" t="<<now_sec()-start<<" spread="<<selected<<"\n";
                    }
                    if(!(q&15)&&now_sec()>=end)break;
                }
                if(!rng(5))m.pruneAll(-1);
            }
            if(expired())break;
            m.pruneBitParallel(-1);
            if(needs && m.cost()<=m.best)++recovered;
            if(!m.closureOK(-1))throw runtime_error("open graph");
            Prog q;
            if(m.cost()<=m.best && m.schedule(q,2,2200,false,m.best) && verifyProgExact(parent,q)){
                p.prog=q;replayValueSet(p,q,m.feasSet);
                if(q.size()<best.size()){
                    best=q;m.best=q.size();m.bestProg=q;m.bestSet=m.feasSet;++wins;
                }
            }else p.prog=best;
        }
        cerr<<"builds="<<builds<<" offered="<<offered<<" selected="<<active<<" spread="<<spread
            <<" grew="<<expensive<<" restored="<<recovered<<" shorter="<<sized<<"\n";
    }
};
int main(int argc,char**argv){return cli<Migrate>(argc,argv);}
