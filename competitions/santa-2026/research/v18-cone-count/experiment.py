"""Single 6-puzzle A/B; original-target cone count only. No history as input."""
from pathlib import Path
import argparse,csv,json
from runner import *

FREEZE=HERE/"freeze.json"

def arm_env(row,arm):
    return dict(base_env(),SANTA_CONE_ARM=arm,SANTA_ORIGINAL_TARGETS=" ".join(map(str,json.loads(row["targets"]))))

def identity(a,diag,build,out):
    # Same three diagnostic raw rows, not part of the new efficacy sample.
    out.mkdir()
    rows,_=load_rows(a.puzzles)
    diag_raw=json.loads((diag/"raw.json").read_text())
    prev={x["id"]:x for x in diag_raw if x["mode"]=="right"}
    result=[]
    for i in DIAG_IDS:
        r=construct(rows[i],rows[i],build,out/(i+".stderr"),arm_env(rows[i],"A"))
        expected=prev[i]
        checks={k:r[k]==expected[k] for k in ("seed","input_sha256","native_sha256","metric","native_summary")}
        result.append(dict(id=i,checks=checks,native_sha256=r["native_sha256"],metric=r["metric"],
                           evaluated=sum(c["evaluated"] for c in r["cone_trace"]),
                           switches=sum(c["switch"] for c in r["cone_trace"]),
                           cpu_seconds=r["cpu_seconds"],wall_seconds=r["wall_seconds"]))
        print("identity",i,checks,flush=True)
        if not all(checks.values()) or result[-1]["switches"]:
            dump(out/"identity.json",result);raise RuntimeError("prototype A drift")
    dump(out/"identity.json",result)

def pairs(records,totals):
    by={(r["id"],r["arm"]):r for r in records}
    result=[]
    for i in dict.fromkeys(r["id"] for r in records):
        a,b=by[i,"A"],by[i,"B"]
        sel=b["candidates"][b["winner"]];win=sel["native_summary"]["try"]
        rec=dict(id=i,stratum=a["stratum"],a_A=a["a"]["steps"],a_B=b["a"]["steps"],
                 R_A=a["R"]["steps"],R_B=b["R"]["steps"],delta=a["R"]["steps"]-b["R"]["steps"],
                 N_A=a["R"]["N"],N_B=b["R"]["N"],intermediates_A=a["R"]["intermediates"],intermediates_B=b["R"]["intermediates"],
                 excess_A=a["R"]["excess"],excess_B=b["R"]["excess"],R_hash_A=a["R"]["program_sha256"],R_hash_B=b["R"]["program_sha256"],
                 cone_hash_A=a["R"]["cone_values_sha256"],cone_hash_B=b["R"]["cone_values_sha256"],
                 winner_A=a["winner"],winner_B=b["winner"],
                 cpu_A=a["cpu_seconds"],cpu_B=b["cpu_seconds"],wall_A=a["wall_seconds"],wall_B=b["wall_seconds"],
                 B_switches=sum(c["switch"] for r in b["candidates"].values() for c in r.get("cone_trace",[])),
                 B_winning_switches=sum(c["switch"] for c in sel["cone_trace"] if c["attempt"]==win))
        assert rec["delta"]==rec["N_A"]-rec["N_B"]+rec["excess_A"]-rec["excess_B"]
        result.append(rec)
    return result

def gate(rr,totals,freeze):
    t=freeze["thresholds"]
    main=[r for r in rr if r["stratum"]!="compact"]
    sumdelta=lambda r:sum(x["delta"] for x in r)
    net=sumdelta(rr);wins=sum(r["delta"]>0 for r in rr);N=sum(r["N_A"]-r["N_B"] for r in rr)
    strata={s:sumdelta([r for r in rr if r["stratum"]==s]) for s in ("independent","bands","compact")}
    exbest=net-max(r["delta"] for r in rr)
    check=dict(net=net>=t["net_steps"],wins=wins>=t["wins"],leave_best=exbest>=t["excluding_best"],
               main=sumdelta(main)>=t["main_net"],compact=strata["compact"]>=t["compact_min"],N=N>=t["N_net"],
               cpu_cap=all(totals[x]<=freeze["arm_cpu_seconds"] for x in "AB")
                  and all(r["cpu_"+x]<=freeze["puzzle_arm_cpu_seconds"] for r in rr for x in "AB"),
               B_A_cpu=totals["B"]<=t["max_B_A_cpu_ratio"]*totals["A"])
    return dict(passed=all(check.values()),checks=check,net=net,wins=wins,
                ties=sum(r["delta"]==0 for r in rr),losses=sum(r["delta"]<0 for r in rr),
                raw_delta=sum(r["a_A"]-r["a_B"] for r in rr),by_stratum=strata,
                excluding_best=exbest,main_net=sumdelta(main),N_delta=N,
                intermediate_delta=sum(r["intermediates_A"]-r["intermediates_B"] for r in rr),
                excess_delta=sum(r["excess_A"]-r["excess_B"] for r in rr),cpu=totals,
                B_A_cpu=totals["B"]/totals["A"],switches=sum(r["B_switches"] for r in rr),
                winning_switches=sum(r["B_winning_switches"] for r in rr))

