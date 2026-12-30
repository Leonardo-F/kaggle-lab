"""Three predeclared drift witnesses, same input/seed, position-level trace."""
from pathlib import Path
import argparse,csv,json
from runner import *

def raw_trace(path):
    lines=Path(path).read_text().splitlines()
    current=None; parsed=[]
    for line in lines:
        if line.startswith("@start "):current=int(line.split()[1])
        elif line.startswith(("@draw ","@params ","@append ","@rescue ")):
            parsed.append(dict(attempt=current,event=line))
    return parsed
def first_diff(a,b):
    for i,(x,y) in enumerate(zip(a,b)):
        if x!=y:return dict(index=i,a=x,b=y)
    if len(a)!=len(b):return dict(index=min(len(a),len(b)),a=a[min(len(a),len(b)):] [:1],b=b[min(len(a),len(b)):] [:1])
    return None
def compare_logs(a,b):
    x,y=raw_trace(a),raw_trace(b)
    return dict(event=first_diff(x,y),
        parameters=first_diff([v for v in x if v["event"].startswith("@params ")],[v for v in y if v["event"].startswith("@params ")]),
        append=first_diff([v for v in x if v["event"].startswith("@append ")],[v for v in y if v["event"].startswith("@append ")]),
        rescue=first_diff([v for v in x if v["event"].startswith("@rescue ")],[v for v in y if v["event"].startswith("@rescue ")]),
        rescue_arg_draws_A=sum("rescue." in v["event"] for v in x),rescue_arg_draws_B=sum("rescue." in v["event"] for v in y))

def main(args):
    out=args.out.resolve();out.mkdir(parents=True,exist_ok=False)
    root=args.builds.resolve();core=pin();puzzles=subset(args.puzzles,DIAG_IDS,out/"puzzles.csv")
    bloom=root/"plain"/"bloom"
    meta=metadata(args.puzzles,root/"right",bloom,core)
    meta.update(diagnostic_builds={b:json.loads((root/b/"build.json").read_text()) for b in ("plain","probe","right")},
                ids=DIAG_IDS,subset_sha256=sha(out/"puzzles.csv"),diagnose_sha256=sha(HERE/"diagnose.py"))
    dump(out/"metadata.json",meta)
    # Freeze all modes in advance. LL and LR distinguish the rescue order
    # conditional on left constructor order; RR and RL do the same on right.
    modes={"NN":("native","native"),"RR":("right","right"),"LR":("left","right"),"LL":("left","left"),"RL":("right","left")}
    raw=[];traces=[];full={}
    for row in puzzles:
        d=out/row["id"];d.mkdir()
        by={}
        for variant in ("plain","right"):
            by[variant]=construct(row,row,root/variant,d/(variant+".stderr"))
        for label,(a,b) in modes.items():
            env=dict(base_env(),SANTA_CONSTRUCTOR_ORDER=a,SANTA_RESCUE_ORDER=b,SANTA_ORDER_TRACE="1")
            by[label]=construct(row,row,root/"probe",d/(label+".stderr"),env)
        # Uninstrumented original, traced original, explicit right, traced right.
        def key(x):return (x["seed"],x["input_sha256"],x["native_sha256"],x["metric"]["program_sha256"])
        same=all(key(by[v])==key(by["plain"]) for v in ("right","NN","RR"))
        traces.append(dict(id=row["id"],same_plain_NN_RR_right=same,
            native_vs_right=compare_logs(d/"NN.stderr",d/"RR.stderr"),
            constructor_only=compare_logs(d/"RR.stderr",d/"LR.stderr"),
            rescue_only_right=compare_logs(d/"RR.stderr",d/"RL.stderr"),
            rescue_only_left=compare_logs(d/"LR.stderr",d/"LL.stderr")))
        for label,r in by.items():
            rec=dict(id=row["id"],mode=label,**{k:v for k,v in r.items() if k!="program"})
            raw.append(rec)
        print(row["id"],"same plain/NN/RR/right",same,"lengths",{k:v["metric"]["steps"] for k,v in by.items()},flush=True)
    dump(out/"raw.json",raw);dump(out/"first-divergence.json",traces)
    # Baseline fingerprint checks include all candidates, the proposal and selected program.
    # LL is a counterfactual, not used as a candidate in the canonical baseline.
    for label,variant,env in [
        ("plain","plain",base_env()),("right_1","right",base_env()),("right_2","right",base_env()),
        ("left_counterfactual","probe",dict(base_env(),SANTA_CONSTRUCTOR_ORDER="left",SANTA_RESCUE_ORDER="left"))]:
        rr=[]
        for row in puzzles:
            r=portfolio(row,root/variant,bloom,out/"portfolio"/label/row["id"],env)
            rr.append(r)
            print(label,row["id"],r["a"]["steps"],r["R"]["steps"],r["R"]["program_sha256"][:12],flush=True)
        full[label]=rr
        dump(out/(label+"-records.json"),rr)
        receipts=outputs(out,puzzles,rr,label)
        dump(out/(label+"-receipts.json"),receipts)
    fps={label:{r["id"]:fingerprint(r) for r in rr} for label,rr in full.items()}
    dump(out/"fingerprints.json",fps)
    stable=fps["plain"]==fps["right_1"]==fps["right_2"] and all(r["same_plain_NN_RR_right"] for r in traces)
    # Now compare frozen historical P1 and previous research A, after all runs sealed.
    sealed={p.name:sha(p) for p in sorted(out.glob("*.csv"))};dump(out/"sealed.json",sealed)
    history=ROOT/"docs/reports/v18-p1/full-metrics.csv"
    with history.open(newline="") as f:hist={r["id"]:r for r in csv.DictReader(f)}
    previous=ROOT/"docs/reports/v18-equal-length/dev/candidates.csv"
    with previous.open(newline="") as f:prev={(r["id"],r["candidate"]):r for r in csv.DictReader(f) if r["arm"]=="A"}
    comparison=[]
    for row in puzzles:
        i=row["id"];h=hist[i]
        old_r=int(h["A_steps"]);raw_hash=h["A_program_sha256"]
        if int(h["B_steps"])<old_r:old_R=int(h["B_steps"]);old_R_hash=h["B_program_sha256"]
        else:old_R=old_r;old_R_hash=raw_hash
        for label in full:
            r=fps[label][i]
            comparison.append(dict(id=i,mode=label,historical_a=old_r,historical_R=old_R,
                actual_a=r["a"]["steps"],actual_R=r["R"]["steps"],
                raw_hash_historical_match=r["a"]["program_sha256"]==raw_hash,
                R_hash_historical_match=r["R"]["program_sha256"]==old_R_hash,
                previous_candidate_matches={k:("metric" in v and (i,k) in prev and v["metric"]["program_sha256"]==prev[i,k]["program_sha256"])
                                                for k,v in r["candidates"].items()}))
    dump(out/"comparison.json",comparison)
    summary=dict(stable_cloud_baseline=stable,old_P1_exact_on_right=all(x["raw_hash_historical_match"] and x["R_hash_historical_match"] for x in comparison if x["mode"]=="right_1"),
        old_P1_exact_on_left=all(x["raw_hash_historical_match"] and x["R_hash_historical_match"] for x in comparison if x["mode"]=="left_counterfactual"),
        ids=DIAG_IDS,comparison=comparison,baseline_output_hashes={k:sealed[k] for k in sealed if k.startswith("right_")})
    dump(out/"summary.json",summary);print(json.dumps(summary,indent=2),flush=True)
if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--puzzles",required=True,type=Path);p.add_argument("--builds",required=True,type=Path);p.add_argument("--out",required=True,type=Path)
    main(p.parse_args())
