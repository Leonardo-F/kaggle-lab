"""New medium-cost cohorts. No external scores or alternate programs."""
from pathlib import Path
from statistics import median
import csv
import hashlib
import json
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"v58-exchange"))
from archive import put,rows,sha,PUZZLES,OFFICIAL
from algorithms.cone_graph import graph

BASE=Path("experiments/v71-guide-131131/score-131131.csv")


def main():
    if sha(BASE)!="b238d4c67bda9dd06d961ce2a5d424f49c5819bd6b1dfd3d023e92034fcc0cbc" or sha(PUZZLES)!=OFFICIAL:
        raise ValueError("wrong input")
    used=set()
    for name in ["src/algorithms/splits.json","docs/reports/v58-input/cohorts.json",
                 "docs/reports/v60-medium/cohorts.json","docs/reports/v63-search/groups.json",
                 "docs/reports/v70-hundred/groups.json"]:
        g=json.loads(Path(name).read_text())
        used.update(g["dev"]+g["holdout"])
    programs=rows(BASE)
    chosen=[]
    lengths={}
    for r in csv.DictReader(PUZZLES.open()):
        k=r["id"]
        if k in used:continue
        p=(json.loads(r["starting_values"]),set(json.loads(r["targets"])),int(r["value_limit"]),48)
        b=median(v.bit_length() for v in p[1])
        v=json.loads(programs[k]);n=len(v)
        if not (60<=n<=195 and 16<=b<=55):continue
        nodes,_=graph(p,v)
        w=set(nodes)|set(p[0])
        # Density proxy: one unordered input pair contributes at most one.
        pairs=sum((x+y in w or x*y in w) for x in w for y in w if x>=y)
        if pairs-n>=30:continue
        grade=hashlib.sha256(("fresh-v78-"+k).encode()).digest()
        chosen.append((n,grade,k))
        lengths[k]=n
    # Pair neighbouring program lengths, alternate the split using a hash bit.
    # Leave both sides equally represented amongst short and long programs.
    chosen.sort(key=lambda r:r[1])
    if len(chosen)<200:raise ValueError(len(chosen))
    seq=sorted(chosen[:200])
    out=dict(dev=[],holdout=[],rest=[k for _,_,k in chosen[200:]])
    for i in range(0,200,2):
        a,b=seq[i:i+2]
        if a[1][0]&1:a,b=b,a
        out["dev"].append(a[2]);out["holdout"].append(b[2])
    if len(set(out["dev"]+out["holdout"]))!=200 or set(out["dev"]+out["holdout"])&used:
        raise ValueError("overlap")
    print(len(used),{s:(len(q),sum(lengths[k]for k in q))for s,q in out.items()})
    put("docs/reports/v78-fresh/groups.json",json.dumps(out,indent=2)+"\n")


if __name__=="__main__":main()
