#pragma once
#include "beam.hpp"

namespace joint {
// A decomposition may have *two* genuinely unknown operands. Keep a
// shortlist of promising quotient/residue pairs and solve both sides
// independently. Permit residues outside the canonical interval as well.
class Refine {
    InverseBeam& b;
    const Shelf& a;
    struct Split {
        double rank;
        I m,q,r;
        int i, sign;
        bool operator<(const Split& x) const { return rank < x.rank; }
    };
    vector<Split> queue;
    int capacity;
    I t;
    double base;
    double estimate(I x,int j) const {
        if (!x) return 0;
        if (j>=0) return a.cost(j)+(j<a.n ? b.penalties[j]*.78 : 0.);
        return max(2.,base+.173*log2(double(x)));
    }
    void push(int i,I q) {
        I m=a.d[i].v;
        if (m<2 || q<2 || Wide(m)*q>a.limit) return;
        I z=m*q;
        if (z==t) return;
        I r=abs(t-z);
        int iq=a.find(q), ir=a.find(r);
        int cost=2+a.cost(i)+a.cost(iq)+a.cost(ir);
        if (cost>b.best || (iq>=0 && ir>=0 && !a.cost(i))) return;
        double rank=2+estimate(m,i)+estimate(q,iq)+estimate(r,ir);
        if (rank>b.best+1.8) return;
        rank+=b.rng.unit()*.56;
        if (int(queue.size())==capacity && rank>=queue.front().rank) return;
        if (int(queue.size())==capacity) {
            pop_heap(queue.begin(),queue.end());
            queue.pop_back();
        }
        queue.push_back({rank,m,q,r,i,z<t ? 1 : -1});
        push_heap(queue.begin(),queue.end());
    }
    bool compose(I x,Graph& out,int cost,bool exact) {
        int j=a.find(x);
        if (j>=0) {
            if (a.cost(j)>cost) return false;
            a.amend(out,j);
            return true;
        }
        if (cost<2) return false;
        if (a.two(x,out)) return true;
        if (cost<3) return false;
        if (exact && a.three(x,out)) return true;
        Graph backup;
        for (int i=0; i<a.n; ++i) {
            I m=a.d[i].v;
            if (m<=1 || m>=x) continue;
            I q=x/m;
            for (int h=0;h<2;++h,++q) {
                I r=abs(x-m*q);
                if (q<2 || Wide(q)*m>a.limit) continue;
                int iq=a.find(q), ir=r ? a.find(r) : 0;
                int n=1+int(r>0)+a.cost(iq)+a.cost(ir);
                if (n>cost || n>4 || (n==4 && !backup.empty())) continue;
                Graph g;
                if (iq<0 && (!(!r || ir<a.n) || !a.two(q,g))) continue;
                if (ir<0 && (iq>=a.n || !a.two(r,g))) continue;
                a.amend(g,iq);
                if (r && ir!=iq) a.amend(g,ir);
                g.push_back({m*q,m,q,'*'});
                if (r) g.push_back({x,m*q,r,h ? '-' : '+'});
                if (g.size()<=3) {
                    out=std::move(g);
                    return true;
                }
                backup=std::move(g);
            }
        }
        out=std::move(backup);
        return !out.empty();
    }
    void evaluate(const Split& e,bool exact) {
        int c=int(b.best)-2-a.cost(e.i);
        Graph left,right;
        int ir=a.find(e.r);
        if (!compose(e.q,left,c-a.cost(ir),exact)) return;
        if (!compose(e.r,right,c-int(left.size()),exact)) return;
        Graph g;
        a.amend(g,e.i);
        g.insert(g.end(),left.begin(),left.end());
        g.insert(g.end(),right.begin(),right.end());
        g.push_back({e.m*e.q,e.m,e.q,'*'});
        g.push_back({t,e.m*e.q,e.r,e.sign>0 ? '+' : '-'});
        b.consider(g,{});
    }
public:
    Refine(InverseBeam& original,int limit)
        : b(original),a(b.a),capacity(limit),t(b.target),
          base(1.32-.37*log2(double(a.n))) {}
    Graph improve(int mode) {
        if (b.best<3 || capacity<=0) return b.winner;
        for (int i=0;i<a.n;++i) {
            I m=a.d[i].v;
            if (m<=1 || m>=t) continue;
            I q=t/m;
            for (int j=-3; j<=4; ++j) push(i,q+j);
        }
        if (mode & 1) for (int i=a.n; i<int(a.d.size()); ++i) {
            I m=a.d[i].v;
            if (m<=1 || m>=t) continue;
            I q=t/m;
            push(i,q);
            push(i,q+1);
        }
        if ((mode & 2) && b.best>=4. && t>1'000'000) {
            vector<I> quotients;
            for (int j=a.n;j<int(a.d.size());++j)
                if (a.d[j].v<t) quotients.push_back(a.d[j].v);
            sort(quotients.begin(),quotients.end());
            for (int i=0;i<a.n;++i) {
                I m=a.d[i].v;
                if (m<=1 || m>=t) continue;
                I q=t/m;
                auto pos=lower_bound(quotients.begin(),quotients.end(),q)-quotients.begin();
                for (int j=max(0,int(pos)-5);j<min<int>(quotients.size(),pos+6);++j)
                    if (abs(quotients[j]-q)>4) push(i,quotients[j]);
            }
        }
        sort_heap(queue.begin(),queue.end());
        int considered=0;
        for (auto& e:queue) {
            if (e.rank>b.best+1.35) break;
            evaluate(e,(mode&4) && ++considered<=4);
        }
        return b.winner;
    }
};

// Construct the dictionary while selecting the next target by expected
// cost relative to its bit length. The pre-existing beam is the initial
// upper bound. Extra work is spent only on the shortlisted target(s).
class Orchard {
    Builder b;
    int mode, span;

