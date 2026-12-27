// v63. Peel an orientation of the support graph and solve a temporary pivot
// from the unaffected closure. Use the live pair table as a rejection filter
// only. Every operand must have a concrete formula in the surviving graph.
#include "../v58-exchange/common.hpp"
using namespace lab;

struct Pivot: Search {
    using Search::Search;
    vector<int> pile, erased;
    vector<pair<int,int>> undo;
    int recent[65536]{},tick=0,rotations[8]{},repaired=0,up=0,escapes=0;
    int strikes=0;
    vector<u64> extras;
    u64 hid(u64 x) {return mix(x)&65535;}
    bool direct(u64 w) {
        auto &m=*e;
        if(w<=1 || m.pt.cnt[m.pt.find(w)]==0 || m.look(w)>=0)return false;
        m.enumerate(w);
        for(int i=0;i<m.nrel;++i){
            auto [u,v,k]=m.rel[i];
            if(k<4 && m.vis[u] && m.vis[v])return true;
        }
        return false;
    }
    bool offer(u64 a,u64 b=0,u64 c=0){
        if(!direct(a) || (b && (a==b||e->look(b)>=0)) ||
           (c && (a==c||b==c||e->look(c)>=0)))return false;
        extras={a}; if(b)extras.push_back(b); if(c)extras.push_back(c);
        return true;
    }
    // An outer inverse step followed by a branch into two pairs, or by
    // two inverse steps and a final pair. Rotate the scan to vary the split.
    bool repair(int x,int count,bool heat) {
        auto &m=*e;
        m.computeKClosure(x,-1);
        u64 t=m.val[x];
        int n=m.nk;
        if(!n)return false;
        extras.clear();
        int offset=rng(n);
        auto one=[&](u64 w){
            if(extras.empty() && (count>1 || recent[hid(w)]<=tick))offer(w);
        };
        if(count>1 || !rng(5))Engine::invUnary(t,one);
        for(int i=0;i<n && extras.empty();++i)Engine::inv(t,m.kv[(i+offset)%n],m.L,one);
        if(!extras.empty())return true;
        int lim=count+int(heat);
        if(lim<2)return false;
        auto split=[&](u64 w){
            if(m.look(w)>=0 || !extras.empty())return;
            int off=rng(n);
            auto pair=[&](u64 p){
                if(extras.empty())offer(p,w);
            };
            Engine::invUnary(w,pair);
            for(int k=0;k<n&&extras.empty();++k)
                Engine::inv(w,m.kv[(k+off)%n],m.L,pair);
        };
        Engine::invUnary(t,split);
        int branches=(count==1?4:(count==2?8:32));
        for(int j=0;j<branches && extras.empty();++j){
            u64 u=m.kv[(j+offset)%n];
            Engine::inv(t,u,m.L,split);
            if(!extras.empty())return true;
            u64 v=m.kv[rng(n)];
            Engine::inv(u,v,m.L,[&](u64 w){
                if(!extras.empty() || m.look(w)>=0)return;
                Engine::inv(t,w,m.L,[&](u64 z){
                    if(extras.empty() && m.pt.cnt[m.pt.find(z)])offer(z,w);
                });
            });
        }
        if(!extras.empty())return true;
        if(lim<3)return false;
        // Draw short quotients and low residuals as the delayed operand.
        for(int j=0;j<(count>=3?12:3) && extras.empty();++j) {
            u64 b=m.kv[rng(n)],d=m.kv[rng(n)];
            Engine::inv(t,b,m.L,[&](u64 w){
                if(!extras.empty()||m.look(w)>=0)return;
                Engine::inv(w,d,m.L,[&](u64 z){
                    if(!extras.empty()||m.look(z)>=0 || z==w)return;
                    int off=rng(n);
                    for(int k=0;k<n&&extras.empty();++k) {
                        Engine::inv(z,m.kv[(k+off)%n],m.L,[&](u64 f){
                            if(extras.empty())offer(f,z,w);
                        });
                    }
                });
            });
        }
        return !extras.empty();
    }

