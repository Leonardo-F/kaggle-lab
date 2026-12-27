"""Stratify a fresh test using official numbers and the current legal score."""
from pathlib import Path
from statistics import median
import csv
import hashlib
import json
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1]/"v58-exchange"))
from archive import rows, length, put, PUZZLES, sha

BASE=Path("experiments/v60-ref-131138/score-131138.csv")


def main():
    if sha(BASE)!="543ec7dde25df88c41ac2316ad894d75eeb39ef9bdce537eb9a8156f75a6c82e":
        raise ValueError("wrong parent")
    d=rows(BASE)
    earlier=set()
    for name in ("v58-input","v60-medium"):
        g=json.loads(Path(f"docs/reports/{name}/cohorts.json").read_text())
        earlier.update(g['dev']+g['holdout'])
    selected=[]
    for r in csv.DictReader(PUZZLES.open()):
        k=r["id"]
        t=json.loads(r['targets'])
        if (max(json.loads(r['starting_values']))<50 and min(t).bit_length()<=23
                and int(median(t)).bit_length()<=32 and max(t).bit_length()>=32
                and len(t)>=22 and length(d[k])>=80):
            selected.append(k)
    selected.sort(key=lambda k: hashlib.sha256(("v63-targets-"+k).encode()).digest())
    fresh=[k for k in selected if k not in earlier]
    ret={'dev':fresh[:32],'holdout':fresh[32:64],'rest':fresh[64:]+[k for k in selected if k in earlier]}
    print({k:(len(v),sum(length(d[i]) for i in v)) for k,v in ret.items()})
    put('docs/reports/v63-search/groups.json',json.dumps(ret,indent=2)+'\n')


if __name__=='__main__':
    main()
