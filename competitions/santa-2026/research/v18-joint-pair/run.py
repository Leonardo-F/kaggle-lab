"""Frozen single-thread dev/check A/B. No history/public answer input."""
from pathlib import Path
import sys,argparse,json
HERE=Path(__file__).resolve().parent
PAIR_DIR=HERE
sys.path.insert(0,str(HERE.parent/"v18-cone-count"))
from runner import *
# runner has its own HERE; keep our own explicit directory.
FREEZE=PAIR_DIR/"freeze.json"
DIAG=ROOT/"docs/reports/v18-cone-count/diagnosis/raw.json"

def arm_env(row,arm):
    return dict(base_env(),SANTA_PAIR_ARM=arm,SANTA_PAIR_ORIGINALS=" ".join(map(str,json.loads(row["targets"]))))

def identity(source,build,out):
    out.mkdir()
    rows,_=load_rows(source)
    prev={r["id"]:r for r in json.loads(DIAG.read_text()) if r["mode"]=="right"}
    evidence=[]
    for i in DIAG_IDS:
        r=construct(rows[i],rows[i],build,out/(i+".stderr"),arm_env(rows[i],"A"))
        checks={k:r[k]==prev[i][k] for k in ("seed","input_sha256","native_sha256","metric","native_summary")}
        evidence.append(dict(id=i,checks=checks,seed=r["seed"],native_sha256=r["native_sha256"],metric=r["metric"],cpu=r["cpu_seconds"]))
        dump(out/"identity.json",evidence)
        print("identity",i,checks,flush=True)
        if not all(checks.values()):raise RuntimeError("A baseline identity failed")

def graph_share(row,program):
    trace=replay(row,program,trace=True)
    sources={z:(x,y) for op,x,y,z in trace}
    targets=set(json.loads(row["targets"]))
    starts=set(json.loads(row["starting_values"]))
    counts=Counter();cones={}
    for t in targets:
        todo=[t];seen=set()
        while todo:
            v=todo.pop()
            if v in seen or v not in sources:continue
            seen.add(v);todo.extend(sources[v])
        cones[t]=seen-targets-starts;counts.update(cones[t])
    return cones,sorted(v for v,c in counts.items() if c>=2)

def instrument(row,record,logdir):
    for name,c in record["candidates"].items():
        lines=(logdir/(name+".stderr")).read_text().splitlines()
        pairs=[json.loads(l[len("@pair "):]) for l in lines if l.startswith("@pair ")]
        schedules=[json.loads(l[len("@schedule "):]) for l in lines if l.startswith("@schedule ")]
        if not schedules:raise ValueError("missing native scheduler events")
        c.update(pair_events=pairs,schedule_events=schedules)
        if "program" not in c:continue
        cones,shared=graph_share(row,c["program"])
        retained=set();winning_pairs=0
        win=c["native_summary"]["try"]
        for p in pairs:
            if p["attempt"]!=win or p["failed"]:continue
            vals=set(p["shared"])&cones[p["x"]]&cones[p["y"]]
            if vals:winning_pairs+=1;retained.update(vals)
        c.update(shared=shared, retained=sorted(retained),winning_pairs=winning_pairs)
    return record

