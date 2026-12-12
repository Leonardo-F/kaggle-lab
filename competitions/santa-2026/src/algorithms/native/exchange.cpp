// Reversible arithmetic identities, batched into a local exchange graph.
// Input and output use construct.synthesis_data / parse_graph. Only value
// graphs are searched here. Python remains responsible for physical programs.
#include <algorithm>
#include <cmath>
#include <cstdint>
#include <iostream>
#include <limits>
#include <random>
#include <stdexcept>
#include <unordered_map>
#include <utility>
#include <vector>
using namespace std;
using V = int64_t;
struct Row { V v; char op; V x,y; };
using Graph = vector<Row>;
struct Edge { int a,b; char op; };
struct Vertex {
    V value;
    vector<Edge> recipes;
    Edge chosen{};
    int refs=0, pos=-1, marked=0;
    bool fixed=false;
    explicit Vertex(V v) : value(v) {}
};
struct Puzzle {
    V limit;
    vector<V> starts, targets;
    int registers;
    int extra=0, margin=1;
    bool linked_moves=false;
    mt19937 rng;
    int pick(int n) { return rng()%n; }
    int linked=0, accepted=0, uphill=0, neutral=0, decreased=0;
};

// An epoch shares a single set of alternative recipes across many mutations.
// For h = f(a,b), the same identity may also build a from h and b, or b
// from h and a. A second, independent pair makes h useful as a new helper.
class Epoch {
    Puzzle& p;
    vector<Vertex> nodes;
    vector<int> active, roots;
    int seeds, original, stamp=0;
    unordered_map<V,int> index;

    int id(V v) {
        auto [it, added]=index.emplace(v,nodes.size());
        if(added) nodes.emplace_back(v);
        return it->second;
    }
    void add(int out, char op, int a, int b) {
        if(out<seeds || out==a || out==b) return;
        if((op=='+' || op=='*') && a>b) swap(a,b);
        nodes[out].recipes.push_back({a,b,op});
    }
    void triangle(int h, Edge e) {
        int a=e.a,b=e.b;
        add(h,e.op,a,b);
        switch(e.op) {
        case '+': add(a,'-',h,b); if(a!=b) add(b,'-',h,a); break;
        case '-': add(a,'+',h,b); add(b,'-',a,h); break;
        case '*': add(a,'/',h,b); if(a!=b) add(b,'/',h,a); break;
        case '/': add(a,'*',h,b); add(b,'/',a,h); break;
        }
    }
    void library() {
        struct Slot { V key=0; Edge first{}; int node=-1; };
        size_t count=16;
        while(count<3ULL*original*(original+1)) count*=2;
        vector<Slot> table(count);
        auto locate=[&](V v)->Slot& {
            uint64_t h=v*0x9e3779b97f4a7c15ULL;
            size_t k=(h^(h>>32))&(count-1);
            while(table[k].key && table[k].key!=v) k=(k+1)&(count-1);
            return table[k];
        };
        for(int i=0;i<original;i++) {
            auto& s=locate(nodes[i].value);
            s.key=nodes[i].value;
            s.node=i;
        }
        auto emit=[&](V v,Edge e) {
            if(v==nodes[e.a].value || v==nodes[e.b].value) return;
            Slot& s=locate(v);
            if(!s.key) { s.key=v; s.first=e; return; }
            if(s.node<0) {
                s.node=id(v);
                triangle(s.node,s.first);
            }
            // Old vertices will also be found by the inverse enumerations.
            if(s.node<original) add(s.node,e.op,e.a,e.b);
            else triangle(s.node,e);
        };
        for(int i=0;i<original;i++) for(int j=0;j<=i;j++) {
            int a=i,b=j;
            if(nodes[a].value<nodes[b].value) swap(a,b);
            V x=nodes[a].value,y=nodes[b].value;
            if(x<=p.limit-y) emit(x+y,{a,b,'+'});
            if(x>y) emit(x-y,{a,b,'-'});
            if((__int128)x*y<=p.limit) emit(x*y,{a,b,'*'});
            if(x%y==0) emit(x/y,{a,b,'/'});
        }
        // Repeated operands do not need a second distinct pair.
        auto twice=[&](int i,V v,char op) {
            auto& s=locate(v);
            if(!s.key) return;
            if(s.node<0) {
                s.node=id(v);
                triangle(s.node,s.first);
            }
            if(s.node>=original) add(i,op,s.node,s.node);
        };
        for(int i=seeds;i<original;i++) {
            V x=nodes[i].value;
            if(x%2==0) twice(i,x/2,'+');
            V r=sqrt((long double)x);
            if(r*r==x) twice(i,r,'*');
        }

        // Meet two paid helpers h,k at a live vertex through a third
        // arithmetic identity. Sample one side, then look up its exact
        // complement. This also exposes chain-shaped three-step paths.
        if(!p.extra || original<3) return;
        auto create=[&](Slot& s) {
            if(s.node<0) {
                s.node=id(s.key);
                triangle(s.node,s.first);
            }
            return s.node;
        };
        for(int it=0;it<p.extra*original;it++) {
            auto& chosen=table[p.pick(count)];
            if(!chosen.key || (chosen.node>=0 && chosen.node<original)) continue;
            V x=chosen.key;
            for(int i=seeds;i<original;i++) {
                V y=nodes[i].value;
                auto match=[&](V z,char op,bool rev) {
                    if(!z || z==x || z==y) return;
                    Slot& other=locate(z);
                    if(!other.key || (other.node>=0 && other.node<original)) return;
                    int h=create(chosen), k=create(other);
                    triangle(k,{rev?i:h,rev?h:i,op});
                };
                if(x<=p.limit-y) match(x+y,'+',false);
                match(abs(x-y),'-',x<y);
                if((__int128)x*y<=p.limit) match(x*y,'*',false);
                if(x%y==0) match(x/y,'/',false);
                if(y%x==0) match(y/x,'/',true);
            }
        }
    }
    // Reference counts are maintained on distinct operands. Retain the new
    // dependencies before releasing the old so shared paths stay paid once.
    void retain(int v) {
        Vertex& x=nodes[v];
        if(x.refs++ || v<seeds) return;
        x.pos=active.size();
        active.push_back(v);
        retain(x.chosen.a);
        if(x.chosen.a!=x.chosen.b) retain(x.chosen.b);
    }
    void drop(int v) {
        Vertex& x=nodes[v];
        if(--x.refs || v<seeds) return;
        active[x.pos]=active.back();
        nodes[active.back()].pos=x.pos;
        active.pop_back();
        drop(x.chosen.a);
        if(x.chosen.a!=x.chosen.b) drop(x.chosen.b);
    }
    void assign(int v, Edge e) {
        Edge old=nodes[v].chosen;
        retain(e.a);
        if(e.b!=e.a) retain(e.b);
        nodes[v].chosen=e;
        drop(old.a);
        if(old.b!=old.a) drop(old.b);
    }
    bool depends(int i,int v) {
        if(i==v) return true;
        Vertex& t=nodes[i];
        if(i<seeds || t.marked==stamp) return false;
        if(depends(t.chosen.a,v) || depends(t.chosen.b,v)) return true;
        t.marked=stamp;
        return false;
    }
    bool free_of(int v,Edge e) { return !depends(e.a,v) && !depends(e.b,v); }
    bool live(int v) const { return nodes[v].refs>0; }
    bool private_input(int i) const { return nodes[i].refs==1 && !nodes[i].fixed; }

