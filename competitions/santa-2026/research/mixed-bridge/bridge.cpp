// Research-only exact two-new-value bridge search on disjoint private cones.
#include "arrange.hpp"
#include <map>
#include <ctime>
#include <sstream>
using namespace joint;
using Values=unordered_set<I>;
using Recipes=unordered_map<I,Step>;
using Index=unordered_map<I,Graph>;

static double seconds(){return double(clock())/CLOCKS_PER_SEC;}

template<class F> void inverse(const Puzzle& p,I x,I a,F emit) {
    auto add=[&](Wide w,char op,bool swap_operands){
        if(w<=0||w>p.limit)return;
        I v=I(w);
        Step e{x,swap_operands?v:a,swap_operands?a:v,op};
        if(p.valid(e))emit(v,e);
    };
    add(Wide(x)-a,'+',false);add(Wide(x)+a,'-',true);
    add(Wide(a)-x,'-',false);add(Wide(x)*a,'/',true);
    if(x%a==0)add(x/a,'*',false);
    if(a%x==0)add(a/x,'/',false);
}

template<class F> void forward(const Puzzle& p,I a,I b,F emit) {
    auto add=[&](Wide w,char op){if(w>0&&w<=p.limit){Step e{I(w),a,b,op};if(p.valid(e))emit(e);}};
    add(Wide(a)+b,'+');add(Wide(a)*b,'*');
    add(Wide(a)-b,'-');if(a%b==0)add(a/b,'/');
}
struct Profile {
    Recipes g;Values seed,targets;
    vector<I> vals;
    unordered_map<I,int> use;
    map<I,Values> private_sets,anc;
    explicit Profile(const Puzzle& p,const Graph& graph):seed(p.starts.begin(),p.starts.end()),targets(p.targets.begin(),p.targets.end()){
        vals=p.starts;
        for(auto e:graph){
            if(seed.count(e.v)||g.count(e.v))throw logic_error("not a unique-value graph");
            g.emplace(e.v,e);vals.push_back(e.v);
            ++use[e.a];if(e.a!=e.b)++use[e.b];
        }
        sort(vals.begin(),vals.end());vals.erase(unique(vals.begin(),vals.end()),vals.end());
        for(I t: p.targets) if(g.count(t)){
            auto counts=use;
            auto add=[&](vector<I>& todo,Step e){todo.push_back(e.a);if(e.a!=e.b)todo.push_back(e.b);};
            vector<I> todo;add(todo,g.at(t));Values removed;
            while(!todo.empty()){
                I v=todo.back();todo.pop_back();
                if(--counts[v]!=0||!g.count(v)||targets.count(v)||seed.count(v)||!removed.insert(v).second)continue;
                add(todo,g.at(v));
            }
            if(removed.size()<2)continue;
            private_sets.emplace(t,std::move(removed));
            todo={t};Values ancestors;
            while(!todo.empty()){
                I v=todo.back();todo.pop_back();
                if(!g.count(v)||!ancestors.insert(v).second)continue;
                add(todo,g.at(v));
            }
            anc.emplace(t,std::move(ancestors));
        }
    }
    bool disjoint(I x,I y) const {
        if(anc.at(x).count(y)||anc.at(y).count(x))return false;
        for(I v:private_sets.at(x))if(private_sets.at(y).count(v))return false;
        auto a=g.at(x),b=g.at(y);
        for(I v:{a.a,a.b})if(!seed.count(v)&&(v==b.a||v==b.b))return false;
        return true;
    }
};
struct Stats {
    int pairs=0,visited=0,hubs=0,direct_skip=0,two_hop=0,smaller=0,scheduled=0,rejected=0;
    int best_save=0,best_removed=0;
    I x=0,y=0,w=0,h=0;
    bool exhausted=true;
};
static Graph optimize(const Puzzle& p,const Graph& input,double budget,uint64_t seed,Stats& log) {
    double deadline=seconds()+budget;
    auto left=[&](){return deadline-seconds();};
    auto base=patch(p,input,{});
    if(base.size()!=input.size())throw logic_error("baseline contains dead nodes");
    Profile model(p,base);
    vector<tuple<int,I,I>> pairs;
    for(auto& [x,dx]:model.private_sets)for(auto& [y,dy]:model.private_sets)if(x<y&&model.disjoint(x,y))
        pairs.emplace_back(-int(dx.size()+dy.size()),x,y);
    sort(pairs.begin(),pairs.end());log.pairs=pairs.size();
    // For every original value pair, keep exact first-hop recipes (sorted
    // operand enumeration), including alternatives for boundary filtering.
    Index first;
    for(I a:model.vals)for(I b:model.vals)forward(p,a,b,[&](Step e){
        if(!model.g.count(e.v)&&!model.seed.count(e.v))first[e.v].push_back(e);
    });
    map<I,map<I,Graph>> inverse_index;
    for(auto& [v,_]:model.private_sets)
        for(I a:model.vals)if(a!=v)inverse(p,v,a,[&](I h,Step e){
            if(!model.g.count(h)&&!model.seed.count(h))inverse_index[v][h].push_back(e);
        });
    Graph best=base;Random rng(seed);
    for(auto [neg,x,y]:pairs){
        if(left()<.05){log.exhausted=false;break;}
        ++log.visited;
        // Exact paid boundary: any original recipe depending on either
        // replaced exit or removed private ancestor is unavailable.
        Values banned=model.private_sets.at(x);
        banned.insert(model.private_sets.at(y).begin(),model.private_sets.at(y).end());
        banned.insert(x);banned.insert(y);
        Values K(model.seed);vector<I> kvals=p.starts;
        for(auto e:base)if(!banned.count(e.v)&&K.count(e.a)&&K.count(e.b)){
            K.insert(e.v);kvals.push_back(e.v);
        }
        sort(kvals.begin(),kvals.end());
        auto inK=[&](I v){return K.count(v)>0;};
        auto one_step=[&](I v,Step& out){
            auto it=first.find(v);if(it==first.end())return false;
            for(auto e:it->second)if(inK(e.a)&&inK(e.b)){out=e;return true;}
            return false;
        };
        auto& a=inverse_index[x];auto& b=inverse_index[y];
        auto it=a.begin(),jt=b.begin();
        while(it!=a.end()&&jt!=b.end()){
            if(left()<.05){log.exhausted=false;break;}
            if(it->first<jt->first){++it;continue;}
            if(jt->first<it->first){++jt;continue;}
            I h=it->first;
            auto rx=find_if(it->second.begin(),it->second.end(),[&](Step e){return inK(e.a==h?e.b:e.a);});
            auto ry=find_if(jt->second.begin(),jt->second.end(),[&](Step e){return inK(e.a==h?e.b:e.a);});
            if(rx!=it->second.end()&&ry!=jt->second.end()){
                ++log.hubs;
                Step tmp{};
                // The old one-new-value hub neighborhood is out of scope.
                if(one_step(h,tmp)){++log.direct_skip;++it;++jt;continue;}
                bool made=false;
                for(I c:kvals){
                    if(made||left()<.05)break;
                    inverse(p,h,c,[&](I w,Step mid){
                        if(made||w==h||model.g.count(w)||model.seed.count(w))return;
                        Step lo{};if(!one_step(w,lo))return;
                        made=true;++log.two_hop;
                        Graph changes{lo,mid,*rx,*ry};
                        auto candidate=patch(p,base,changes);
                        if(candidate.empty()||candidate.size()>=best.size())return;
                        ++log.smaller;
                        int n=candidate.size();
                        if(!schedule(p,candidate,rng,20) && (left()<.2 || !rescue(p,candidate,rng,16500))){++log.rejected;return;}
                        ++log.scheduled;
                        if(candidate.size()!=size_t(n))throw logic_error("scheduler changed graph count");
                        best=std::move(candidate);
                        log.best_save=base.size()-best.size();
                        log.x=x;log.y=y;log.w=w;log.h=h;
                        log.best_removed=-neg;
                    });
                }
            }
            ++it;++jt;
        }
    }
    return best;
}
int main(int argc,char**argv)try{
    if(argc==2&&string(argv[1])=="--self-test"){
        istringstream s("200 4 2 8 2 3 5 7 57 108 15 * 3 5 20 + 15 5 60 * 20 3 57 - 60 3 14 * 2 7 98 * 14 7 10 * 5 2 108 + 98 10");
        Puzzle p(48,s);Stats st;auto g=optimize(p,p.input,1.0,19,st);
        if(g.size()>=p.input.size()||!st.best_save||!st.scheduled)throw logic_error("synthetic bridge not found");
        p.write(g);cerr<<"synthetic strict compression "<<p.input.size()<<" -> "<<g.size()<<"\n";return 0;
    }
    if(argc!=4)throw invalid_argument("regs cpu_seconds seed");
    Puzzle p(stoi(argv[1]));Stats s;auto g=optimize(p,p.input,stod(argv[2]),stoull(argv[3]),s);p.write(g);
    cerr<<"{\"pairs\":"<<s.pairs<<",\"visited\":"<<s.visited<<",\"hubs\":"<<s.hubs<<",\"direct_skip\":"<<s.direct_skip
        <<",\"two_hop\":"<<s.two_hop<<",\"smaller\":"<<s.smaller<<",\"scheduled\":"<<s.scheduled<<",\"rejected\":"<<s.rejected
        <<",\"best_save\":"<<s.best_save<<",\"private_removed\":"<<s.best_removed<<",\"x\":"<<s.x<<",\"y\":"<<s.y
        <<",\"w\":"<<s.w<<",\"h\":"<<s.h<<",\"exhausted\":"<<(s.exhausted?"true":"false")<<"}\n";
}catch(const exception& e){cerr<<e.what()<<'\n';return 1;}
