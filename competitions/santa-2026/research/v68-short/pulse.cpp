// v79. A neutral exchange changes the support count of O(n) values.
// Put newly available bridges at the front of a short-lived priority queue.
// Remember the introducing operand as well as the bridge. A stale entry
// must pass the normal Guide support checks before the graph is changed.
#define SANTA_USE_GUIDE
#include "guide.cpp"
struct Pulse:Guide {
    using Guide::Guide;
    struct Link{u64 w,owner;int slot,until;double score;};
    vector<Link> q;
    int passed[65536]{},added[65536]{};
    long long scanned=0,issued=0,fired=0,followed=0,chained=0,deep=0;
    int chain=0,last=-1;
    void emit(int s){
        auto &m=*e;
        u64 x=m.val[s];
        ++scanned;
        auto take=[&](u64 v){
            if(v<=1)return;
            int cnt=m.pt.cnt[m.pt.find(v)];
            if(cnt<2||m.look(v)>=0)return;
            int id=hid(v^mix(x)),p=hid(v);
            if(passed[id]>tick || added[p]>tick)return;
            // The dormancy term is tied to this particular relation.
            double score=rng.u()+min(cnt-2,4)*0.18+min(1.0,(tick-passed[id])*0.0002);
            passed[id]=tick+110;added[p]=tick+6;
            Link entry{v,x,s,tick+90,score};
            ++issued;
            if(q.size()<20)q.push_back(entry);
            else {
                int j=rng(q.size());
                if(q[j].until<tick||q[j].score<score)q[j]=entry;
            }
        };
        Engine::invUnary(x,take);
        for(int j=0;j<m.nal;++j)Engine::inv(x,m.av[j],m.L,take);
    }
    u64 next(){
        auto &m=*e;
        while(!q.empty()){
            int j=rng(q.size());
            for(int a=0;a<2;++a){
                int k=rng(q.size());
                if(q[k].score>q[j].score)j=k;
            }
            auto d=q[j];q[j]=q.back();q.pop_back();
            if(d.until<tick||!m.alive[d.slot]||m.val[d.slot]!=d.owner||
               m.look(d.w)>=0||m.pt.cnt[m.pt.find(d.w)]<2)continue;
            ++fired;return d.w;
        }
        return 0;
    }
    void run(){
        auto &m=*e;
        replayValueSet(parent,best,m.bestSet);m.best=best.size();m.bestProg=best;
        m.feasSet=m.bestSet;m.runDeadline=deadline;m.loadSet(m.bestSet);
        m.cfg.beamP=0.34;m.cfg.deepP=0.17;m.cfg.pMultiExit=0.10;m.cfg.pHubCascade=0.07;
        int loops=0;
        while(!expired()){
            ++loops;
            m.cfg.cap=1+(loops/170)%3;
            m.coolingPhase=loops%170>112;
            for(int j=0;j<128&&!expired();++j){
                ++tick;
                if(m.pt.used*5>m.pt.mask*3)m.rebuildPairs();
                bool hot=!m.coolingPhase&&m.cost()<m.best+m.cfg.cap;
                if(!rng(38)){
                    if(last>=0&&m.alive[last]&&rng(2)&&!m.inc[last].empty()){
                        int t=m.inc[last][rng(m.inc[last].size())];
                        int r=m.ta[t]==last?m.tc[t]:m.ta[t];
                        m.rebuildMove(r);++deep;
                    }else m.rebuildMove();
                }else if(!rng(28))change(hot&&!rng(18));
                else{
                    u64 w=rng(4)?next():0;
                    auto moves0=moves+repairWins;
                    swapMove(hot&&!rng(w?10:22),w);
                    if(moves+repairWins>moves0){
                        if(w){++followed;if(++chain>=2)++chained;}
                        else chain=0;
                        last=priority;
                        if(last>=0&&m.alive[last])emit(last);
                    }
                }
                if(m.cost()<m.best)m.onState();
                if(m.best<(int)best.size()&&captureEngineBest())
                    cerr<<"win t="<<now_sec()-start<<" steps="<<best.size()<<" tick="<<tick<<"\n";
            }
            if(loops%4==0)m.pruneAll(-1);
            if(loops%31==0){
                m.pruneBitParallel(-1);
                if(m.cost()==m.best&&m.initSchedule(false))m.feasSet=m.orderedSet();
            }
            if(loops%170==0&&m.cost()>m.best)m.loadSet(m.feasSet);
            if(loops%1020==0)m.loadSet(m.bestSet);
            if(loops%203==0)check();
        }
        check();captureEngineBest();
        cerr<<"ticks="<<tick<<" scans="<<scanned<<" queued="<<issued<<" fired="<<fired
            <<" followed="<<followed<<" chains="<<chained<<" targeted="<<deep<<"\n";
    }
};
int main(int argc,char **argv){return cli<Pulse>(argc,argv);}
