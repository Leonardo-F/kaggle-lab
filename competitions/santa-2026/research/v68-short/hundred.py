"""Extend the 40 short-program trials, retaining all earlier groups."""
from pathlib import Path
import json
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"v58-exchange"))
from archive import put, rows, length


def main():
    folder=Path("docs/reports")
    group=json.loads((folder/"v68-short/groups.json").read_text())
    seen=set()
    for path in ("v58-input/cohorts", "v60-medium/cohorts", "v63-search/groups"):
        obj=json.loads((folder/(path+".json")).read_text())
        seen.update(obj["dev"]+obj["holdout"])
    extra=[k for k in group["rest"] if k not in seen][:60]
    dev=group["dev"]+extra
    holdout=group["holdout"]
    rest=[k for k in group["rest"] if k not in extra]
    if len(dev)!=100 or len(set(dev+holdout+rest))!=233 or set(dev)&seen:
        raise ValueError("bad sample")
    out=dict(dev=dev,holdout=holdout,rest=rest,first=group["dev"],extra=extra)
    d=rows("submissions/joint-best-per-puzzle-score-131136.csv")
    print({k:(len(v),sum(length(d[i]) for i in v)) for k,v in out.items()})
    put(folder/"v70-hundred/groups.json",json.dumps(out,indent=2)+"\n")


if __name__=="__main__":
    main()