    // Keep incoming order as an anchor. The live-range estimate below is
    // only a ranking feature. No register names are assigned by the kernel.
    vector<int> order, remaining;
    void visit(int i) {
        auto& x=nodes[i];
        if(i<seeds || x.marked==stamp) return;
        x.marked=stamp;
        visit(x.chosen.a); visit(x.chosen.b);
        order.push_back(i);
    }
    int pressure() {
        ++stamp;
        order.clear();
        for(int i=seeds;i<original;i++) if(live(i)) visit(i);
        int used=0,peak=0;
        for(int i=0;i<seeds;i++) used+=(remaining[i]=nodes[i].refs-1)>0;
        for(int i:order) remaining[i]=nodes[i].refs-int(nodes[i].fixed);
        for(int i:order) {
            auto e=nodes[i].chosen;
            used-=--remaining[e.a]==0;
            if(e.a!=e.b) used-=--remaining[e.b]==0;
            peak=max(peak,used+1);
            used+=remaining[i]>0;
        }
        return peak;
    }
    Graph snapshot() const {
        Graph g;
        for(int i:order) {
            auto e=nodes[i].chosen;
            g.push_back({nodes[i].value,e.op,nodes[e.a].value,nodes[e.b].value});
        }
        return g;
    }
    bool build_one(int h,int root) {
        auto& z=nodes[h];
        int n=z.recipes.size();
        if(!n) return false;
        int j=p.pick(n);
        for(int i=0;i<min(12,n);i++) {
            if(j==n) j=0;
            Edge r=z.recipes[j++];
            if(!live(r.a) || !live(r.b) || !free_of(root,r)) continue;
            z.chosen=r;
            return true;
        }
        return false;
    }

