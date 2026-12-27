// v82: remove a connected cluster. Don't designate its exits in advance.
// Restore any newly disconnected value from the surviving closure, then
// propagate to a fixed point. Drop all still missing non-target nodes.
#define SANTA_USE_GUIDE
#include "guide.cpp"
struct Isolate: Guide {
    using Guide::Guide;
    long long blocks=0,draws=0,extended=0,back=0,discarded=0,better=0,promoted=0;
    int burnt[65536]{};
    vector<int> cut,unreached,added,edges;
    bool complete(){
        auto &m=*e;
        for(int i:m.targetSlots)if(!m.vis[i])return false;
        return true;
    }
    // Sample the frontier from either direction of a live relation.
    int lostRoot(){
        auto &m=*e;
        int p=-1;double score=-1;
        if(unreached.empty())return p;
        for(int j=0;j<16;++j){
            int s=unreached[rng(unreached.size())];
            if(m.vis[s]||m.gone[s])continue;
            int gate=0;
            for(int t:m.inc[s]){
                int a=m.ta[t],b=m.tb[t],c=m.tc[t];
                if(m.gone[a]||m.gone[b]||m.gone[c])continue;
                gate+=int(m.vis[a]||m.vis[b]||m.vis[c]);
            }
            double v=rng.u()+min(gate,3)*0.31+(m.isT[s]?0.38:0);
            if(v>score){score=v;p=s;}
        }
        return p;
    }
    bool bridge(int x,int room){
        auto &m=*e;
        int off=rng(m.nk);
        u64 w=0,v=0;
        int tries=0;
        auto take=[&](u64 a){
            if(w||a<=1||m.look(a)>=0||burnt[hid(a)]>tick||m.pt.cnt[m.pt.find(a)]<2)return;
            ++draws;
            if(direct(a))w=a;
        };
        // A single new value can make several old values reachable.
        Engine::invUnary(m.val[x],take);
        for(int i=0;i<m.nk&&!w;++i)Engine::inv(m.val[x],m.kv[(off+i)%m.nk],m.L,take);
        if(!w && room>=2){
            auto outer=[&](u64 b){
                if(w||b<=1||m.look(b)>=0||burnt[hid(b)]>tick||++tries>10)return;
                auto inner=[&](u64 a){
                    if(w||a<=1||a==b||m.look(a)>=0||!m.pt.cnt[m.pt.find(a)])return;
                    if(direct(a)){w=a;v=b;}
                };
                int from=rng(m.nk);
                Engine::invUnary(b,inner);
                for(int j=0;j<m.nk&&!w;++j)Engine::inv(b,m.kv[(from+j)%m.nk],m.L,inner);
            };
            Engine::invUnary(m.val[x],outer);
            for(int i=0;i<m.nk&&!w&&tries<10;++i)Engine::inv(m.val[x],m.kv[(off+i)%m.nk],m.L,outer);
        }
        if(!w)return false;
        for(auto a:{w,v})if(a){
            m.enumerate(a);
            int p=m.addLight(a);added.push_back(p);
            m.posv[p]=m.posv[x]-0.15;
        }
        m.computeKClosure(-1,-1);
        if(!m.vis[x])throw runtime_error("unrecovered endpoint");
        ++extended;
        return true;
    }
    void grow(int s){
        auto &m=*e;
        cut.push_back(s);m.gone[s]=true;
        for(int t:m.inc[s])for(int a:{m.ta[t],m.tb[t],m.tc[t]})
            if(!m.gone[a]&&m.removable(a))edges.push_back(a);
    }
    void fragment(bool hot){
        auto &m=*e;
        int s=m.al[rng(m.nal)];
        if(!m.removable(s))return;
        cut.clear();edges.clear();added.clear();unreached.clear();
        grow(s);int width=2+rng(4);
        while(!edges.empty()&&(int)cut.size()<width){
            int j=rng(edges.size()),z=edges[j];edges[j]=edges.back();edges.pop_back();
            if(!m.gone[z])grow(z);
        }
        if(cut.size()==1){m.gone[s]=false;return;}
        ++blocks;
        m.computeKClosure(-1,-1);
        for(int i=0;i<m.nal;++i)if(!m.vis[m.al[i]]&&!m.gone[m.al[i]])unreached.push_back(m.al[i]);
        int cap=int(cut.size())+int(hot);
        if(unreached.size()<35){
            int fail=0;
            while(!complete() && int(added.size())<cap && fail<4){
                int x=lostRoot();
                if(x<0||!bridge(x,cap-int(added.size())))++fail;
                else fail=0;
            }
        }
        bool ok=complete();
        vector<pair<u64,double>> replacements;
        if(ok)for(int x:added)replacements.emplace_back(m.val[x],m.posv[x]);
        for(auto it=added.rbegin();it!=added.rend();++it)m.delLight(*it);
        for(int x:cut)m.gone[x]=false;
        if(!ok)return;
        int base=m.cost();
        for(int x:cut){burnt[hid(m.val[x])]=tick+9;m.delFull(x);}
        for(int x:unreached)if(!m.vis[x]){
            if(!m.removable(x))throw runtime_error("target");
            m.delFull(x);++discarded;
        }
        for(auto [a,pos]:replacements){
            m.addFull(a);m.posv[m.look(a)]=pos;
        }
        m.buildSupport();m.zeroed.clear();
        if(!m.closureOK(-1))throw runtime_error("bad restoration");
        m.pruneAll(-1);
        ++back;
        better+=m.cost()<base;promoted+=m.cost()>base;
    }
    void run(){
        auto &m=*e;
        replayValueSet(parent,best,m.bestSet);
        m.best=best.size();m.bestProg=best;m.feasSet=m.bestSet;m.runDeadline=deadline;
        m.loadSet(m.bestSet);
        m.cfg.beamP=0.25;m.cfg.deepP=0.12;
        int block=0;
        while(!expired()){
            ++block;
            m.cfg.cap=1+(block/79)%3;m.coolingPhase=block%79>48;
            for(int k=0;k<100&&!expired();++k){
                ++tick;
                if(m.pt.used*5>m.pt.mask*3)m.rebuildPairs();
                bool heat=!m.coolingPhase&&m.cost()<m.best+m.cfg.cap;
                int a=rng(100);
                if(a<2)m.rebuildMove();
                else if(a<11)fragment(heat&&!rng(3));
                else if(a<15)change(heat&&!rng(17));
                else swapMove(heat&&!rng(26));
                if(m.cost()<m.best)m.onState();
                if(m.best<(int)best.size()&&captureEngineBest())
                    cerr<<"win steps="<<best.size()<<" t="<<now_sec()-start<<" tick="<<tick<<"\n";
            }
            if(block%5==0)m.pruneAll(-1);
            if(block%21==0){
                m.pruneBitParallel(-1);
                if(m.cost()==m.best&&m.initSchedule(false))m.feasSet=m.orderedSet();
            }
            if(block%79==0&&m.cost()>m.best)m.loadSet(m.feasSet);
            if(block%869==0)m.loadSet(m.bestSet);
            if(block%193==0)check();
        }
        check();
        cerr<<"ticks="<<tick<<" clusters="<<blocks<<" draws="<<draws<<" retraced="<<extended
            <<" restored="<<back<<" absent="<<discarded<<" gain="<<better<<" paid="<<promoted<<"\n";
    }
};
int main(int argc,char **argv){return cli<Isolate>(argc,argv);}
