#pragma once
// Reuse only the checked arithmetic, parsers, hypergraph and register scheduler
// of the unchanged Apache-2.0 v21 snapshot. See ../v21/NOTICE.md for credits.
#define main santa_v21_reference_main
#include "../v21/v21_triwalk_pro.cpp"
#undef main
#include <bitset>
#include <map>
#include <numeric>
#include <span>

namespace lab {
using namespace std;
using Prog = vector<array<int, 4>>;
using Mask = bitset<384>;
inline u64 mix(u64 x) {
    x ^= x >> 29;
    x *= 0x9e3779b97f4a7c15ULL;
    return x ^ (x >> 28);
}

struct Graph {
    int starts, n;
    u64 L;
    vector<u64> v;                       // topological index
    unordered_map<u64, int> idx;
    vector<int> a, b, refs;
    vector<Mask> anc;                     // includes self
    vector<vector<int>> cone;             // root first
    vector<int> roots;
    Mask target;

    explicit Graph(const Puzzle &p) : L(p.L) {
        if (!verifyProgExact(p, p.prog)) throw runtime_error("invalid parent");
        vector<int> reg(p.regs);
        auto add = [&](u64 x, int l, int r) {
            if (idx.count(x)) return idx.at(x);
            int i = v.size();
            v.push_back(x); idx[x] = i;
            a.push_back(l); b.push_back(r); refs.push_back(0);
            Mask used;
            if (l >= 0) {
                refs[l]++; if (r != l) refs[r]++;
                used = anc[l] | anc[r];
            }
            anc.push_back(used.set(i));
            return i;
        };
        for (int i=0; i<(int)p.start.size(); ++i) reg[i]=add(p.start[i],-1,-1);
        starts = v.size();
        for (auto [op,s,t,d] : p.prog) {
            int l=reg[s], r=reg[t];
            u64 x;
            if (!eval_op_exact(op,v[l],v[r],L,x)) throw runtime_error("arithmetic");
            reg[d]=add(x,l,r);
        }
        for (u64 val : p.targets) {
            int i=idx.at(val);
            target.set(i); refs[i]++;
        }
        n=v.size(); cone.resize(n);
        for (int i=starts; i<n; ++i) {
            auto remaining=refs;
            auto &c=cone[i];
            c.push_back(i);
            for (int j=0; j<(int)c.size(); ++j) {
                int x=c[j];
                auto release=[&](int y) {
                    if (y>=starts && --remaining[y]==0) c.push_back(y);
                };
                release(a[x]); if (a[x]!=b[x]) release(b[x]);
            }
            if (c.size()>=2) roots.push_back(i);
        }
        stable_sort(roots.begin(),roots.end(),[&](int x,int y){
            if (cone[x].size()!=cone[y].size()) return cone[x].size()>cone[y].size();
            return v[x]<v[y];
        });
    }

    // Every prefix of a cone is safe to remove. Later nodes have no
    // surviving consumer except an earlier node in the prefix.
    Mask drop(int r, int count) const {
        Mask m;
        for (int j=1;j<count;++j) m.set(cone[r][j]);
        return m;
    }
};

struct Search {
    const Puzzle &parent;
    double start, deadline;
    Rng rng;
    unique_ptr<Engine> e;
    Prog best;
    int closures=0, logical=0, rejects=0, wins=0;
    unordered_set<u64> failed;
    string policy;

    Search(const Puzzle& p, u64 seed, double secs, string flags)
      :parent(p), start(now_sec()), deadline(start+secs), rng(seed),
       e(make_unique<Engine>(p,seed)), best(p.prog), policy(std::move(flags)) {}
    bool expired() const {return now_sec() >= deadline;}
    // Engine::rebuildMove can itself call onState(). Its best may already
    // have dropped before the outer walk compares cost() with e->best.
    bool captureEngineBest() {
        if(e->bestProg.empty() || e->bestProg.size()>=best.size())return false;
        if(!verifyProgExact(parent,e->bestProg))throw runtime_error("invalid engine incumbent");
        best=e->bestProg;
        ++wins;
        return true;
    }
    bool attempt(const vector<u64> &s, const char* tag, int root) {
        u64 stamp=0;
        for (u64 x:s) stamp ^= mix(x);
        if (!failed.insert(stamp).second) return false;
        ++closures;
        e->loadSet(s);
        if (!e->closureOK(-1)) return false;
        e->pruneBitParallel(-1);
        if (e->cost()>=(int)best.size()) return false;
        ++logical;
        Prog prog;
        bool ok=e->schedule(prog,5,12000,false,(int)best.size()-1);
        if (!ok && !expired()) ok=e->schedule(prog,6,40000,true,(int)best.size()-1);
        if (!ok) { ++rejects; return false; }
        if (prog.size()>=best.size() || !verifyProgExact(parent,prog))
            throw runtime_error("illegal improvement");
        cerr<<"win "<<tag<<" root="<<root<<" old="<<best.size()<<" new="<<prog.size()
            <<" t="<<now_sec()-start<<"\n";
        best=std::move(prog); ++wins;
        return true;
    }
    bool attempt(const Graph& g, int root, const Mask& deleted, span<const u64> extras, const char* tag) {
        vector<u64> s; s.reserve(g.n+extras.size());
        for(int i=g.starts;i<g.n;++i) {
            if (i==root) s.insert(s.end(),extras.begin(),extras.end());
            if (!deleted[i]) s.push_back(g.v[i]);
        }
        return attempt(s,tag,root);
    }
};

template<class Solver>
int cli(int argc,char**argv) {
    CPU_CLOCK=true;
    map<string,string> arg;
    for (int i=1; i<argc; ++i) {
        string k=argv[i];
        if (k=="--cpu"||k=="--multi-temp") continue;
        if (i+1>=argc) throw runtime_error("missing argument");
        arg[k]=argv[++i];
    }
    auto puzzles=loadPuzzlesCsv(arg.at("--puzzles"));
    auto progs=loadSubmissionCsv(arg.at("--in-csv"));
    u64 seed=stoull(arg.at("--seed"));
    double seconds=stod(arg.at("--time"));
    ifstream ids(arg.at("--ids-file"));
    if (!ids || seconds<=0) throw runtime_error("bad input");
    ofstream out(arg.at("--out-csv"));
    out<<"id,program\n";
    string k;
    while (ids>>k) {
        auto p=puzzles.at(k);
        p.prog=progs.at(k);
        Solver solver(p,seed ^ (stoull(k.substr(k.rfind('_')+1))*0x9e3779b97f4a7c15ULL),seconds,arg["--policy"]);
        solver.run();
        if(solver.captureEngineBest())
            cerr<<"captured engine incumbent steps="<<solver.best.size()<<"\n";
        if (solver.best.size()>p.prog.size() || !verifyProgExact(p,solver.best)) throw runtime_error(k);
        cerr<<k<<" before="<<p.prog.size()<<" after="<<solver.best.size()
            <<" attempts="<<solver.closures<<" logical="<<solver.logical
            <<" regfail="<<solver.rejects<<" wins="<<solver.wins<<" cpu="<<now_sec()-solver.start<<"\n";
        out<<k<<",\"";
        for (char c:serializeProgJson(solver.best)) {
            if (c=='"') out<<'"';
            out<<c;
        }
        out<<"\"\n"<<flush;
    }
    return out.good()?0:1;
}
} // namespace lab
