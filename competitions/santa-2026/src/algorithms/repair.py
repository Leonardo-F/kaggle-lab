"""Neighborhood selection by executed DAG cost and target dependencies."""
import collections
from .common import arithmetic, unpack

def repair_prefix(row,g,p,fraction,previous):
    from functools import lru_cache
    s,t,L,R=unpack(row);regs=s+[None]*(R-len(s));counts=collections.Counter()
    for o,i,j,d in p:
        a,b=regs[i],regs[j];v=arithmetic(o,a,b);regs[d]=v;counts[v]+=1
    roots=set(t)-set(s)
    @lru_cache(None)
    def anc(v):
        if v in s:return frozenset()
        _,a,b=g[v];return frozenset((v,))|anc(a)|anc(b)
    deps={v:anc(v) for v in roots};refs=collections.Counter(x for v in roots for x in deps[v]);remaining=set(roots);removed=[];discard=set();budget=max(1,round(len(g)*fraction))
    while len(remaining)>1 and len(discard)<budget:
        cand=[]
        for v in sorted(remaining):
            ex={x for x in deps[v] if refs[x]==1}
            if not ex:continue
            cost=sum(counts[x] for x in ex);cand.append(((cost/(1+int(v in previous)),cost,-v),v,ex))
        if not cand:break
        _,v,ex=max(cand,key=lambda q:q[0]);remaining.remove(v);removed.append(v);discard|=ex
        for x in deps[v]:refs[x]-=1
    kept=set().union(*(deps[v] for v in remaining)) if remaining else set();have=set(s);prefix=[]
    def visit(v):
        if v in have:return
        e=g[v];visit(e[1]);visit(e[2]);prefix.append((v,e));have.add(v)
    for v in sorted(remaining):visit(v)
    assert {v for v,e in prefix}==kept
    return prefix,removed,dict(removed_nodes=len(g)-len(prefix),removed_targets=len(removed),marginal_executions=sum(counts[v] for v in discard),budget=budget)

def shared_prefix(row,g,p,fraction,previous):
    from functools import lru_cache
    s,t,L,R=unpack(row);regs=s+[None]*(R-len(s));counts=collections.Counter()
    for o,i,j,d in p:
        a,b=regs[i],regs[j];v=arithmetic(o,a,b);regs[d]=v;counts[v]+=1
    roots=set(t)-set(s)
    @lru_cache(None)
    def anc(v):
        if v in s:return frozenset()
        _,a,b=g[v];return frozenset((v,))|anc(a)|anc(b)
    deps={v:anc(v) for v in roots};refs=collections.defaultdict(set)
    for v,ds in deps.items():
        for x in ds:refs[x].add(v)
    budget=max(1,round(len(g)*fraction));remaining=set(roots);removed=set();discard=set();shared=0
    while len(remaining)>1 and len(discard)<budget:
        groups={frozenset([v]) for v in remaining}|{frozenset(rs&remaining) for rs in refs.values() if 2<=len(rs&remaining)<len(remaining)};cand=[]
        for group in sorted(groups,key=lambda x:tuple(sorted(x))):
            ex={x for v in group for x in deps[v] if (refs[x]&remaining)<=group}-discard
            if not ex:continue
            cost=sum(counts[x] for x in ex);repeat=sum(v in previous for v in group)/len(group);over=max(0,len(discard)+len(ex)-budget)/budget;sh=sum(len(refs[x]&remaining)>1 for x in ex)
            quality=cost/(1+repeat)/(1+2*over)*(1+.35*sh/len(ex));cand.append(((quality,cost,-len(group),tuple(sorted(group))),group,ex,sh))
        if not cand:break
        _,group,ex,sh=max(cand,key=lambda z:z[0]);remaining-=group;removed|=group;discard|=ex;shared+=sh
    have=set(s);prefix=[]
    def visit(v):
        if v in have:return
        e=g[v];visit(e[1]);visit(e[2]);prefix.append((v,e));have.add(v)
    for v in sorted(remaining):visit(v)
    return prefix,removed,dict(removed_nodes=len(g)-len(prefix),removed_targets=len(removed),shared_nodes=shared,budget=budget)
