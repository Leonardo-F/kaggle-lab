// v73: choose the prefix boundary by actual live values. Re-optimize it and
// retain the old relative order for the unchanged dependencies of the suffix.
// A shorter but too-wide graph gets a second arithmetic search at fixed cost.
#define SANTA_USE_GUIDE
#include "guide.cpp"
struct Border: Search {
    using Search::Search;
    int cuts=0, oldOrder=0, reductions=0, local=0, rescued=0, failed=0,global=0;
    long long steps=0,ports=0,wide=0;
    vector<u64> tail;
    unordered_map<u64,int> original;
    bool prefix(const Puzzle &p,Puzzle &q){
        Graph g(p);
        if(g.n-g.starts!=(int)p.prog.size()||g.n<29)return false;
        int n=g.n;
        vector<int> last(n,-1);
        for(int i=g.starts;i<n;++i){
            last[g.a[i]]=i;last[g.b[i]]=i;
        }
        vector<int> die(n+1);
        for(int i=0;i<n;++i)if(last[i]>0)++die[last[i]];
        int live=0;
        for(int i=0;i<g.starts;++i)live+=last[i]>=0;
        int r=0;
        double low=1e9;
        int want=g.starts+(n-g.starts)*(45+rng(48))/100;
        bool crowded=!rng(3);
        for(int i=g.starts;i<n-3;++i){
            live+=(last[i]>i)-die[i];
            if(i<g.starts+(n-g.starts)*4/10)continue;
            double rank=abs(i-want)*0.31+(crowded?-0.55:1.2)*live+rng.u()*2.7;
            if(rank<low){low=rank;r=i+1;}
        }
        if(!r)return false;
        tail.clear();q=p;
        q.prog.resize(r-g.starts);q.targets.clear();
        for(int j=g.starts;j<n;++j){
            if(j>=r)tail.push_back(g.v[j]);
            else if(g.target[j]||last[j]>=r)q.targets.push_back(g.v[j]);
        }
        if(q.prog.size()<q.targets.size()+5||q.targets.size()<2)return false;
        if(!verifyProgExact(q,q.prog))throw runtime_error("prefix");
        ++cuts;ports+=q.targets.size();steps+=q.prog.size();
        return true;
    }
    bool inherit(Engine &m,Prog &out,bool strict) {
        int n=m.nal;
        bool fresh[MV]{};
        for(int i=0;i<n;++i){
            int s=m.al[i];
            auto it=original.find(m.val[s]);
            fresh[s]=it==original.end();
            m.posv[s]=fresh[s]?double(n+99):it->second;
        }
        if(!m.initSchedule(false))return false;
        // New operands are placed right before their earliest unchanged use.
        for(int i=(int)m.sc.seq.size()-1;i>=0;--i){
            int s=m.sc.seq[i];
            for(int j:{m.sc.da[s],m.sc.db[s]})if(fresh[j])m.posv[j]=min(m.posv[j],m.posv[s]-0.05);
        }
        for(int trial=0;trial<(strict?5:1);++trial){
            if(!m.initSchedule(trial>0))continue;
            if(m.overflow(parent.regs)>0 && !m.annealOrder(strict?11000:600))continue;
            if(m.emitSchedule(out)&&verifyProgExact(parent,out)){
                ++oldOrder;
                return true;
            }
        }
        return false;
    }
    bool compile(Engine &m,Prog &out,bool strict){
        if(inherit(m,out,strict))return true;
        int cap=(int)best.size()-strict;
        if(!strict)return false;
        return m.schedule(out,2,7500,false,cap);
    }
    bool narrow(const vector<u64> &s,Prog &out){
        auto &m=*e;
        m.loadSet(s);m.best=m.cost();m.cfg.cap=0;m.coolingPhase=true;
        m.cfg.pHubCascade=0.02;m.cfg.pMultiExit=0.04;m.cfg.beamP=0.05;m.cfg.deepP=0.07;
        m.runDeadline=deadline;
        double end=min(deadline,now_sec()+0.11);
        int pass=0;
        while(now_sec()<end){
            ++pass;
            for(int j=0;j<24;++j){
                if(m.pt.used*5>m.pt.mask*3)m.rebuildPairs();
                m.rebuildMove();
            }
            m.pruneAll(-1);
            if(m.cost()>=(int)best.size()){m.loadSet(s);continue;}
            if(!m.closureOK(-1))throw runtime_error("broken repair");
            if(inherit(m,out,pass%5==0))return true;
        }
        if(now_sec()+0.3<deadline&&m.cost()<(int)best.size()){
            m.cfg.regcBeam=128;
            if(m.schedule(out,2,15000,true,(int)best.size()-1))return true;
        }
        return false;
    }
    void recombine(Puzzle &p,vector<u64> s,bool partial){
        auto &m=*e;
        if(partial)s.insert(s.end(),tail.begin(),tail.end());
        m.loadSet(s);
        if(!m.closureOK(-1))throw runtime_error("broken merge");
        m.pruneBitParallel(-1);
        if(m.cost()>(int)best.size())return;
        bool strict=m.cost()<(int)best.size();
        if(strict)++reductions;
        Prog result;
        if(!compile(m,result,strict)){
            if(!strict)return;
            ++wide;
            if(!narrow(s,result)){++failed;return;}
            ++rescued;
        }
        if(!verifyProgExact(parent,result)||result.size()>best.size()||
           (strict&&result.size()==best.size()))throw runtime_error("verification");
        p.prog=result;
        if(result.size()<best.size()){
            best=result;++wins;
            cerr<<"whole-win steps="<<best.size()<<" t="<<now_sec()-start<<"\n";
        }
    }
    void run(){
        Puzzle p=parent;
        Graph g(p);
        for(int j=0;j<g.n;++j)original[g.v[j]]=j;
        while(!expired()){
            int round=cuts+global;
            if(round%13==0)p.prog=best;
            Puzzle q;
            bool partial=round%7!=5 && prefix(p,q);
            if(!partial){q=p;++global;}
            double sec=min(deadline-now_sec(),partial?0.19+rng.u()*0.12:0.25);
            if(sec<0.001)break;
            Guide sub(q,rng.next(),sec,"");
            sub.run();
            if(sub.best.size()<q.prog.size()){
                vector<u64>s;
                if(!replayValueSet(q,sub.best,s))throw runtime_error("part");
                ++local;
                recombine(p,s,partial);
            }else if(sub.e->feasSet.size()<=q.prog.size())recombine(p,sub.e->feasSet,partial);
        }
        cerr<<"cuts="<<cuts<<" global="<<global<<" ports="<<ports<<" steps="<<steps<<" local="<<local
            <<" inherits="<<oldOrder<<" reductions="<<reductions<<" wide="<<wide<<" rescued="<<rescued<<" failed="<<failed<<"\n";
    }
};
int main(int argc,char**argv){return cli<Border>(argc,argv);}