    void push(int x) {
        auto &m=*e;
        int t=m.sup[x]; if(t<0)return;
        int a=m.ta[t],b=m.tb[t],c=m.tc[t];
        for(int i:{a,b,c}) if(i!=x && m.removable(i) && i!=m.freeX&&!m.gone[i])pile.push_back(i);
    }
    void revert() {
        auto &m=*e;
        for(auto i=undo.rbegin();i!=undo.rend();++i)m.sup[i->first]=i->second;
        for(int i:erased)m.gone[i]=m.lost[i]=false;
        m.freeX=-1;
    }
    void change(bool heat) {
        auto &m=*e;
        int x=m.al[rng(m.nal)];
        if(!m.targetSlots.empty() && rng(3)==0)x=m.targetSlots[rng(m.targetSlots.size())];
        if(m.fre(x))return;
        pile.clear();erased.clear();undo.clear();
        m.freeX=x;push(x);
        while (!pile.empty() && erased.size()<4) {
            int j=rng(pile.size()),u=pile[j];
            pile[j]=pile.back();pile.pop_back();
            if(m.gone[u]||!m.tryRemove(u))continue;
            for(auto [i,t]:m.ns){
                undo.emplace_back(i,m.sup[i]);
                push(i);m.sup[i]=t;
            }
            push(u);
            erased.push_back(u);
            m.gone[u]=m.lost[u]=true;
        }
        int count=erased.size();
        if(!count||!repair(x,count,heat)){revert();return;}
        // The successful orientation does not require a real order until
        // it is shorter. All old dependencies on x can be restored together.
        m.freeX=-1;
        for(int i:erased){
            m.gone[i]=m.lost[i]=false;
            recent[hid(m.val[i])]=tick+30;
            m.delFull(i);
        }
        for(u64 w:extras){
            m.addFull(w);m.posv[m.look(w)]=m.posv[x]-0.01;
        }
        m.buildSupport();
        ++rotations[count];
        if(!m.vis[x] || !m.closureOK(-1))throw runtime_error("pivot failed");
        if((int)extras.size()>count)++up;
        if((int)extras.size()<count)++repaired;
        // Reorientable side branches can now pay for the extra work.
        if(heat || rng(6)==0)m.pruneAll(-1);
    }

    void run(){
        auto &m=*e;
        replayValueSet(parent,best,m.bestSet);
        m.feasSet=m.bestSet;m.loadSet(m.bestSet);
        m.best=best.size();m.bestProg=best;
        m.cfg.pMultiExit=0.04;m.cfg.pHubCascade=0.05;
        m.cfg.beamP=0.42;m.cfg.deepP=0.16;
        m.runDeadline=deadline;
        double epoch=now_sec();
        int cycles=0;
        while(!expired()){
            double dt=now_sec()-epoch;
            if(dt>1.5){
                ++cycles;epoch=now_sec();dt=0;
                if(m.cost()>m.best || cycles%4==0)m.loadSet(cycles%4?m.feasSet:m.bestSet);
            }
            m.coolingPhase=dt>0.92;m.cfg.cap=1+cycles%3;
            for(int j=0;j<32;++j) {
                ++tick;
                if(m.pt.used*5>m.pt.mask*3)m.rebuildPairs();
                if(rng(15)==0)m.rebuildMove();
                else change(!m.coolingPhase && m.cost()<m.best+m.cfg.cap && rng(8)==0);
                if((tick&127)==0)m.pruneBitParallel(-1);
                if(m.cost()<m.best)m.onState();
                if(m.best<(int)best.size()){
                    best=m.bestProg;++wins;
                    cerr<<"win steps="<<best.size()<<" t="<<now_sec()-start<<"\n";
                }
            }
            if(m.cost()==m.best && m.initSchedule(false))m.feasSet=m.orderedSet();
        }
        cerr<<"ticks="<<tick<<" r1="<<rotations[1]<<" r2="<<rotations[2]<<" r3="<<rotations[3]
            <<" r4="<<rotations[4]<<" uphill="<<up<<" direct="<<repaired<<"\n";
    }
};
#ifndef SANTA_USE_PIVOT
int main(int argc,char**argv){return cli<Pivot>(argc,argv);}
#endif
