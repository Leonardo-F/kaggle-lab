// v59: exact sorted 2-step/2-step signed joins and shifted joins on deleted cones.
#include "common.hpp"
using namespace lab;

struct Meet : Search {
    using Search::Search;
    vector<u64> k,s1,s2,tmp;
    unordered_set<u64> h1,leaves;
    int scans=0, built=0, matches=0;
    u64 L=0;

    template<class F> inline void apply(u64 a,u64 b,F emit) {
        if(a+b<=L) emit(a+b);
        if(a<b) swap(a,b);
        if(a>b) emit(a-b);
        if((u128)a*b<=L) emit(a*b);
        if(a%b==0) emit(a/b);
    }

    // Stable 11-bit LSD passes; only exact values, no truncated signatures.
    void sort2() {
        constexpr int bits=11, buckets=1<<bits;
        unsigned hist[6][buckets]{};
        const int rounds=(bitlen64(L)+bits-1)/bits;
        for(u64 v:s2) for(int b=0;b<rounds;b++) ++hist[b][(v>>(bits*b))&(buckets-1)];
        tmp.resize(s2.size());
        for(int b=0;b<rounds;b++) {
            unsigned sum=0;
            for(unsigned& c:hist[b]) {unsigned n=c; c=sum; sum+=n;}
            for(u64 v:s2) tmp[hist[b][(v>>(bits*b))&(buckets-1)]++]=v;
            s2.swap(tmp);
        }
        s2.erase(unique(s2.begin(),s2.end()),s2.end());
    }

    void build(const Graph&g,int r) {
        L=g.L;
        Mask removed=g.drop(r,g.cone[r].size());
        k.clear();
        for(int i=0;i<g.n;++i) if(!removed[i]&&!g.anc[i][r]) k.push_back(g.v[i]);
        sort(k.begin(),k.end());
        leaves.clear(); leaves.insert(k.begin(),k.end());
        s1=k;
        size_t n=k.size();
        for(size_t i=0;i<n;++i) for(size_t j=0;j<=i;++j)
            apply(k[i],k[j],[&](u64 x){s1.push_back(x);});
        sort(s1.begin(),s1.end()); s1.erase(unique(s1.begin(),s1.end()),s1.end());
        h1.clear();h1.insert(s1.begin(),s1.end());
        s2.clear();
        // All signed sums of three leaves. Pick evaluation order to keep
        // intermediates in range; every match is reconstructed independently.
        s2.reserve(n*n*n*3/2);
        for(size_t i=0;i<n;++i) for(size_t j=0;j<=i;++j) {
            u64 a=k[i], b=k[j];
            for(size_t l=0;l<=j;l++) {
                u64 c=k[l];
                if(a+b+c<=L) s2.push_back(a+b+c);
                if(a+b-c<=L) s2.push_back(a+b-c);
                s2.push_back(a-b+c);
                if(a!=b+c) s2.push_back(a>b+c?a-b-c:b+c-a);
            }
            if((u128)a*b<=L && b>1) {
                u64 p=a*b;
                for(u64 c:k) {
                    if(p+c<=L) s2.push_back(p+c);
                    if(p!=c) s2.push_back(p>c?p-c:c-p);
                }
            }
        }
        for(u64 a:k) {
            if (a==1) continue;
            u64 lim=L/a;
            for(u64 b:s1) {
                if (b>lim) break;
                s2.push_back(a*b);
            }
        }
        sort2(); ++built;
        cerr<<"root="<<r<<" cost="<<g.cone[r].size()<<" free="<<k.size()<<" s2="<<s2.size()
            <<" t="<<now_sec()-start<<"\n";
    }

    bool recover(u64 x,vector<u64>&plus) {
        if(leaves.count(x))return true;
        if(!h1.count(x)) {
            u64 w=0;
            for(u64 a:k) {
                apply(x,a,[&](u64 b){if(b!=x && h1.count(b))w=b;});
                if(w) break;
            }
            if(!w)return false;
            if(!leaves.count(w)) plus.push_back(w);
        }
        plus.push_back(x);
        return true;
    }

    bool scan(const Graph&g,int r,u64 x,int offset) {
        // a+b=x, a-b=x and b-a=x, with a,b in the two-step set.
        ++scans;
        auto hit=[&](u64 a,u64 b) {
            ++matches;
            vector<u64> plus;
            if(!recover(a,plus)||!recover(b,plus)) return false;
            if(offset>=0)plus.push_back(x);
            if(plus.size()+1>=g.cone[r].size())return false;
            return attempt(g,r,g.drop(r,g.cone[r].size()),plus,"meet");
        };
        auto& smaller=g.cone[r].size()==5?s1:s2;
        auto top=lower_bound(s2.begin(),s2.end(),x);
        size_t j=top-s2.begin();
        for(u64 a:smaller) {
            if (a>=x || !j || (&smaller==&s2 && 2*a>x)) break;
            while(j && a+s2[j-1]>x) --j;
            if(j && a+s2[j-1]==x && hit(a,s2[j-1])) return true;
        }
        j=top-s2.begin();
        for(u64 b:smaller) {
            while(j<s2.size() && s2[j]<x+b)++j;
            if(j>=s2.size())break;
            if(s2[j]==x+b && hit(s2[j],b)) return true;
        }
        if (&smaller!=&s2) {
            j=0;
            for(u64 a:smaller) if(a>x) {
                while(j<s2.size() && s2[j]<a-x)++j;
                if(j>=s2.size())break;
                if(s2[j]==a-x && hit(a,s2[j]))return true;
            }
        }
        return false;
    }

    bool pass(const Graph& g) {
        for (int r:g.roots) {
            if (g.cone[r].size()<5 || expired()) break;
            build(g,r);
            u64 t=g.v[r];
            if(scan(g,r,t,-1)) return true;
            if(g.cone[r].size()<7) continue;
            // First use exact inverse scale, then additive offsets.
            vector<u64> offsets;
            for (u64 a:k) if(a>1 && !(t%a)) offsets.push_back(t/a);
            vector<u64> sh=k;
            for(int i=sh.size();i>1;--i)swap(sh[i-1],sh[rng(i)]);
            for(u64 a:sh) {
                if(t+a<=L) offsets.push_back(t+a);
                if(t!=a) offsets.push_back(t>a?t-a:a-t);
            }
            for(u64 x:offsets) {
                if(expired())break;
                if(!leaves.count(x) && scan(g,r,x,1))return true;
            }
        }
        return false;
    }
    void run(){
        while(!expired()){
            Puzzle p=parent; p.prog=best;
            Graph g(p);
            if(!pass(g))break;
        }
        cerr<<"built="<<built<<" scans="<<scans<<" matches="<<matches<<"\n";
    }
};

int main(int argc,char**argv){return cli<Meet>(argc,argv);}