    // Try an alternative direct edge, or a paid helper with one live pair.
    // A temporarily larger graph can expose cancellations in a later step.
    bool mutate(int cap, bool climb) {
        int v=active[p.pick(active.size())];
        auto& x=nodes[v];
        auto old=x.chosen;
        bool slack=climb && (int)active.size()<cap;
        bool helper=slack || private_input(old.a) || private_input(old.b);
        int n=x.recipes.size();
        if(!n) return false;
        int j=p.pick(n);
        ++stamp;
        for(int t=0;t<min(n,30);t++) {
            if(j==n) j=0;
            Edge e=x.recipes[j++];
            if((e.a==old.a && e.b==old.b) || (e.b==old.a && e.a==old.b)) continue;
            int h=-1;
            if(!live(e.a)) h=e.a;
            if(!live(e.b)) {
                if(h>=0 && h!=e.b) {
                    if(!p.extra || !helper || !build_one(e.a,v) || !build_one(e.b,v)) continue;
                    h=-2;
                } else {
                    h=e.b;
                }
            }
            if(h>=0) {
                if(!helper || (!slack && (e.a==old.a || e.b==old.a || !private_input(old.a))
                                 && (e.a==old.b || e.b==old.b || !private_input(old.b)))) continue;
                if((h!=e.a && depends(e.a,v)) || (h!=e.b && depends(e.b,v))) continue;
                auto& z=nodes[h];
                int m=z.recipes.size();
                if(!m) continue;
                int k=p.pick(m);
                bool found=false;
                for(int u=0;u<min(m,12);u++) {
                    if(k==m) k=0;
                    Edge r=z.recipes[k++];
                    if(!live(r.a) || !live(r.b)) {
                        if(!p.extra || (!live(r.a) && !live(r.b))) continue;
                        int child=live(r.a)?r.b:r.a;
                        if(child==h || !build_one(child,v)) continue;
                    }
                    if(!free_of(v,r)) continue;
                    z.chosen=r;
                    found=true;
                    break;
                }
                if(!found) continue;
            } else if(h==-1 && !free_of(v,e)) continue;
            int before=active.size();
            assign(v,e);
            int diff=int(active.size())-before;
            if(diff>0 && (!slack || (int)active.size()>cap)) {
                assign(v,old);
                continue;
            }
            p.accepted++;
            p.uphill+=diff>0;
            p.neutral+=diff==0;
            p.decreased+=diff<0;
            return true;
        }
        return false;
    }
    // For a proposed deletion the cheap necessary test is local: every
    // immediate consumer must have some other edge. Re-route all consumers
    // together; intermediate graphs can retain redundant old dependencies.
    vector<vector<int>> consumers;
    vector<pair<int,Edge>> trail;
    vector<int> candidates;
    bool evacuate(int v) {
        trail.clear();
        for(int x:consumers[v]) {
            if(!live(x)) continue;
            Edge old=nodes[x].chosen;
            if(old.a!=v && old.b!=v) continue;
            auto& list=nodes[x].recipes;
            ++stamp;
            for(auto r:list) {
                if(r.a==v || r.b==v || !live(r.a) || !live(r.b)) continue;
                if(!free_of(x,r)) continue;
                trail.emplace_back(x,old);
                assign(x,r);
                break;
            }
            if(nodes[x].chosen.a==v || nodes[x].chosen.b==v) break;
        }
        if(!live(v)) return true;
        for(auto it=trail.rbegin();it!=trail.rend();++it) assign(it->first,it->second);
        return false;
    }
    // Eliminate two private inputs with the same paid helper. The temporary
    // single substitution may be neutral, the pair must save an operation.
    struct Offer { int owner=-1; Edge recipe{}; };
    vector<Offer> first;
    bool pair_move() {
        if(first.empty()) first.resize(nodes.size());
        candidates=active;
        shuffle(candidates.begin(),candidates.end(),p.rng);
        for(int v:candidates) {
            Edge old=nodes[v].chosen;
            bool left=private_input(old.a),right=private_input(old.b);
            if(!left && !right) continue;
            for(auto e:nodes[v].recipes) {
                int h=e.a,k=e.b;
                if(live(h)) swap(h,k);
                if(live(h) || (h!=k && !live(k))) continue;
                if((!left || old.a==k) && (!right || old.b==k)) continue;
                auto& prev=first[h];
                int w=prev.owner;
                Edge f=prev.recipe;
                prev={v,e};
                if(w<0 || w==v || !live(w) || !live(f.a==h?f.b:f.a)) continue;
                Edge orig=nodes[w].chosen;
                if(!private_input(orig.a) && !private_input(orig.b)) continue;
                ++stamp;
                if(!build_one(h,v) || !free_of(v,e)) continue;
                int before=int(active.size());
                assign(v,e);
                int other=f.a==h?f.b:f.a;
                if(live(w) && live(other)) {
                    ++stamp;
                    if(free_of(w,f)) {
                        assign(w,f);
                        if(int(active.size())<before) {
                            ++p.linked; ++p.accepted; ++p.decreased;
                            return true;
                        }
                        assign(w,orig);
                    }
                }
                assign(v,old);
            }
        }
        return false;
    }
    bool reduce() {
        for(int x:active) consumers[x].clear();
        candidates.clear();
        for(int x:active) {
            Edge e=nodes[x].chosen;
            if(!nodes[x].fixed) candidates.push_back(x);
            if(e.a>=seeds) consumers[e.a].push_back(x);
            if(e.a!=e.b && e.b>=seeds) consumers[e.b].push_back(x);
        }
        shuffle(candidates.begin(),candidates.end(),p.rng);
        bool changed=false;
        for(int v:candidates) {
            if(!live(v) || nodes[v].refs!=(int)consumers[v].size()) continue;
            if(evacuate(v)) changed=true;
        }
        return changed;
    }
public:
    Epoch(Puzzle& problem,const Graph& input):p(problem) {
        for(V v:p.starts) id(v);
        seeds=nodes.size();
        for(int i=0;i<seeds;i++) {
            nodes[i].fixed=true;
            nodes[i].refs=1;
        }
        for(auto r:input) {
            int a=index.at(r.x),b=index.at(r.y);
            if((r.op=='+' || r.op=='*') && a>b) swap(a,b);
            if(index.count(r.v) || r.v<=0 || r.v>p.limit)
                throw invalid_argument("invalid input vertex");
            int i=id(r.v);
            nodes[i].chosen={a,b,r.op};
        }
        original=nodes.size();
        for(V v:p.targets) {
            int i=index.at(v);
            if(!nodes[i].fixed) {
                roots.push_back(i);
                nodes[i].fixed=true;
                retain(i);
            }
        }
        library();
        remaining.resize(nodes.size());
        consumers.resize(nodes.size());
    }
    Graph walk(int steps, int slack) {
        int low=active.size(), peak=pressure();
        Graph best=snapshot();
        if(active.size()<=roots.size()) return best;
        for(int t=0;t<steps;t++) {
            bool pruned=(t%100==0 || t==steps-1) && reduce();
            if(p.linked_moves && t%500==0) pruned=pair_move() || pruned;
            if(!mutate(low+slack, t%100<50 && p.pick(100)<4) && !pruned) continue;
            int size=active.size();
            if(size>low) continue;
            int k=pressure();
            if(k>p.registers+p.margin) continue;
            if(size<low || k<peak || (k<=max(peak,p.registers) && p.pick(4)==0)) {
                low=size; peak=k; best=snapshot();
            }
        }
        return best;
    }
};

