// v72: extract a closed prefix by value scale or dependency depth. Every
// prefix value read by the frozen suffix is a mandatory subproblem output.
// Only the recomposed, 48-register program for the original puzzle can win.
#define SANTA_USE_GUIDE
#include "guide.cpp"
struct Slice : Search {
    using Search::Search;
    int splitCount=0, whole=0, coreWin=0, same=0, changed=0, fixed=0;
    long long nodes=0,ports=0,logicalWin=0,regReject=0;
    vector<u64> tail,core;
    bool cut(const Puzzle& p,Puzzle& q) {
        Graph g(p);
        if(int(p.prog.size())!=g.n-g.starts)return false;
        q=p;
        int budget=p.prog.size()*(47+rng(43))/100;
        int n=g.n;
        vector<int> peak(n,0),order;
        vector<int> depth(n);
        int mode=rng(4);
        for(int j=g.starts;j<n;++j) {
            peak[j]=max({bitlen64(g.v[j]),peak[g.a[j]],peak[g.b[j]]});
            depth[j]=1+max(depth[g.a[j]],depth[g.b[j]]);
            order.push_back(j);
        }
        auto priority=[&](int j){
            if(mode==0)return j;
            if(mode==1)return depth[j];
            return peak[j];
        };
        stable_sort(order.begin(),order.end(),[&](int a,int b){return priority(a)<priority(b);});
        Mask keep,exit;
        for(int j=0;j<g.starts;++j)keep.set(j);
        for(int i=0;i<budget;++i)keep.set(order[i]);
        for(int j=g.starts;j<n;++j) {
            if(keep[j]){
                if(!keep[g.a[j]]||!keep[g.b[j]])throw runtime_error("prefix not closed");
                if(g.target[j])exit.set(j);
            }else for(int s:{g.a[j],g.b[j]})if(s>=g.starts&&keep[s])exit.set(s);
        }
        tail.clear();core.clear();q.targets.clear();q.prog.clear();
        for(int j=g.starts;j<n;++j){
            if(keep[j]) {
                core.push_back(g.v[j]);
                q.prog.push_back(p.prog[j-g.starts]);
                if(exit[j])q.targets.push_back(g.v[j]);
            }else tail.push_back(g.v[j]);
        }
        if(q.targets.size()<2||q.prog.size()<q.targets.size()+7)return false;
        if(!verifyProgExact(q,q.prog))throw runtime_error("prefix replay");
        ++splitCount;nodes+=q.prog.size();ports+=q.targets.size();
        return true;
    }
    void merge(const vector<u64> &values,Puzzle &p,bool local){
        auto &m=*e;
        vector<u64> s=values;
        if(local)s.insert(s.end(),tail.begin(),tail.end());
        m.loadSet(s);
        if(!m.closureOK(-1))throw runtime_error("suffix closure");
        int n=m.pruneBitParallel(-1);
        if(n>0)++fixed;
        if(m.cost()>(int)best.size())return;
        Prog out;
        int aim=best.size();
        bool strict=m.cost()<aim;
        if(strict){++logicalWin;--aim;}
        if(!m.schedule(out,strict?5:2,strict?14000:1600,false,aim)){
            if(!strict)return;
            if(!m.schedule(out,6,34000,true,aim)){++regReject;return;}
        }
        if(!verifyProgExact(parent,out))throw runtime_error("bad splice");
        p.prog=out;
        if(out.size()<best.size()){
            best=out;++wins;
            cerr<<"splice win t="<<now_sec()-start<<" steps="<<best.size()<<" cut="<<splitCount<<"\n";
        }else ++same;
    }
    void run(){
        Puzzle current=parent;
        vector<u64> initial;
        if(!replayValueSet(parent,best,initial))throw runtime_error("parent");
        while(!expired()){
            int round=splitCount+whole;
            if(round%11==0)current.prog=best;
            Puzzle q;
            bool local=round%5!=4 && cut(current,q);
            if(!local){++whole;q=current;}
            // Use shorter full-graph bursts to change the boundary between cuts.
            double sec=min(deadline-now_sec(),local?0.16+rng.u()*0.18:0.09);
            if(sec<=0.0003)break;
            Guide worker(q,rng.next(),sec,"");
            worker.run();
            vector<u64> s;
            if(!replayValueSet(q,worker.best,s))throw runtime_error("inner");
            if(s.size()<q.prog.size()){
                if(local)++coreWin;
                merge(s,current,local);
            }else if(worker.e->feasSet.size()<=s.size()){
                ++changed;merge(worker.e->feasSet,current,local);
            }
        }
        cerr<<"splits="<<splitCount<<" whole="<<whole<<" nodes="<<nodes<<" ports="<<ports
            <<" subwin="<<coreWin<<" merged="<<changed<<" equal="<<same<<" cascade="<<fixed
            <<" less="<<logicalWin<<" reject="<<regReject<<"\n";
    }
};
int main(int argc,char**argv){return cli<Slice>(argc,argv);}
