#pragma once
#include "network.hpp"
#include <sstream>

namespace joint::paired {
inline bool enabled() {
    const char* x=getenv("SANTA_PAIR_ARM");
    return x && string(x)=="B";
}
inline const unordered_set<I>& originals() {
    static const auto values=[] {
        unordered_set<I> out;
        const char* s=getenv("SANTA_PAIR_ORIGINALS");
        if(s) { istringstream in(s); I x; while(in>>x)out.insert(x); }
        return out;
    }();
    return values;
}
inline int attempt=-1;
inline void begin(int j) { attempt=j; }
inline void scheduled(bool legal,int nodes) {
    cerr<<"@schedule {\"attempt\":"<<attempt<<",\"legal\":"<<(legal?"true":"false")
        <<",\"raw_nodes\":"<<nodes<<"}\n";
}
// Observe existing scored proposals without changing incumbent, RNG or pruning.
// Keep four short distinct value sets; stable ties, never search additional paths.
inline vector<I> keys(const Graph& g) {
    vector<I> v; for(auto e:g)v.push_back(e.v);
    sort(v.begin(),v.end()); return v;
}
inline void observe(vector<Graph>& keep,const Graph& g) {
    if(keep.size()==4 && g.size()>=keep.back().size())return;
    auto k=keys(g);
    for(auto& x:keep)if(keys(x)==k)return;
    auto pos=upper_bound(keep.begin(),keep.end(),g.size(),
        [](size_t n,const Graph& x){return n<x.size();});
    keep.insert(pos,g);
    if(keep.size()>4)keep.pop_back();
}
struct Joined { Graph g; vector<I> shared; bool ok=false; };
// Both paths were generated against the same paid prefix. First recipe wins
// for equal values. Prune only the prospective block before committing it.
inline Joined merge(const Puzzle& p,const vector<I>& pool,I x,I y,
                    const Graph& first,const Graph& second) {
    unordered_set<I> known(pool.begin(),pool.end());
    unordered_map<I,Step> recipes;
    Graph g;
    for(const Graph* path:{&first,&second})for(auto e:*path) {
        if(known.count(e.v))continue;
        if(!p.valid(e)||!known.count(e.a)||!known.count(e.b))return {};
        known.insert(e.v);recipes.emplace(e.v,e);g.push_back(e);
    }
    if(!known.count(x)||!known.count(y))return {};
    auto cone=[&](I goal) {
        unordered_set<I> seen;
        vector<I> todo{goal};
        while(!todo.empty()) {
            I v=todo.back();todo.pop_back();
            auto it=recipes.find(v);
            if(it==recipes.end()||!seen.insert(v).second)continue;
            todo.push_back(it->second.a);todo.push_back(it->second.b);
        }
        return seen;
    };
    auto left=cone(x),right=cone(y);
    Joined result; result.ok=true;
    auto useful=left; useful.insert(right.begin(),right.end());
    for(I t:p.targets)if(recipes.count(t)) {
        auto other=cone(t);useful.insert(other.begin(),other.end());
    }
    for(auto e:g)if(useful.count(e.v)) {
        result.g.push_back(e);
        if(left.count(e.v)&&right.count(e.v)&&!originals().count(e.v))
            result.shared.push_back(e.v);
    }
    sort(result.shared.begin(),result.shared.end());
    return result;
}
inline Graph choose(const Puzzle& p,const vector<I>& pool,I x,I y,
                    const Graph& first,const Graph& second,
                    const vector<Graph>& alt1,const vector<Graph>& alt2) {
    Joined best=merge(p,pool,x,y,first,second);
    if(!best.ok) {
        cerr<<"@pair {\"attempt\":"<<attempt<<",\"failed\":true}\n";
        return first;
    }
    auto base=best.g.size();
    // Keep all context goals achieved by the two individual winners, even if
    // another candidate's smaller graph would otherwise omit one of them.
    unordered_set<I> required;
    for(auto e:best.g)if(find(p.targets.begin(),p.targets.end(),e.v)!=p.targets.end())required.insert(e.v);
    vector<Graph> a{first},b{second};
    a.insert(a.end(),alt1.begin(),alt1.end());b.insert(b.end(),alt2.begin(),alt2.end());
    for(auto& left:a)for(auto& right:b) {
        auto j=merge(p,pool,x,y,left,right);
        if(!j.ok||j.shared.empty()||j.g.size()>=best.g.size())continue;
        auto values=keys(j.g);
        bool keep=true;
        for(I v:required)if(!binary_search(values.begin(),values.end(),v))keep=false;
        if(keep)best=move(j);
    }
    cerr<<"@pair {\"attempt\":"<<attempt<<",\"failed\":false,\"x\":"<<x<<",\"y\":"<<y
        <<",\"individual_sum\":"<<first.size()+second.size()
        <<",\"base_union\":"<<base<<",\"chosen_union\":"<<best.g.size()<<",\"shared\":[";
    for(size_t i=0;i<best.shared.size();++i)cerr<<(i?",":"")<<best.shared[i];
    cerr<<"]}\n";
    return best.g;
}
inline I partner(const vector<pair<double,I>>& options,I selected,const Graph& first) {
    if(!enabled()||!originals().count(selected)||first.empty())return 0;
    for(auto [score,t]:options) {
        if(t==selected||!originals().count(t))continue;
        if(none_of(first.begin(),first.end(),[&](Step e){return e.v==t;}))return t;
    }
    return 0;
}
}