def main(a):
    freeze=json.loads(FREEZE.read_text());diag=a.diag.resolve();build=a.build.resolve();bloom=a.bloom.resolve()
    diag_summary=json.loads((diag/"summary.json").read_text())
    if not diag_summary["stable_cloud_baseline"]:raise ValueError("cloud baseline not stable")
    if json.loads((build/"build.json").read_text())["variant"]!="prototype":raise ValueError("wrong build")
    if sha(bloom)!=json.loads((diag/"metadata.json").read_text())["bloom_sha256"]:raise ValueError("Bloom binary drift")
    out=a.out.resolve();out.mkdir(parents=True,exist_ok=False);core=pin()
    rows=subset(a.puzzles,freeze["ids"],out/"puzzles.csv")
    if sha(out/"puzzles.csv")!=freeze["subset_sha256"]:raise ValueError("cohort mismatch")
    meta=metadata(a.puzzles,build,bloom,core)
    meta.update(freeze=freeze,freeze_sha256=sha(FREEZE),subset_sha256=sha(out/"puzzles.csv"),
                diag_summary_sha256=sha(diag/"summary.json"),experiment_sha256=sha(HERE/"experiment.py"))
    dump(out/"metadata.json",meta)
    # No new efficacy puzzle is processed unless identity is established.
    identity(a,diag,build,out/"identity")
    totals={"A":0.,"B":0.};records=[]
    for j,row in enumerate(rows):
        for arm in ("AB" if j%2==0 else "BA"):
            st=stamp()
            remaining=lambda:min(freeze["puzzle_arm_cpu_seconds"],freeze["arm_cpu_seconds"]-totals[arm])-(cpu()-st[0])
            try:
                if remaining()<=0:raise TimeoutError("budget exhausted")
                r=portfolio(row,build,bloom,out/"logs"/row["id"]/arm,arm_env(row,arm),remaining)
                r["arm"]=arm
                if arm=="A" and any(c["switch"] for v in r["candidates"].values() for c in v.get("cone_trace",[])):
                    raise ValueError("A changed a choice")
                with (out/"records.jsonl").open("a") as f:f.write(json.dumps(r,separators=(",",":"))+"\n")
                measured=elapsed(st);r.update(measured)
                totals[arm]+=r["cpu_seconds"];records.append(r)
                if r["cpu_seconds"]>freeze["puzzle_arm_cpu_seconds"] or totals[arm]>freeze["arm_cpu_seconds"]:
                    raise TimeoutError("CPU budget exceeded")
                print(j+1,row["id"],arm,"raw",r["a"]["steps"],"R",r["R"]["steps"],"N",r["R"]["N"],
                      "cpu",round(r["cpu_seconds"],2),"total",round(totals[arm],2),flush=True)
            except Exception as e:
                failed=elapsed(st)
                dump(out/"failure.json",dict(id=row["id"],arm=arm,reason=repr(e),completed=len(records),
                    completed_arm_cpu=totals,failed_arm_elapsed=failed))
                raise
    receipts={}
    for arm in "AB":receipts[arm]=outputs(out,rows,[r for r in records if r["arm"]==arm],arm)
    rr=pairs(records,totals);write_csv(out/"pairs.csv",rr)
    summary=gate(rr,totals,freeze);summary.update(receipts=receipts)
    dump(out/"summary.json",summary)
    print(json.dumps(summary,indent=2),flush=True)

if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--puzzles",type=Path,required=True);p.add_argument("--diag",type=Path,required=True)
    p.add_argument("--build",type=Path,required=True);p.add_argument("--bloom",type=Path,required=True)
    p.add_argument("--out",type=Path,required=True);main(p.parse_args())
