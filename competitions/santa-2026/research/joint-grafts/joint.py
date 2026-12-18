"""Bounded research ablation: single recipes versus connected recipe packages."""
import argparse
import csv
import json
import sys
from itertools import combinations
from multiprocessing import Pool
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'src'))
from algorithms.common import unpack
from algorithms.cone_graph import graph, reachable, replay, schedule


def closure(g, roots, stop=frozenset()):
    out = {}
    def visit(v):
        if v in stop or v in out or v not in g:
            return
        out[v] = g[v]
        _, x, y = g[v]
        visit(x)
        visit(y)
    for v in roots:
        visit(v)
    return out


def optimize(q, seed, donors, arm, budget):
    replay(q, seed)
    donor_graphs = []
    for name, program in donors:
        replay(q, program)
        dg, _ = graph(q, program)
        donor_graphs.append((name, closure(dg, q[1])))
    g, order = graph(q, seed)
    g = closure(g, q[1])
    winner, credits = seed, {}
    evaluations = cycles = illegal_schedule = improved = 0
    accepted = []
    for _ in range(3):
        scheduled = []
        for name, donor in donor_graphs:
            shared = sorted(set(g) & set(donor))
            local = [(v,) for v in shared if donor[v] != g[v]]
            packages = []
            if arm == 'joint':
                targets = sorted(set(q[1]) & set(donor))
                cones = {t: set(closure(donor, [t])) for t in targets}
                pairs = [(x, y) for x,y in combinations(targets, 2)
                         if (cones[x] & cones[y]) - set(g)]
                pairs.sort(key=lambda xy:(-len(cones[xy[0]] & cones[xy[1]]), xy))
                packages.extend(('bundle', xs) for xs in pairs[:32])
                packages.extend(('cone', (v,)) for v in sorted(shared, key=lambda x:(x not in targets,-x)))
            recipes = [('recipe', xs) for xs in local]
            sequence = []
            for i in range(max(len(recipes), len(packages))):
                if i<len(recipes):sequence.append(recipes[i])
                if i<len(packages):sequence.append(packages[i])
            scheduled.append((name, donor, sequence))
        applied = False
        done = set()
        for idx in range(max((len(s[2]) for s in scheduled),default=0)):
            for name, dg, sequence in scheduled:
                if idx>=len(sequence):continue
                kind, roots=sequence[idx]
                if kind=='recipe':
                    patch={roots[0]:dg[roots[0]]}
                else:
                    # Stop at already available non-root values. In a two-target
                    # package both roots must move together; new ancestors deduplicate.
                    patch=closure(dg, roots, set(g)-set(roots))
                    if kind=='cone' and len(patch)==1:
                        # Also allow relocation across existing shared boundaries.
                        patch=closure(dg,roots)
                patch={v:r for v,r in patch.items() if g.get(v)!=r}
                if not patch:continue
                key=tuple(sorted(patch.items()))
                if key in done:continue
                if evaluations>=budget:
                    break
                done.add(key)
                evaluations+=1
                candidate={**g,**patch}
                topo=reachable(q,candidate)
                if topo is None:
                    cycles+=1
                    continue
                if len(topo)>=len(winner):continue
                p=schedule(q,candidate,order,topo)
                if p is None:
                    illegal_schedule+=1
                    continue
                replay(q,p)
                improved+=len(winner)-len(p)
                accepted.append({'donor':name,'mode':kind,'roots':roots,'saving':len(winner)-len(p)})
                winner=p
                g={k:candidate[k] for k in topo}
                applied=True
            if evaluations>=budget:break
        if not applied or evaluations>=budget:break
    return winner,dict(evaluations=evaluations,rejected_cycles_or_missing=cycles,
                       rejected_schedule=illegal_schedule,saved=improved,accepted=accepted)


def read(path):
    with open(path,newline='') as f:
        rows=list(csv.DictReader(f))
    result={r['id']:r for r in rows}
    if len(result)!=len(rows):raise ValueError('duplicate id')
    return result


def task(arg):
    k,q,seed,donors,arm,budget=arg
    p,m=optimize(q,seed,donors,arm,budget)
    return k,p,m


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('puzzles');p.add_argument('baseline');p.add_argument('output')
    p.add_argument('--source',action='append',default=[],help='NAME=CSV')
    p.add_argument('--arm',required=True,choices=('single','joint'))
    p.add_argument('--budget',type=int,default=500);p.add_argument('--jobs',type=int,default=8)
    a=p.parse_args()
    puzzles=read(a.puzzles);baseline=read(a.baseline)
    donors=[(name,read(file)) for name,file in (spec.split('=',1) for spec in a.source)]
    input_args=[(k,unpack(row),json.loads(baseline[k]['program']),
                 [(name,json.loads(data[k]['program'])) for name,data in donors if k in data],
                 a.arm,a.budget) for k,row in puzzles.items()]
    with Pool(a.jobs) as pool:
        result=list(pool.imap(task,input_args,chunksize=1))
    with open(a.output,'w',newline='') as f:
        w=csv.writer(f);w.writerow(('id','program'))
        for k,program,meta in result:w.writerow((k,json.dumps(program,separators=(',',':'))))
    Path(a.output+'.json').write_text(json.dumps({k:m for k,_,m in result},indent=2)+'\n')
    print(f'{a.arm}: {len(result)} cases, {sum(m["saved"] for _,_,m in result)} saved, {sum(m["evaluations"] for _,_,m in result)} evaluations')
if __name__=='__main__':main()
