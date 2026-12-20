"""Standalone repeatable cloud V18 baseline: explicit right-first RNG order."""
from pathlib import Path
import argparse
from runner import *

def main(a):
    out=a.out.resolve();build=a.build.resolve();bloom=a.bloom.resolve()
    variant=json.loads((build/"build.json").read_text())["variant"]
    if (a.order,variant) not in (("right","right"),("left","probe")):
        raise ValueError("right uses right build; left uses probe build with tracing disabled")
    env=base_env() if a.order=="right" else dict(base_env(),SANTA_CONSTRUCTOR_ORDER="left",SANTA_RESCUE_ORDER="left")
    if not 1<=len(a.ids)<=24:raise ValueError("research baseline limited to 24 explicit IDs")
    out.mkdir(parents=True,exist_ok=False)
    core=pin();rows=subset(a.puzzles,a.ids,out/"puzzles.csv")
    meta=metadata(a.puzzles,build,bloom,core);meta.update(ids=a.ids,order=a.order,subset_sha256=sha(out/"puzzles.csv"))
    dump(out/"metadata.json",meta)
    fp={}
    for iteration in (1,2):
        label=f"repeat_{iteration}";records=[]
        for row in rows:
            r=portfolio(row,build,bloom,out/label/row["id"],env)
            records.append(r)
            print(label,row["id"],r["a"]["steps"],r["R"]["steps"],r["R"]["program_sha256"],flush=True)
        dump(out/(label+".json"),records)
        dump(out/(label+"-receipts.json"),outputs(out,rows,records,label))
        fp[label]={r["id"]:fingerprint(r) for r in records}
    dump(out/"fingerprints.json",fp)
    if fp["repeat_1"]!=fp["repeat_2"]:raise RuntimeError("cloud baseline drift")
    print("same native graph, program, candidate and hub fingerprints on two runs",flush=True)

if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--puzzles",required=True,type=Path);p.add_argument("--ids",nargs="+",default=DIAG_IDS)
    p.add_argument("--build",required=True,type=Path);p.add_argument("--bloom",required=True,type=Path)
    p.add_argument("--order",choices=("right","left"),default="right")
    p.add_argument("--out",required=True,type=Path);main(p.parse_args())
