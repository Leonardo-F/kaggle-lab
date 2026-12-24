#pragma once
#include "network.hpp"
#include <map>
#include <sstream>
#include <optional>

namespace joint::cone_count {
inline const unordered_set<I>& originals() {
    static auto result=[] {
        const char* s=getenv("SANTA_ORIGINAL_TARGETS");
        if(!s) throw logic_error("missing original targets");
        istringstream in(s);unordered_set<I> values;I x;
        while(in>>x) values.insert(x);
        if(values.empty()) throw logic_error("empty original targets");
        return values;
    }();
    return result;
}
inline bool active() {
    const char* s=getenv("SANTA_CONE_ARM");
    if(!s || (string(s)!="A" && string(s)!="B")) throw logic_error("missing cone A/B arm");
    return string(s)=="B";
}
inline int attempt=-1;
inline void begin(int j) {attempt=j;}

// Fix a construction prefix; score only newly required distinct intermediate
// values in the union of original-target dependencies. Starts and already
// covered cone values are free. Compare plans with exactly the same additional
// original-target coverage. No D, price or one-use-distance objective.
class Selector {
    const Puzzle* p=nullptr;
    I target=0;
    bool enabled=false;
    unordered_map<I,Step> prefix;
    unordered_set<I> free_values, starts;
    struct Score {int cost;vector<I> coverage;};
    struct Option {int cost;Graph graph;};
    map<vector<I>,Option> options;
    int evaluated=0;

    optional<Score> measure(const Graph& g) const {
        if(!enabled || g.empty()) return nullopt;
        unordered_map<I,Step> extra;
        extra.reserve(g.size()*2);
        vector<I> coverage;
        auto known=[&](I x){return starts.count(x)||prefix.count(x)||extra.count(x);};
        for(auto e:g) {
            if(known(e.v)||!known(e.a)||!known(e.b)||!p->valid(e)) return nullopt;
            extra.emplace(e.v,e);
            if(originals().count(e.v)) coverage.push_back(e.v);
        }
        if(!extra.count(target)) return nullopt;
        sort(coverage.begin(),coverage.end());
        unordered_set<I> used;
        int cost=0;
        auto visit=[&](auto&& self,I x)->void {
            if(free_values.count(x)||!used.insert(x).second)return;
            // Original goals occur in the cone but are not intermediate values.
            if(!originals().count(x))++cost;
            auto it=extra.find(x);
            Step e=(it!=extra.end()?it->second:prefix.at(x));
            self(self,e.a);
            if(e.a!=e.b)self(self,e.b);
        };
        for(I x:coverage)visit(visit,x);
        return Score{cost,move(coverage)};
    }
public:
    void prepare(const Puzzle& problem,const Graph& g,I t,bool hint) {
        p=&problem;target=t;enabled=!hint && originals().count(t);
        options.clear();evaluated=0;prefix.clear();free_values.clear();starts.clear();
        if(!enabled)return;
        starts.insert(p->starts.begin(),p->starts.end());
        free_values=starts;
        prefix.reserve(g.size()*2);
        for(auto e:g)prefix.emplace(e.v,e);
        // Reverse topological walk from every original target already produced.
        for(auto it=g.rbegin();it!=g.rend();++it) {
            if(originals().count(it->v))free_values.insert(it->v);
            if(free_values.count(it->v)) {
                free_values.insert(it->a);
                free_values.insert(it->b);
            }
        }
    }
    void observe(const Graph& g) {
        auto score=measure(g);
        if(!score)return;
        ++evaluated;
        auto it=options.find(score->coverage);
        if(it==options.end()||score->cost<it->second.cost)
            options.insert_or_assign(score->coverage,Option{score->cost,g});
    }
    Graph choose(const Graph& old) const {
        // Direct one-step hits do not enter consider; do not interfere.
        if(!enabled||options.empty()||old.empty())return old;
        auto score=measure(old);
        if(!score)throw logic_error("original winner not a valid cone plan");
        auto it=options.find(score->coverage);
        bool strict=it!=options.end()&&it->second.cost<score->cost;
        bool switched=strict&&active();
        int best=strict?it->second.cost:score->cost;
        size_t new_size=strict?it->second.graph.size():old.size();
        cerr << "@cone {\"attempt\":" << attempt << ",\"target\":" << target
             << ",\"evaluated\":" << evaluated << ",\"coverage\":" << score->coverage.size()
             << ",\"old_cost\":" << score->cost << ",\"best_cost\":" << best
             << ",\"old_added\":" << old.size() << ",\"best_added\":" << new_size
             << ",\"switch\":" << switched << "}\n";
        return switched?it->second.graph:old;
    }
};
}
