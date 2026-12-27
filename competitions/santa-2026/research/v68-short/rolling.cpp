// v69. Truncated replica exchange with recency-weighted branch rebuilding.
// Each lane evolves independently until an exchange. Hot lanes may carry
// work still needing deletion; cold lanes can accept only closed cheap states.
#define SANTA_USE_PIVOT
#include "../v63-search/pivot.cpp"
struct Rolling: Pivot {
    using Pivot::Pivot;
    struct Lane {
        vector<u64> values;
        int stale=0;
        int age=0;
        int cut=0;
    };
    static constexpr int B=65536;
    int visited[B]{},last[B]{},round=0;
    long long attempts=0,turns=0,switches=0,distant=0,reboots=0,plateaus=0;
    Lane lane[4];
    vector<u64> snapshot(){
        auto &m=*e;
        vector<u64> ret; ret.reserve(m.cost());
        for(int j=0;j<m.nal;++j)if(!m.isS[m.al[j]])ret.push_back(m.av[j]);
        return ret;
    }
    void record(){
        auto &m=*e;
        if(m.cost()>=m.best)return;
        if(!m.closureOK(-1))throw runtime_error("closure");
        m.onState();
        if(m.best<(int)best.size()){
            if(!verifyProgExact(parent,m.bestProg))throw runtime_error("invalid");
            ++wins; best=m.bestProg;
            cerr<<"win steps="<<m.best<<" t="<<now_sec()-start<<" round="<<round<<"\n";
        }
    }
    void rotate(int k) {
        auto &m=*e;
        int x=-1;
        double top=-1e20;
        for(int i=0;i<8;++i){
            int s=m.al[rng(m.nal)];
            if(m.fre(s)||m.sup[s]<0)continue;
            int h=hid(m.val[s]);
            int t=m.sup[s],paid=0;
            double rating=rng.u()*2.5;
            for(int p:{m.ta[t],m.tb[t],m.tc[t]})if(p!=s&&m.removable(p)) {
                ++paid;
                int key=hid(m.val[p]);
                rating+=min(1.25,visited[key]*0.028)+(m.crit[p]<=1?0.45:-0.8);
            }
            if(!paid)continue;
            if(last[h]+17>tick)rating-=1;
            if(k>=2 && m.isT[s])rating+=1.1;
            if(rating>top){x=s;top=rating;}
        }
        if(x<0)return;
        last[hid(m.val[x])]=tick;
        ++attempts;
        if(m.rebuildMove(x))++turns;
    }
    void descent(int k) {
        auto &m=*e;
        auto &a=lane[k];
        if(a.stale>10||int(a.values.size())>m.best+3){
            ++reboots;a.values=lane[0].values;a.stale=0;
        }
        m.loadSet(a.values);
        m.cfg.cap=k;
        m.cfg.beamP=k>=2?0.26:0.10;
        m.cfg.deepP=k>=2?0.14:0.06;
        m.cfg.p2Root=k>=2?0.04:0;
        m.cfg.pMultiExit=0.065; m.cfg.pHubCascade=0.10;
        int count=520+80*k;
        int limit=m.best+k;
        for(int j=0;j<count && !expired();++j){
            ++tick;
            if(m.pt.used*5>m.pt.mask*3)m.rebuildPairs();
            m.coolingPhase= k==0 || j>=count*4/5;
            bool heat=!m.coolingPhase && m.cost()<limit;
            int r=rng(100);
            if(r<6)m.rebuildMove();
            else if(r<21)rotate(k);
            else change(heat&&rng(25)<(1+k));
            if(m.cost()<m.best)record();
            if((j&127)==127)m.pruneBitParallel(-1);
        }
        m.pruneAll(-1);record();
        if(!m.closureOK(-1))throw runtime_error("rebuild");
        a.values=snapshot();++a.age;
        a.stale=m.cost()<=m.best?0:a.stale+1;
        if(m.cost()==m.best)++plateaus;
        if(visited[0]<0)throw runtime_error("counter");
        for(u64 w:a.values)++visited[hid(w)];
    }
    void exchange(int a,int b){
        auto &p=lane[a],&q=lane[b];
        if(int(q.values.size())>e->best+a)return;
        int d=0;
        for(auto w:p.values)if(find(q.values.begin(),q.values.end(),w)==q.values.end())++d;
        if(!d)return;
        if(p.values.size()>q.values.size()||d>5||!rng(2)){
            swap(p,q);++switches;if(d>=14)++distant;
        }
    }
    void run(){
        auto &m=*e;
        replayValueSet(parent,best,m.bestSet);
        m.best=best.size();m.bestProg=best;m.feasSet=m.bestSet;m.runDeadline=deadline;
        for(auto &a:lane)a.values=m.bestSet;
        while(!expired()){
            ++round;
            for(int k=3;k>=0 && !expired();--k){
                descent(k);
                if(k<3)exchange(k,k+1);
                if(k && !lane[k].stale && !rng(3))exchange(0,k);
            }
            if(round%41==0){lane[3].values=m.bestSet;lane[3].stale=0;}
            if(round%13==0)for(int &i:visited)i/=2;
        }
        cerr<<"rounds="<<round<<" proposals="<<attempts<<" turns="<<turns<<" switches="<<switches
            <<" distant="<<distant<<" reboots="<<reboots<<" equal="<<plateaus<<" ticks="<<tick<<"\n";
    }
};
int main(int argc,char**argv){return cli<Rolling>(argc,argv);}
