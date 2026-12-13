"""Generate a new shared arithmetic intermediate from target inverse relations."""
import argparse
import csv
import json
from itertools import combinations_with_replacement
from multiprocessing import Pool
from joint import closure, graph, reachable, replay, schedule, read, unpack
from algorithms.cone_graph import inverse, reps


def hubs(q, seed, budget, internal=False):
    replay(q,seed)
    g,order=graph(q,seed)
    targets=sorted(set(q[1])-set(q[0]))
    tested=0; steps=[]
    for _ in range(4):
        topo=reachable(q,g)
        assert topo is not None
        g={v:g[v] for v in topo}
        available=sorted(set(g)|set(q[0]))
        rewrite_roots=targets
        ancestors={}
        if internal:
            reach_counts={}
            for t in targets:
                for v in closure(g,[t]):
                    reach_counts[v]=reach_counts.get(v,0)+1
            extra=[v for v in topo if v not in targets]
            extra.sort(key=lambda v:(-reach_counts.get(v,0),-v.bit_length(),v))
            rewrite_roots=targets+extra[:48]
            for v in available:
                ancestors[v]=set(closure(g,[v]))
        latent={}
        for t in rewrite_roots:
            for x in available:
                if x==t or (internal and t in ancestors[x]): continue
                for h,recipe in inverse(t,x):
                    if 0<h<=q[2] and h not in g and h not in q[0] and h not in rewrite_roots:
                        latent.setdefault(h,{}).setdefault(t,[]).append(recipe)
        latent={h:d for h,d in latent.items() if len(d)>1}
        generators={}
        for a,b in combinations_with_replacement(available,2):
            for v,r in reps(a,b,q[2]):
                if v in latent:
                    generators.setdefault(v,[]).append(r)
        best=None
        for h in sorted(generators,key=lambda v:(-len(latent[v]),v)):
            anchor_recipes=sorted(generators[h],key=lambda r:(max(order.get(x,10**9) for x in r[1:]),r))
            for anchor in anchor_recipes[:3]:
                # Drop a target if its cheapest recipe creates a cycle with the
                # current support. Reachability, scheduling and replay gate all output.
                recipes={t:min(rr,key=lambda r:(max(order.get(x,10**9) for x in r[1:] if x!=h),r))
                         for t,rr in latent[h].items()
                         if not internal or all(t not in ancestors[x] for x in anchor[1:])}
                if len(recipes)<2:continue
                for removed in [None]+(list(sorted(recipes)) if len(recipes)>=3 else []):
                    if tested>=budget:break
                    tested+=1
                    patch={h:anchor,**{t:r for t,r in recipes.items() if t!=removed}}
                    candidate={**g,**patch}
                    t=reachable(q,candidate)
                    if t is None or len(t)>=len(seed) or (best and len(t)>=len(best[0])):continue
                    p=schedule(q,candidate,order,t)
                    if p is None:continue
                    replay(q,p)
                    best=p,candidate,h,tuple(sorted(set(patch)-{h}))
                if tested>=budget:break
            if tested>=budget:break
        if not best:break
        p,g,h,ts=best
        steps.append({'helper':h,'targets':ts,'saving':len(seed)-len(p)})
        seed=p
        if tested>=budget:break
    return seed,dict(evaluations=tested,saved=sum(x['saving'] for x in steps),accepted=steps)


def task(x):
    k,q,p,budget,internal=x
    p,meta=hubs(q,p,budget,internal)
    return k,p,meta


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('puzzles');p.add_argument('baseline');p.add_argument('output')
    p.add_argument('--internal',action='store_true')
    p.add_argument('--budget',type=int,default=750);p.add_argument('--jobs',type=int,default=8)
    a=p.parse_args();puzzles=read(a.puzzles);base=read(a.baseline)
    args=[(k,unpack(r),json.loads(base[k]['program']),a.budget,a.internal) for k,r in puzzles.items()]
    with Pool(a.jobs) as pool: result=list(pool.imap(task,args,chunksize=1))
    with open(a.output,'w',newline='') as f:
        w=csv.writer(f);w.writerow(('id','program'))
        for k,program,meta in result:w.writerow((k,json.dumps(program,separators=(',',':'))))
    with open(a.output+'.json','w') as f:
        json.dump({k:m for k,_,m in result},f,indent=2)
    print(f'shared latent hub: {len(result)} cases, {sum(m["saved"] for _,_,m in result)} saved, {sum(m["evaluations"] for _,_,m in result)} evaluations')
if __name__=='__main__':main()
