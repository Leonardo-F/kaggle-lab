"""Observe the old trial (including its existing hard-budget failure); not formal results."""
import argparse
import json
import resource
import time
from pathlib import Path
import probe as p

IDS = ("scored_0581", "scored_0771", "scored_0728")
def usage():
    r=resource.getrusage(resource.RUSAGE_CHILDREN)
    return dict(parent=time.process_time(),child_user=r.ru_utime,child_system=r.ru_stime)
def diff(a,b):
    return {k:b[k]-a[k] for k in a}
def main():
    a=argparse.ArgumentParser()
    for k in ("puzzles","source","out"):a.add_argument(k,type=Path)
    a.add_argument("id",choices=IDS);a.add_argument("--binary",type=Path)
    z=a.parse_args()
    p.require(p.sha(z.puzzles)==p.F["puzzles"] and p.sha(z.source)==p.F["input"],"input hash")
    rows=p.read(z.puzzles);base=json.loads(p.read(z.source)[z.id]["program"]);row=rows[z.id]
    z.out.mkdir(parents=True)
    if z.binary:p.V21=z.binary.resolve()
    child=p.child;events=[]
    def measured(cmd,remaining,data=None):
        start=usage()
        rec=dict(command=list(map(str,cmd)),remaining=remaining,rlimit=__import__("math").ceil(remaining))
        events.append(rec)
        try:
            result=child(cmd,remaining,data)
            rec["returncode"]=result.returncode
            (z.out/"child.stderr").write_text(result.stderr)
            (z.out/"child.stdout").write_text(result.stdout)
            return result
        except Exception as exc:
            rec["exception"]=repr(exc)
            raise
        finally:rec["cpu"]=diff(start,usage())
    p.child=measured
    start=usage();error=None;log=None
    try:
        _,prog,log=p.trial(row,base,"A",z.out)
    except Exception as exc:
        error=repr(exc)
    total=diff(start,usage())
    rec=dict(id=z.id,arm="A",diagnostic=True,target=p.F["target_cpu_s"],hard=p.F["hard_cpu_s"],
             seed=p.F["seed"],binary_sha256=p.sha(p.V21),total_cpu=total,total_seconds=sum(total.values()),
             exit_reason=error or "normal",trial=log,children=events)
    # Only the audit is performed outside the measured arm. Do not accept an
    # over-budget program as a formal result.
    output=z.out/"out.csv"
    if output.exists():
        rec["replay"]=p.dual(z.out/"p.csv",output)
        rec["output_program_sha256"]=__import__("hashlib").sha256(p.compact(json.loads(p.read(output)[z.id]["program"])).encode()).hexdigest()
    p.save(z.out/"receipt.json",rec)
    print(json.dumps(rec,indent=2),flush=True)
if __name__=="__main__":main()
