"""Replay a disjoint 40+60 run, rejecting input/budget mismatches or wrong IDs."""
import argparse
import csv
import json
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'v58-exchange'))
from archive import rows, as_csv, put, dual, sha, length, OFFICIAL, PUZZLES


def join(arm, first, extra, target):
    group=json.loads(Path("docs/reports/v70-hundred/groups.json").read_text())
    if len(group["dev"])!=100 or len(set(group["dev"]))!=100:
        raise ValueError("not 100 distinct tasks")
    if group["first"]+group["extra"]!=group["dev"] or set(group["dev"])&set(group["holdout"]):
        raise ValueError("overlap")
    outputs={}
    fingerprints=[]
    stats=[]
    if sha(PUZZLES)!=OFFICIAL:
        raise ValueError("wrong puzzles")
    with PUZZLES.open(newline="") as f:
        reader=csv.DictReader(f)
        header=reader.fieldnames
        puzzles={r["id"]:[r[k] for k in header] for r in reader}
    for prefix,d in (("first",first),("extra",extra)):
        cfg=json.loads((d/"run.json").read_text())
        if cfg.pop("ids")!=group[prefix] or cfg["arm"]!=arm or cfg["puzzles_sha256"]!=OFFICIAL:
            raise ValueError("wrong trial")
        fingerprints.append(cfg)
        base=rows(cfg["parent"])
        if sha(cfg["parent"])!=cfg["parent_sha256"]:
            raise ValueError("different parent")
        output=rows(d/"output.csv")
        if list(output)!=group[prefix] or rows(d/"input.csv")!={k:base[k] for k in output}:
            raise ValueError("wrong inputs")
        if (d/"puzzles.csv").read_bytes()!=as_csv([puzzles[k] for k in output],header).encode():
            raise ValueError("puzzles changed")
        p,b=dual(d/"output.csv",d/"puzzles.csv")
        summary=json.loads((d/"summary.json").read_text())
        if p!=summary["python"] or b!=summary["bigint"]:
            raise ValueError("receipt mismatch")
        with (d/"ledger.csv").open(newline="") as f:
            ledger=list(csv.DictReader(f))
        if [r["id"] for r in ledger]!=list(output):
            raise ValueError("incomplete ledger")
        for row in ledger:
            k=row["id"]
            if sha(d/k/"out.csv")!=row["sha256"] or rows(d/k/"out.csv")!={k:output[k]}:
                raise ValueError(k)
            if length(base[k])!=int(row["before"]) or length(output[k])!=int(row["after"]):
                raise ValueError("wrong cost")
        outputs.update(output)
        stats+=ledger
    if fingerprints[0]!=fingerprints[1]:
        raise ValueError("mismatched binaries, inputs or CPU budgets")
    put(target/"run.json",json.dumps(dict(cfg,ids=list(outputs)),indent=2)+"\n")
    put(target/"puzzles.csv",as_csv([puzzles[k] for k in outputs],header))
    put(target/"input.csv",as_csv([(k,base[k])for k in outputs]))
    put(target/"output.csv",as_csv(outputs.items()))
    put(target/"ledger.csv",as_csv((r.values() for r in stats),stats[0].keys()))
    p,b=dual(target/"output.csv",target/"puzzles.csv")
    delta=[(k,v)for k,v in outputs.items() if length(v)<length(base[k])]
    put(target/"delta.csv",as_csv(delta))
    baseline=sum(length(base[k]) for k in outputs)
    summary=dict(python=p,bigint=b,baseline=baseline,wins=len(delta),
                 saved=baseline-p["score"],cpu=round(sum(float(r["cpu"])for r in stats),4))
    put(target/"summary.json",json.dumps(summary,indent=2)+"\n")
    print(arm,p["validated"],baseline,p["score"],summary["cpu"],[k for k,v in delta])


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("arm")
    p.add_argument("first",type=Path)
    p.add_argument("extra",type=Path)
    p.add_argument("target",type=Path)
    a=p.parse_args()
    join(a.arm,a.first,a.extra,a.target)