def pairs(records):
    by={(r["id"],r["arm"]):r for r in records}
    result=[];candidate_rows=[]
    for i in dict.fromkeys(r["id"] for r in records):
        a,b=by[i,"A"],by[i,"B"]
        row=dict(id=i,stratum=a["stratum"],a_A=a["a"]["steps"],a_B=b["a"]["steps"],
                 R_A=a["R"]["steps"],R_B=b["R"]["steps"],delta=a["R"]["steps"]-b["R"]["steps"])
        for arm,r in (("A",a),("B",b)):
            c=r["candidates"][r["winner"]]
            row.update({f"{k}_{arm}":v for k,v in dict(N=r["R"]["N"],winner=r["winner"],
                program_sha256=r["R"]["program_sha256"],shared=len(c["shared"]),shared_sha256=digest(c["shared"]),
                retained=len(c["retained"]),retained_sha256=digest(c["retained"]),winning_pairs=c["winning_pairs"],
                pair_blocks=sum(not p["failed"] for cand in r["candidates"].values() for p in cand["pair_events"]),
                pair_alt_switches=sum(not p["failed"] and p["chosen_union"]<p["base_union"] for cand in r["candidates"].values() for p in cand["pair_events"]),
                native_attempts=sum(len(cand["schedule_events"]) for cand in r["candidates"].values()),
                native_rejected=sum(not p["legal"] for cand in r["candidates"].values() for p in cand["schedule_events"]),
                python_rejected=sum("error" in cand for cand in r["candidates"].values()),
                cpu=r["cpu_seconds"],wall=r["wall_seconds"]).items()})
            for name,cand in r["candidates"].items():
                events=cand["pair_events"]
                cand_row=dict(id=i,arm=arm,candidate=name,chosen=(name==r["winner"]),
                      cpu=cand.get("cpu_seconds",""),seed=cand.get("seed",v18.child_seed(i,v18.RAW_CONFIG[r["stratum"]]["seed"])),
                      steps=cand.get("metric",{}).get("steps",""),native_sha256=cand.get("native_sha256",""),
                      program_sha256=cand.get("metric",{}).get("program_sha256",""),native_rejected=sum(not p["legal"] for p in cand["schedule_events"]),
                      native_attempts=len(cand["schedule_events"]),python_rejected="error" in cand,
                      pair_blocks=sum(not p["failed"] for p in events),pair_failed=sum(p["failed"] for p in events),
                      alt_switches=sum(not p["failed"] and p["chosen_union"]<p["base_union"] for p in events),
                      shared=len(cand.get("shared",[])),shared_sha256=digest(cand.get("shared",[])),
                      retained=len(cand.get("retained",[])),retained_sha256=digest(cand.get("retained",[])))
                candidate_rows.append(cand_row)
        result.append(row)
    return result,candidate_rows

def gate(rows,totals,f):
    t=f["thresholds"];net=sum(r["delta"] for r in rows)
    wins=sum(r["delta"]>0 for r in rows)
    exbest=net-max(r["delta"] for r in rows)
    strata={s:sum(r["delta"] for r in rows if r["stratum"]==s) for s in ("independent","bands","compact")}
    retained_wins=sum(r["delta"]>0 and r["retained_B"]>0 for r in rows)
    checks=dict(net=net>=t["net_steps"],wins=wins>=t["wins"],leave_best=exbest>=t["excluding_best"],
       main=strata["independent"]+strata["bands"]>=t["main_net"],compact=strata["compact"]>=t["compact_min"],
       cpu_cap=all(totals[x]<=f["arm_cpu_seconds"] for x in "AB") and all(r["cpu_"+x]<=f["puzzle_arm_cpu_seconds"] for r in rows for x in "AB"),
       B_A_cpu=totals["B"]<=t["max_B_A_cpu_ratio"]*totals["A"],retained_wins=retained_wins>=t["winning_puzzles_with_retained_pair_share"])
    return dict(passed=all(checks.values()),checks=checks,net=net,wins=wins,ties=sum(r["delta"]==0 for r in rows),losses=sum(r["delta"]<0 for r in rows),
       excluding_best=exbest,by_stratum=strata,retained_wins=retained_wins,raw_delta=sum(r["a_A"]-r["a_B"] for r in rows),
       R_A=sum(r["R_A"] for r in rows),R_B=sum(r["R_B"] for r in rows),shared_A=sum(r["shared_A"] for r in rows),shared_B=sum(r["shared_B"] for r in rows),
       retained_B=sum(r["retained_B"] for r in rows),cpu=totals,B_A_cpu=totals["B"]/totals["A"])

