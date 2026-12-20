#pragma once
#include "network.hpp"
#include <chrono>
#include <ctime>
#include <sstream>

namespace joint::equal_length {
inline const unordered_set<I>& originals() {
    static auto result=[] {
        const char* input=getenv("SANTA_ORIGINAL_TARGETS");
        if (!input) throw logic_error("missing original targets");
        istringstream in(input);
        unordered_set<I> out;
        I x;
        while (in>>x) out.insert(x);
        return out;
    }();
    return result;
}
inline bool active() {
    const char* arm=getenv("SANTA_EQUAL_ARM");
    if (!arm || (string(arm)!="A" && string(arm)!="B"))
        throw logic_error("missing A/B arm");
    return string(arm)=="B";
}
inline bool same(const Graph& a,const Graph& b) {
    return a.size()==b.size() && equal(a.begin(),a.end(),b.begin(),[](Step x,Step y){
        return tie(x.v,x.a,x.b,x.op)==tie(y.v,y.a,y.b,y.op);
    });
}
// Original-target-induced dependency subgraph. Reverse topological DP gives
// shortest distance to any already-covered original target and distinct users.
inline int depth_count(const Graph& prefix,const Graph& extra) {
    vector<Step> g=prefix;
    g.insert(g.end(),extra.begin(),extra.end());
    unordered_map<I,int> pos;
    pos.reserve(g.size()*2);
    for (int i=0;i<int(g.size());++i) pos.emplace(g[i].v,i);
    const int inf=1000000;
    vector<int> dist(g.size(),inf), users(g.size());
    for (int i=int(g.size())-1;i>=0;--i) {
        if (originals().count(g[i].v)) dist[i]=0;
        if (dist[i]==inf) continue;
        auto edge=[&](I v) {
            auto j=pos.find(v);
            if (j!=pos.end()) {
                ++users[j->second];
                dist[j->second]=min(dist[j->second],dist[i]+1);
            }
        };
        edge(g[i].a);
        if (g[i].b!=g[i].a) edge(g[i].b);
    }
    int d=0;
    for (int i=0;i<int(g.size());++i)
        d+=dist[i]>=3 && dist[i]<inf && users[i]==1 && !originals().count(g[i].v);
    return d;
}

inline int attempt=-1;
inline clock_t started;
inline chrono::steady_clock::time_point wall;
inline void begin(int j) {
    attempt=j;
    started=clock();
    wall=chrono::steady_clock::now();
}
inline void graph_json(const Graph& g) {
    cerr << "[";
    bool first=true;
    for (auto e:g) {
        if (!first) cerr << ",";
        first=false;
        cerr << "[" << e.v << ",\"" << e.op << "\"," << e.a << "," << e.b << "]";
    }
    cerr << "]";
}
inline void choice(I target,int prefix,int added,int offered,int before,int after,bool switched) {
    cerr << "@choice {\"attempt\":" << attempt << ",\"target\":" << target
         << ",\"prefix\":" << prefix << ",\"added\":" << added
         << ",\"eligible_alternatives\":" << offered << ",\"D_old\":" << before
         << ",\"D_best\":" << after << ",\"switched\":" << switched << "}\n";
}
inline bool traced_rescue(const Puzzle& p,Graph& g,Random& rng,int iterations,bool fallback=false) {
    // Copy only for audit; use the original rescue, original RNG and budget.
    Graph before=g;
    bool ok=rescue(p,g,rng,iterations);
    double cpu=double(clock()-started)/CLOCKS_PER_SEC;
    double elapsed=chrono::duration<double>(chrono::steady_clock::now()-wall).count();
    cerr << "@attempt {\"attempt\":" << attempt << ",\"fallback\":" << fallback
         << ",\"native_ok\":" << ok << ",\"cpu_seconds\":" << cpu
         << ",\"wall_seconds\":" << elapsed << ",\"before\":";
    graph_json(before);
    cerr << ",\"after\":";
    if (ok) graph_json(g); else cerr << "null";
    cerr << "}\n";
    return ok;
}
} // namespace joint::equal_length
