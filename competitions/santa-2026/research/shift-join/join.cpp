// Single terminal cone, with all other arithmetic held fixed.
// Input: T L max_new |K| followed by the sorted, distinct paid operands.
// Output: JSON lines of arithmetic witnesses. Only the Python driver schedules.
#include <algorithm>
#include <cmath>
#include <cstdint>
#include <ctime>
#include <iostream>
#include <map>
#include <stdexcept>
#include <set>
#include <array>
#include <vector>

using U = std::uint64_t;
using Wide = unsigned __int128;
using List = std::vector<U>;
using namespace std;

struct Step { char op; U a,b,v; };
using Proof = vector<Step>;
double cpu() { return double(clock()) / CLOCKS_PER_SEC; }
struct Done {};

// No probabilistic positives: a matching 64-bit value is required.
struct Index {
    List table;
    size_t count = 0;
    explicit Index(size_t bound) {
        size_t n=16;
        while (n < bound) n*=2;
        table.assign(n,0);
    }
    size_t locate(U x) const {
        size_t i=((x ^ (x>>31)) * 11400714819323198485ULL) >> __builtin_clzll(table.size()-1);
        while (table[i] && table[i]!=x) i=(i+1)&(table.size()-1);
        return i;
    }
    bool has(U x) const { return x && table[locate(x)]==x; }
    bool insert(U x) {
        if (!x) return false;
        size_t i=locate(x);
        if (table[i]) return false;
        if (++count*10 > 9*table.size()) throw runtime_error("dictionary exceeds prototype capacity");
        table[i]=x;
        return true;
    }
};

struct Join {
    U T,L;
    int budget;
    double stop;
    List k,s1,s2;
    Index one,two;
    map<U,Step> recipe;
    set<array<U,3>> witnesses;
    U probes=0, eligible=0, queries[6]={}, hits=0;
    const char* phase="index";
    U band_lo=0;
    Join(U t,U l,int b,List keys,double deadline)
        :T(t),L(l),budget(b),stop(deadline),k(move(keys)),
         one(3*k.size()*k.size()),two(max<size_t>(1024,3*k.size()*k.size()*k.size())) {}
    void check() const { if(cpu()>=stop) throw Done{}; }

