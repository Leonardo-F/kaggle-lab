"""Match 100 short dependent-program tasks to 100 untested ones by length."""
from pathlib import Path
import csv
import hashlib
import json
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1]/"v58-exchange"))
from archive import sha, rows, length, put, OFFICIAL, PUZZLES

PARENT = Path("submissions/joint-best-per-puzzle-score-131130.csv")


def main():
    if sha(PUZZLES)!=OFFICIAL or sha(PARENT)!="598e92a1339cf1f73bbe213542d0b7925153cda003c62ea4dd22a3f433e14c8f":
        raise ValueError("input bytes changed")
    before=set()
    reserved=set()
    for name in ["src/algorithms/splits.json","docs/reports/v58-input/cohorts.json",
                 "docs/reports/v60-medium/cohorts.json","docs/reports/v63-search/groups.json",
                 "docs/reports/v70-hundred/groups.json","docs/reports/v78-fresh/groups.json"]:
        g=json.loads(Path(name).read_text())
        before.update(g["dev"])
        reserved.update(g["holdout"])
    current=set(g["dev"]+g["holdout"])
    p=rows(PARENT)
    n={k:length(v) for k,v in p.items()}
    pool=set()
    for r in csv.DictReader(PUZZLES.open()):
        k=r["id"]
        if k in current or not (80<=n[k]<=125):continue
        if len(json.loads(r["targets"]))>=25 and max(json.loads(r["starting_values"]))<=34:
            pool.add(k)

    def key(k):
        return hashlib.sha256(("small81/"+k).encode()).digest()
    hold=sorted(pool-before,key=key)[:100]
    free=pool-reserved-set(hold)
    dev=[]
    for h in hold:
        k=min(free,key=lambda x:(abs(n[x]-n[h]), x in before, key(x)))
        free.remove(k)
        dev.append(k)
    if len(set(dev+hold))!=200 or set(dev)&reserved or set(hold)&before:
        raise ValueError("overlap")
    groups=dict(dev=dev,holdout=hold,rest=sorted(free,key=key))
    print("pool",len(pool),"new dev",len(set(dev)-before),
          {k:(len(q),sum(n[x]for x in q))for k,q in groups.items()})
    put("docs/reports/v81-small/groups.json",json.dumps(groups,indent=2)+"\n")


if __name__=="__main__":
    main()