    void foundation(int flavor) {
        if (flavor<6) {
            b.basis();
            return;
        }
        b.binary(1);
        if (b.p.limit>=2) b.binary(2);
        auto make=[&](I a,I y) {
            if (Wide(a)*y<=b.p.limit && b.contains(a) && b.contains(y))
                b.append({a*y,a,y,'*'});
        };
        I root=array<int,8>{3,5,6,7,9,10,12,15}[(flavor-6)%8];
        if (root<=b.p.limit) {
            b.binary(root);
            make(root,root);
            make(root*root,root);
            make(root*root,root*root);
            if (b.rng(2)) make(root*root*root,root*root*root);
        }
        if (b.rng(3)) {
            if (b.p.limit>=4) b.binary(4);
            make(4,4); make(16,16);
            make(256,256);
        }
    }
public:
    Orchard(const Puzzle& p,Random& random,int flavor,int width,int options,
            double age,double temp,int mode,int span)
        : b(p,random,6+flavor%6,width,0,options,age,temp),mode(mode),span(span) {
        foundation(flavor);
    }
    Graph run(const vector<I>& hints={},const vector<I>& ahead={}) {
        auto& p=b.p;
        double relative=(mode&8) ? .11+b.rng.unit()*.085 : 0;
        while (true) {
            vector<I> todo;
            for (I t:hints) if (!b.contains(t)) todo.push_back(t);
            if (todo.empty()) for (I t:ahead) if (!b.contains(t)) todo.push_back(t);
            if (todo.empty()) for (I t:p.targets) if (!b.contains(t)) todo.push_back(t);
            if (todo.empty()) break;
            auto anchors=b.pool;
            b.rng.shuffle(anchors);
            auto price=b.charges(anchors);
            Shelf a(anchors,p.limit);
            vector<pair<double,I>> options;
            for (I t:todo) {
                double est=b.readiness(a,t)-relative*log2(double(t));
                double bonus=0;
                for (I y:todo) if (y!=t && a.find(abs(y-t))>=0) bonus+=.45;
                options.emplace_back(est-min(bonus,2.)+b.rng.unit()*b.noise,t);
            }
            sort(options.begin(),options.end());
            double best=1e8;
            Graph chosen;
            I selected=options.front().second;
            InverseBeam engine(a,price,b.rng,b.width,3,b.slope,b.noise);
            for (int i=0;i<min(b.shortlist,int(todo.size()));++i) {
                auto [priority,t]=options[i];
                Graph g=engine.solve(t);
                if (g.size()>=4 && span) g=Refine(engine,span).improve(mode);
                if (g.empty()) continue;
                double cost=g.size()+.16*priority-relative*log2(double(t))+b.rng.unit()*b.noise;
                if (cost<best) {
                    selected=t;
                    best=cost;
                    chosen=std::move(g);
                }
                if (chosen.size()<=1) break;
            }
            if (chosen.empty()) b.binary(selected);
            else for (auto e:chosen) b.append(e);
            if (!b.contains(selected)) throw logic_error("no progress");
        }
        return patch(p,b.g,{});
    }
};
} // namespace joint