    // Positive results only. Addition is safe under the input guard L <= 2^62.
    template<class F> void pair_values(U a,U b,F emit) const {
        if(a<b) swap(a,b);
        if(a+b<=L) emit('+',a,b,a+b);
        if(a>b) emit('-',a,b,a-b);
        if(Wide(a)*b<=L) emit('*',a,b,a*b);
        if(a%b==0) emit('/',a,b,a/b);
    }
    void build() {
        for(U a:k) one.insert(a);
        for(U a:k) for(U b:k) if(b<=a)
            pair_values(a,b,[&](char op,U x,U y,U v){
                if(one.insert(v)){ s1.push_back(v); recipe[v]={op,x,y,v}; }
            });
        sort(s1.begin(),s1.end());
        for(U a:k) two.insert(a);
        for(U a:s1) two.insert(a);
        for(size_t j=0;j<s1.size();++j) {
            if(!(j%256)) check();
            U a=s1[j];
            auto add=[&](char,U,U,U v){ if(two.insert(v)) s2.push_back(v); };
            for(U b:k) pair_values(a,b,add);
            pair_values(a,a,add);
        }
    }
    // Solve v = x op a or a op x, given an indexed set of possible x.
    bool inverse(U v,U a,const Index& pool,Step &s,U &x) const {
        if(v>a && pool.has(v-a)) { x=v-a; s={'+',x,a,v}; return true; }
        if(v+a<=L && pool.has(v+a)) { x=v+a; s={'-',x,a,v}; return true; }
        if(a>v && pool.has(a-v)) { x=a-v; s={'-',a,x,v}; return true; }
        if(a>1 && v%a==0 && pool.has(v/a)) { x=v/a; s={'*',x,a,v}; return true; }
        if(a>1 && Wide(v)*a<=L && pool.has(v*a)) { x=v*a; s={'/',x,a,v}; return true; }
        if(a>v && a%v==0 && pool.has(a/v)) { x=a/v; s={'/',a,x,v}; return true; }
        return false;
    }
    // Recover the recipe only after a hit. The large table stores values alone.
    void emit(U v,Proof& p) const {
        if(one.has(v)) {
            auto it=recipe.find(v);
            if(it!=recipe.end()) p.push_back(it->second);
            return;
        }
        Step s; U x;
        for(U a:k) if(inverse(v,a,one,s,x)) {
            emit(x,p); p.push_back(s); return;
        }
        U r=U(sqrt((long double)v));
        if(r*r==v && one.has(r)) { emit(r,p); p.push_back({'*',r,r,v}); return; }
        if(!(v%2) && one.has(v/2)) { emit(v/2,p); p.push_back({'+',v/2,v/2,v}); return; }
        throw runtime_error("missing two-step certificate");
    }
    bool split(U v,const List& left,const Index& right,Proof& p) const {
        U x; Step s;
        for(U a:left) if(inverse(v,a,right,s,x)) {
            emit(a,p); emit(x,p); p.push_back(s); return true;
        }
        return false;
    }
    // Quotient grammar, not an exhaustive general arithmetic solver.
    bool quotient(U v,int n,Proof& p) {
        if(n<0 || !v || v>L) return false;
        ++queries[n];
        if(n>=4 || (n==3 && (queries[n]&15)==0)) check();
        if((n==0 && binary_search(k.begin(),k.end(),v)) ||
           (n==1 && one.has(v)) || (n>=2 && two.has(v))) { emit(v,p); return true; }
        if(n<=2) return false;
        if(split(v,k,two,p)) return true;  // K op S2
        if(n==3) return v<=(1ULL<<43) && split(v,s1,one,p);
        if(split(v,s1,two,p)) return true;  // S1 op S2
        // K * S2 +/- K or K * S3. Check both signs, without nearest rounding.
        for(U a:k) if(a>1) {
            if(v%a==0 && quotient(v/a,3,p)) { p.push_back({'*',v/a,a,v}); return true; }
            for(U b:k) {
                auto inner=[&](U w) {
                    if(!w || w>L || w%a || !two.has(w/a)) return false;
                    emit(w/a,p); p.push_back({'*',w/a,a,w});
                    if(w==v+b) p.push_back({'-',w,b,v});
                    else if(b>v) p.push_back({'-',b,w,v});
                    else p.push_back({'+',w,b,v});
                    return true;
                };
                if(inner(v+b) || inner(v>b ? v-b : b-v)) return true;
            }
        }
        if(n==5) {
            // One more scaled shift around a two-step or three-step quotient.
            for(U a:k) if(a>1) {
                check();
                auto descend=[&](U w,U b,int cost) {
                    if(!w || w>L || w%a || !quotient(w/a,cost,p)) return false;
                    emit(b,p); p.push_back({'*',w/a,a,w});
                    if(w==v+b) p.push_back({'-',w,b,v});
                    else if(b>v) p.push_back({'-',b,w,v});
                    else p.push_back({'+',w,b,v});
                    return true;
                };
                if(a>=64) for(U b:k)
                    if(descend(v+b,b,3) || descend(v>b?v-b:b-v,b,3)) return true;
                for(U b:s1) if(descend(v+b,b,2) || descend(v>b?v-b:b-v,b,2)) return true;
            }
        }
        return false;
    }
    // Verify all outer arithmetic independently of the residue index.
    void match(U d,U r,U product,int cost) {
        if(!product || product>L || product%d) return;
        ++eligible;
        U q=product/d;
        Proof p;
        if(!quotient(q,budget-2-cost,p)) return;
        if(!witnesses.insert({d,q,r}).second) return;
        emit(d,p); emit(r,p);
        p.push_back({'*',d,q,product});
        if(product==T+r) p.push_back({'-',product,r,T});
        else if(r>T) p.push_back({'-',r,product,T});
        else p.push_back({'+',product,r,T});
        if(p.size()>size_t(budget)) throw runtime_error("operation bound");
        cout<<"{\"phase\":\""<<phase<<"\",\"d\":"<<d<<",\"q\":"<<q<<",\"r\":"<<r
            <<",\"product\":"<<product<<",\"steps\":[";
        for(size_t i=0;i<p.size();++i) {
            auto s=p[i];
            cout<<(i?",":"")<<"[\""<<s.op<<"\","<<s.a<<","<<s.b<<","<<s.v<<"]";
        }
        cout<<"]}"<<endl;
        if(++hits>=12) throw Done{};
    }
    void shifts(U d,const List& rs,int cost) {
        if(cost+2>budget) return;
        // For x=a*d < 2^64, high64(x*ceil(2^64/d)) is exactly a.
        // The equality check rejects nonmultiples. match() rechecks the division.
        const U m=~U(0)/d+1;
        auto divisible=[&](U x) { return U((Wide(x)*m)>>64)*d==x; };
        probes+=rs.size();
        for(U r:rs) {
            if(divisible(T+r)) match(d,r,T+r,cost);
            U x=T>r ? T-r : r-T;
            if(divisible(x)) match(d,r,x,cost);
        }
    }
    // For d in S1, intersect T +/- (a +/- b) == 0 mod d, a in S1, b in K.
    // Index only 4 * |K| residues per d instead of scanning S2 for every d.
    void joined(U d) {
        constexpr int N=8192;
        int head[N],next[1200];
        U residue[1200];
        int n=0;
        fill(head,head+N,-1);
        auto bucket=[](U v){ return (v*11400714819323198485ULL)>>(64-13); };
        auto add=[&](U v) {
            auto j=bucket(v);
            next[n]=head[j]; residue[n]=v; head[j]=n++;
        };
        for(U b:k) {
            U u=(T+b)%d, v=(T>b?T-b:b-T)%d;
            add(u); add(u?d-u:0); add(v); add(v?d-v:0);
        }
        probes+=s1.size();
        for(U a:s1) {
            U z=a%d;
            for(int i=head[bucket(z)];i>=0;i=next[i]) if(residue[i]==z) {
                U b=k[i/4];
                for(U r:{a+b,a>b?a-b:b-a}) if(r && r<=L && !one.has(r)) {
                    match(d,r,T+r,3); match(d,r,T>r?T-r:r-T,3);
                }
            }
        }
    }
    void run() {
        build();
        // Interleave the cost partitions in fixed magnitude bands. Very
        // large d rarely divide a shift, tiny d leave a hard quotient.
        const List edges={65536,1ULL<<21,1ULL<<26,1ULL<<31,1ULL<<36};
        auto band=[&](U lo,U hi) {
            band_lo=lo;
            phase="K1/K1";
            for(U d:s1) if(lo<=d && d<hi) {
                check(); shifts(d,k,1); shifts(d,s1,2);
            }
            phase="K/K2";
            for(U d:k) if(lo<=d && d<hi) {
                check(); shifts(d,k,0); shifts(d,s1,1); shifts(d,s2,2);
            }
            phase="K1/(K1+-K)";
            if(budget>=6) for(U d:s1) if(lo<=d && d<hi) {
                check(); joined(d);
            }
            phase="K2/K";
            for(size_t i=0;i<s2.size();++i) {
                if(!(i%4096)) check();
                U d=s2[i];
                if(lo<=d && d<hi) shifts(d,k,2);
            }
        };
        for(size_t i=1;i<edges.size();i++) band(edges[i-1],edges[i]);
        band(4096,edges.front());
        phase="small";
        for(U d:k) if(d>=2 && d<4096) { check(); shifts(d,k,0); shifts(d,s1,1); }
        band(edges.back(),L+1);
        phase="complete";
    }
};
int main(int argc,char**argv) {
    U t,l; int b,n;
    if(argc!=2 || !(cin>>t>>l>>b>>n) || n<=0 || n>300 || !t || t>l ||
       l>(1ULL<<62) || b<4 || b>7) return 2;
    List k(n);
    for(U& v:k) if(!(cin>>v) || !v || v>l || v==t) return 2;
    if(!is_sorted(k.begin(),k.end()) || adjacent_find(k.begin(),k.end())!=k.end()) return 2;
    Join j(t,l,b,move(k),stod(argv[1]));
    try { j.run(); } catch(Done&) {}
    cerr<<"{\"S1\":"<<j.s1.size()<<",\"S2\":"<<j.s2.size()<<",\"probes\":"<<j.probes
        <<",\"band_lo\":"<<j.band_lo<<",\"divisible\":"<<j.eligible<<",\"hits\":"<<j.hits<<",\"last_phase\":\""<<j.phase
        <<"\",\"queries\":[";
    for(int a=0;a<6;++a) cerr<<(a?",":"")<<j.queries[a];
    cerr<<"],\"native_cpu\":"<<cpu()<<"}\n";
}