int main(int argc,char** argv) try {
    ios::sync_with_stdio(false);
    Puzzle p{};
    int ns,nt,n;
    if((argc<6 || argc>9) || !(cin>>p.limit>>ns>>nt>>n) || n>1024 || n<0 ||
       ns<1 || ns>1024-n || nt<0 || nt>4096 || p.limit<=0 || p.limit>1'000'000'000'000'000'000LL) return 2;
    int epochs=stoi(argv[1]), steps=stoi(argv[2]);
    p.rng.seed(stoull(argv[3]));
    p.registers=stoi(argv[4]);
    int slack=stoi(argv[5]);
    if(argc>=7) p.extra=stoi(argv[6]);
    if(argc>=8) p.margin=stoi(argv[7]);
    if(argc>=9) p.linked_moves=stoi(argv[8])!=0;
    if(epochs<0 || steps<0 || p.registers<=0 || p.registers>1024 ||
       p.extra<0 || p.extra>8 || slack<0 || slack>16 || p.margin<0 || p.margin>16)
        return 2;
    p.starts.resize(ns); p.targets.resize(nt);
    for(V& v:p.starts) if(!(cin>>v) || v<1 || v>p.limit) return 2;
    for(V& v:p.targets) if(!(cin>>v) || v<1 || v>p.limit) return 2;
    Graph g(n);
    for(auto& r:g) if(!(cin>>r.v>>r.op>>r.x>>r.y)) return 2;
    Graph best=g;
    for(int j=0;j<epochs;j++) {
        Epoch epoch(p,g);
        g=epoch.walk(steps,slack);
        if(g.size()<best.size()) best=g;
    }
    cout<<best.size()<<'\n';
    for(auto r:best) cout<<r.v<<' '<<r.op<<' '<<r.x<<' '<<r.y<<'\n';
    cerr<<p.accepted<<' '<<p.neutral<<' '<<p.uphill<<' '<<p.decreased;
    if(p.linked_moves) cerr<<' '<<p.linked;
    cerr<<'\n';
    return 0;
} catch(const exception& e) {
    cerr<<e.what()<<'\n';
    return 2;
}