def main(a):
    f=json.loads(FREEZE.read_text());build=a.build.resolve();bloom=a.bloom.resolve();out=a.out.resolve()
    if json.loads((build/"build.json").read_text())["variant"]!="joint-pair":raise ValueError("wrong build")
    # Verify actual binaries, and prior Bloom fingerprint.
    bm=json.loads((build/"build.json").read_text())
    if any(sha(build/k)!=v for k,v in bm["binaries"].items()):raise ValueError("binary drift")
    expected=json.loads((DIAG.parent/"metadata.json").read_text())
    if sha(bloom)!=expected["bloom_sha256"]:raise ValueError("Bloom binary drift")
    sig={p.name:sha(p) for p in sorted(PAIR_DIR.iterdir()) if p.suffix in (".py",".hpp",".cpp",".json")}
    meta=metadata(a.puzzles,build,bloom,pin())
    meta.update(freeze_sha256=sha(FREEZE),implementation=sig)
    if a.phase=="check":
        if not a.dev:raise ValueError("check requires sealed dev")
        previous=json.loads((a.dev/"summary.json").read_text());old=json.loads((a.dev/"metadata.json").read_text())
        if not previous["passed"] or meta["implementation"]!=old["implementation"] or meta["build"]["binaries"]!=old["build"]["binaries"] or meta["freeze_sha256"]!=old["freeze_sha256"]:
            raise ValueError("dev gate or identity failed")
    out.mkdir(parents=True,exist_ok=False)
    sample=f["samples"][a.phase];rows=subset(a.puzzles,[s["id"] for s in sample["rows"]],out/"puzzles.csv")
    if sha(out/"puzzles.csv")!=sample["subset_sha256"]:raise ValueError("cohort mismatch")
    meta.update(phase=a.phase,subset_sha256=sample["subset_sha256"],freeze=f);dump(out/"metadata.json",meta)
    if a.phase=="dev":identity(a.puzzles,build,out/"identity")
    totals={x:0. for x in "AB"};records=[]
    for j,row in enumerate(rows):
        for arm in ("AB" if j%2==0 else "BA"):
            st=stamp()
            remaining=lambda:min(f["puzzle_arm_cpu_seconds"],f["arm_cpu_seconds"]-totals[arm])-(cpu()-st[0])
            try:
                log=out/"logs"/row["id"]/arm
                r=portfolio(row,build,bloom,log,arm_env(row,arm),remaining)
                r["arm"]=arm;instrument(row,r,log)
                if arm=="A" and any(c["pair_events"] for c in r["candidates"].values()):raise ValueError("A paired")
                r.update(elapsed(st));totals[arm]+=r["cpu_seconds"]
                with (out/"records.jsonl").open("a") as fp:fp.write(json.dumps(r,separators=(",",":"))+"\n")
                records.append(r)
                if r["cpu_seconds"]>f["puzzle_arm_cpu_seconds"] or totals[arm]>f["arm_cpu_seconds"]:raise TimeoutError("CPU cap")
                c=r["candidates"][r["winner"]]
                print(j+1,row["id"],arm,"raw",r["a"]["steps"],"R",r["R"]["steps"],"shared",len(c["shared"]),"retained",len(c["retained"]),"cpu",round(r["cpu_seconds"],2),"total",round(totals[arm],2),flush=True)
            except Exception as e:
                dump(out/"failure.json",dict(id=row["id"],arm=arm,reason=repr(e),completed=len(records),completed_arm_cpu=totals,failed_arm_elapsed=elapsed(st)))
                raise
    receipts={arm:outputs(out,rows,[r for r in records if r["arm"]==arm],arm) for arm in "AB"}
    rr,cs=pairs(records);write_csv(out/"pairs.csv",rr);write_csv(out/"candidates.csv",cs)
    summary=gate(rr,totals,f);summary.update(receipts=receipts)
    dump(out/"summary.json",summary)
    dump(out/"sealed.json",{str(p.relative_to(out)):sha(p) for p in sorted(out.rglob("*")) if p.is_file() and p.name!="puzzles.csv"})
    print(json.dumps(summary,indent=2),flush=True)
if __name__=="__main__":
    a=argparse.ArgumentParser();a.add_argument("--puzzles",type=Path,required=True);a.add_argument("--build",type=Path,required=True);a.add_argument("--bloom",type=Path,required=True)
    a.add_argument("--phase",choices=["dev","check"],required=True);a.add_argument("--out",type=Path,required=True);a.add_argument("--dev",type=Path)
    main(a.parse_args())
