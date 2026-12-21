"""Independent hundred-case replay, recipe and signed-gate audit."""
import json
import math
import tempfile
from pathlib import Path
import concurrent.futures

import probe as p
from sol_check import C, check_frozen, digest

def row_dual(args):
    row,x=args
    with tempfile.TemporaryDirectory() as d:
        tmp=Path(d)
        p.write(tmp/"puzzles.csv",[row])
        result={}
        for label,program in x.items():
            sub=tmp/f"{label}.csv"
            p.write(sub,[p.answer(row["id"],program)])
            r=p.dual(tmp/"puzzles.csv",sub)
            p.require(r["python"]["score"]==len(program) and r["python"]["validated"]==1 and r["python"]["submission_sha256"]==p.sha(sub),"single replay score/hash")
            result[label]=r
        return row["id"],result

def gate(rr,replay_ok):
    p.require(len(rr)==100 and len({r["id"] for r in rr})==100,"gate requires 100 unique rows")
    t=C["pass_all"]
    delta=sum(r["A_minus_B"] for r in rr)
    pure=sum(r["A_minus_pure"] for r in rr)
    largest=max(0,max(r["A_minus_B"] for r in rr))
    a,b=sum(r["cpu_A"] for r in rr),sum(r["cpu_B"] for r in rr)
    pure_wins=sum(r["A_minus_pure"]>0 for r in rr)
    checks=dict(sum_A_minus_B=delta>=t["sum_A_minus_B_min"],
                sum_A_minus_pure=pure>=t["sum_A_minus_pure_min"],
                count_pure_strictly_shorter_than_A=pure_wins>=t["count_pure_strictly_shorter_than_A_min"],
                sum_A_minus_B_excluding_largest_paired_win=delta-largest>=t["sum_A_minus_B_excluding_largest_paired_win_min"],
                aggregate_B_over_A_cpu=b/a<=t["aggregate_B_over_A_cpu_max"],
                max_cpu_each_arm_per_id=all(math.isfinite(r["cpu_"+x]) and 0<r["cpu_"+x]<=t["max_cpu_each_arm_per_id"] for r in rr for x in "AB"),
                dual_replay=replay_ok)
    return dict(passed=all(checks.values()),checks=checks,n=len(rr),H=sum(r["H"] for r in rr),A=sum(r["A"] for r in rr),
                pure=sum(r["pure"] for r in rr),B=sum(r["B"] for r in rr),
                sum_A_minus_B=delta,sum_A_minus_pure=pure,count_pure_strictly_shorter_than_A=pure_wins,
                count_pure_longer_than_A=sum(r["A_minus_pure"]<0 for r in rr),
                sum_A_minus_B_excluding_largest_paired_win=delta-largest,largest_paired_win=largest,
                paired_wins=sum(r["A_minus_B"]>0 for r in rr),paired_ties=sum(r["A_minus_B"]==0 for r in rr),
                paired_losses=sum(r["A_minus_B"]<0 for r in rr),
                A_saved=sum(r["H"]-r["A"] for r in rr),pure_saved=sum(r["H"]-r["pure"] for r in rr),B_saved=sum(r["H"]-r["B"] for r in rr),
                B_v21_saved=sum(r["pure"]-r["B"] for r in rr),cpu_A=a,cpu_B=b,aggregate_B_over_A_cpu=b/a,
                max_cpu_A=max(r["cpu_A"] for r in rr),max_cpu_B=max(r["cpu_B"] for r in rr),
                note="signed A_minus_pure, including negative values; no cross-arm fusion")

def verify(qs,source,out,save=False):
    rows,base,m=check_frozen(qs,source,out)
    ids=[r["id"] for r in m["entries"]]
    ledger=json.loads((out/"ledger.json").read_text())
    p.require([r["id"] for r in ledger]==ids,"ledger ids")
    programs={};receipts={}
    for label in p.LABELS:
        path=out/f"{label}.csv";sub=p.read(path)
        p.require(list(sub)==ids,"output ids "+label)
        programs[label]={i:json.loads(r["program"]) for i,r in sub.items()}
        result=p.dual(out/"puzzles.csv",path)
        p.require(result["python"]["validated"]==100 and result["python"]["puzzles"]==100 and
                  result["python"]["score"]==sum(map(len,programs[label].values())) and
                  result["python"]["submission_sha256"]==p.sha(path) and
                  result["python"]["puzzles_sha256"]==p.sha(out/"puzzles.csv"),"batch replay/hash")
        receipts[label]=result
    rr=[];tasks=[]
    for rec,entry in zip(ledger,m["entries"]):
        i=rec["id"];row=rows[i];old=base[i];q=p.unpack(row);x={k:v[i] for k,v in programs.items()}
        p.require(rec["stratum"]==entry["stratum"] and rec["order"]==entry["order"] and x["input"]==old,"base/order")
        p.require(all(digest(v)==rec["hashes"][k] for k,v in x.items()),"program hash")
        p.require(len(x["A"])<=len(old) and len(x["B"])<=len(x["pure"])<=len(old),"nonmonotone arm")
        t,cut=p.select(row,old);g,_=p.graph(q,old)
        d=rec["B"]["join"]
        p.require(len(cut)==entry["cost"] and t==d["target"] and
                  d["old"]==[[op,a,b,z] for z,(op,a,b) in g.items() if z in cut],"cut witness")
        p.require(len(d["candidates"])==d["hits"] and d["paid"]==entry["paid_count"],"witness count/paid")
        p.require(d["native_cpu"]<=64,"native CPU cap")
        for w in d["candidates"]:p.apply_steps(q,old,t,cut,w)
        if "chosen" in d:
            witness=d["candidates"][d["chosen"]];h,_=p.apply_steps(q,old,t,cut,witness)
            p.require(p.graph(q,x["pure"])[0]==h and len(x["pure"])<len(old),"pure changed retained recipes")
        else:p.require(x["pure"]==old,"unattributed arithmetic")
        h,a,pure,b=(len(x[k]) for k in p.LABELS)
        rr.append(dict(id=i,stratum=entry["stratum"],cost=entry["cost"],order=entry["order"],H=h,A=a,pure=pure,B=b,
                       A_saved=h-a,pure_saved=h-pure,B_v21=pure-b,B_saved=h-b,
                       A_minus_pure=a-pure,A_minus_B=a-b,cpu_A=rec["A"]["cpu"],
                       cpu_pure=rec["B"]["join_cpu"],cpu_B=rec["B"]["cpu"],
                       hits=d["hits"],native_cpu=d["native_cpu"],hashes=rec["hashes"]))
        tasks.append((row,x))
    # Independent per-puzzle receipts as well as the four aggregate receipts.
    with concurrent.futures.ProcessPoolExecutor(min(8,len(__import__("os").sched_getaffinity(0)))) as pool:
        single=dict(pool.map(row_dual,tasks))
    p.require(set(single)==set(ids),"single replay coverage")
    report=gate(rr,True)
    if save:
        for name,obj in (("paired.json",rr),("replay.json",dict(batch=receipts,single=single)),("summary.json",report)):
            p.require(not (out/name).exists(),"replay result already exists")
            p.save(out/name,obj)
    else:
        p.require(rr==json.loads((out/"paired.json").read_text()) and dict(batch=receipts,single=single)==json.loads((out/"replay.json").read_text()) and
                  report==json.loads((out/"summary.json").read_text()),"receipt/score drift")
    print(json.dumps(report,indent=2),flush=True)
    return report
