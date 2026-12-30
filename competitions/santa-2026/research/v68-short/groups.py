"""Select short, nontrivial programs without using any competing program."""
from pathlib import Path
from statistics import median
import csv
import hashlib
import json
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1]/"v58-exchange"))
from archive import rows, length, put, PUZZLES, sha

BASE=Path("submissions/joint-best-per-puzzle-score-131136.csv")


def main():
    if sha(BASE)!="165c9badd1da80d4cea73ad1c8a6d4b524f29fc714747cc3517123b2433ceac9":
        raise ValueError("wrong parent")
    d=rows(BASE)
    used=set()
    for source in ("v58-input/cohorts", "v60-medium/cohorts","v63-search/groups"):
        g=json.loads(Path("docs/reports/"+source+".json").read_text())
        used.update(g["dev"]+g["holdout"])
    chosen=[]
    for r in csv.DictReader(PUZZLES.open()):
        k=r["id"]
        n=length(d[k])
        if 45<=n<125 and median([x.bit_length() for x in json.loads(r["targets"])])<30:
            chosen.append(k)
    chosen.sort(key=lambda k: hashlib.sha256(("v68:"+k).encode()).digest())
    fresh=[k for k in chosen if k not in used]
    if len(fresh)<80:
        raise ValueError(len(fresh))
    parts=dict(dev=fresh[:40],holdout=fresh[40:80],rest=fresh[80:]+[k for k in chosen if k in used])
    print({k:(len(v),sum(length(d[i]) for i in v))for k,v in parts.items()})
    put('docs/reports/v68-short/groups.json',json.dumps(parts,indent=2)+'\n')


if __name__=='__main__':
    main()
