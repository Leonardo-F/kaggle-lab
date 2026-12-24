"""Frozen single-run A/B executor. No historical input during generation."""
import argparse
import csv
import hashlib
import json
import math
import os
from pathlib import Path
import platform
import resource
import subprocess
import sys
import time
from collections import Counter

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1]
sys.path.insert(0,str(ROOT/"src"))
from algorithms import raw_v18 as v18
from algorithms.common import unpack,replay,arithmetic
from algorithms.cone_graph import schedule,reachable
from algorithms.construct import parse_graph,synthesis_data
from instrument import sha

DATA_SHA="b0c70d849eca078a0e1cf9a4f7b47fd40b7435663f6f84de6725f84724500428"
COHORTS={
 "dev":("0312 0279 0155 0970 0946 0075 0146 0728 0681 0088 0494 0375 0917 0403 0293 0819 0683 0027 0975 0705 0073 0420 0228 0741",
        "3553d47dd2862857c6d151f8fd5831ca6d02bfb8c43b2b91b5dca0576a068377"),
 "holdout":("0719 0249 0444 0690 0664 0780 0636 0682 0223 0870 0374 0265 0476 0263 0944 0334 0528 0371 0512 0619 0309 0202 0032 0089",
            "aed7eda753b9c3272f92858e5e2bb76411e0189a9600cbb3bb969aa5653efd37"),
}
def dump(path,obj):
    path.write_text(json.dumps(obj,indent=2,ensure_ascii=False)+"\n")
def cpu():
    u=resource.getrusage(resource.RUSAGE_CHILDREN)
    return time.process_time()+u.ru_utime+u.ru_stime
def stamp():
    return cpu(),time.monotonic()
def elapsed(t):
    return dict(cpu_seconds=cpu()-t[0],wall_seconds=time.monotonic()-t[1])
def digest(x): return v18.digest(x)

def metric(row,g):
    """Verify unique arithmetic topological graph; measure original-target cone."""
    q=unpack(row); starts,targets,limit,regs=q
    seen=set(starts)
    for v,(op,a,b) in g.items():
        if v in seen or a not in seen or b not in seen or not 1<=v<=limit or arithmetic(op,a,b)!=v:
            raise ValueError("invalid unique-value graph")
        seen.add(v)
    if not set(targets)<=seen: raise ValueError("missing original target")
    topo=reachable(q,g)
    if topo is None: raise ValueError("invalid dependency graph")
    # Minimum distance to any original target, with users restricted to its cone.
    dist={v:0 for v in targets}; uses=Counter()
    for v in reversed(topo):
        for u in set(g[v][1:]):
            uses[u]+=1
            dist[u]=min(dist.get(u,10**9),dist[v]+1)
    U={v for v in topo if v not in targets and uses[v]==1 and dist[v]>=3}
    # Liveness on full graph order (including non-original related nodes).
    full_uses=Counter(u for op,a,b in g.values() for u in {a,b})
    live=sum(full_uses[v]>0 for v in set(starts)); peak=live
    for v,(op,a,b) in g.items():
        peak=max(peak,live)
        for u in {a,b}:
            full_uses[u]-=1
            live-=full_uses[u]==0
        peak=max(peak,live+1)
        live+=full_uses[v]>0
    return {"N":len(topo),"D":len(U),"U":sorted(U),"V":sorted(g),"peak":peak,
            "irrelevant":len(g)-len(topo),"duplicate":0,"recompute":0,
            "graph_sha256":digest([[v,*g[v]] for v in g])}
def program_metric(row,program):
    q=unpack(row); regs=list(q[0])+[None]*(q[3]-len(q[0])); g={}
    for op,a,b,d in program:
        x,y=regs[a],regs[b]
        v=arithmetic(op,x,y)
        if v in g or v in q[0]: raise ValueError("program repeated value")
        regs[d]=v;g[v]=(op,x,y)
    result=metric(row,g)
    result.update(steps=len(program),program_sha256=digest(program))
    return result

def graph_from_list(data):
    g={v:(op,a,b) for v,op,a,b in data}
    if len(g)!=len(data): raise ValueError("duplicate graph output")
    return g

def run_native(cmd,data,env,timeout,remaining,log):
    if remaining()<=0: raise TimeoutError("CPU budget exhausted")
    # Kernel hard CPU limit, measured aggregate checked after each call as well.
    cap=max(1,math.ceil(remaining()))
    def limit(): resource.setrlimit(resource.RLIMIT_CPU,(cap,cap))
    try:
        p=subprocess.run(cmd,input=data,text=True,capture_output=True,timeout=timeout,
                         env=env,preexec_fn=limit)
    except subprocess.TimeoutExpired as e:
        log.write_text(str(e)+"\n"+str(e.stderr))
        raise
    log.write_text(p.stderr)
    if p.returncode: raise RuntimeError(f"native exit {p.returncode}: {log.name}")
    if remaining()<0: raise TimeoutError("aggregate CPU cap exceeded")
    return p

def construct(row,context,config,arm,build,remaining,log_dir,name):
    t=stamp()
    seed=v18.child_seed(row["id"],config["seed"])
    cmd=[str(build/config["tool"]),str(seed),context["registers"],*config["params"]]
    env=dict(os.environ,SANTA_ORIGINAL_TARGETS=" ".join(map(str,json.loads(row["targets"]))),
             SANTA_EQUAL_ARM=arm)
    p=run_native(cmd,synthesis_data(context,{}),env,v18.CONSTRUCTOR_TIMEOUT,remaining,log_dir/(name+".stderr"))
    attempts=[]; choices=[]; native_summary=None
    for line in p.stderr.splitlines():
        if line.startswith("@attempt "): attempts.append(json.loads(line[9:]))
        elif line.startswith("@choice "): choices.append(json.loads(line[8:]))
        elif line.startswith("{"): native_summary=json.loads(line)
    if native_summary is None or not attempts: raise ValueError("missing attempt trace")
    details=[]
    for a in attempts:
        before=graph_from_list(a.pop("before"))
        # Need cover all augmented targets, not only the original ones.
        metric(context,before)
        a.update(before_metric=metric(row,before))
        if a["native_ok"]:
            after=graph_from_list(a.pop("after"))
            metric(context,after)
            a.update(after_metric=metric(row,after))
            if set(before)!=set(after): raise ValueError("rescue changed value set")
            # Audit-only schedule of each successful native attempt. The native
            # winner / candidate choice below is untouched by this observation.
            prog=schedule(unpack(context),after,{v:i for i,v in enumerate(after)})
            a["python_ok"]=prog is not None
            if prog is not None:
                replay(context,prog)
                a["program_metric"]=program_metric(row,prog)
            else: a["failure"]="Python audit scheduling rejected"
        else:
            a.pop("after")
            a["failure"]="native rescue rejected"
            a["python_ok"]=None
        own=[c for c in choices if c["attempt"]==a["attempt"]]
        a.update(choices=len(own),opportunities=sum(c["eligible_alternatives"]>0 for c in own),
                 would_switch=sum(c["D_best"]<c["D_old"] for c in own),
                 switches=sum(c["switched"] for c in own),
                 total_added=sum(c["added"] for c in own))
        details.append(a)
    g=parse_graph(p.stdout)
    metric(context,g)
    winner=int(native_summary["try"])
    if winner<0:
        winner=next((a["attempt"] for a in details if a["fallback"] and a["native_ok"]),-1)
    record=dict(name=name,seed=seed,command=cmd,hubs=sorted(set(json.loads(context["targets"]))-set(json.loads(row["targets"]))),
                native_summary=native_summary,attempts=details,choices=choices,
                graph_metric=metric(row,g),selected_attempt=winner,
                fallback=any(a["fallback"] for a in details))
    prog=schedule(unpack(context),g,{v:i for i,v in enumerate(g)})
    if prog is None:
        record.update(status="schedule_rejected",**elapsed(t))
        return None,record
    replay(context,prog);replay(row,prog)
    record.update(status="success",program_metric=program_metric(row,prog),**elapsed(t))
    return prog,record

def solve(row,arm,build,remaining,log_dir):
    config=v18.RAW_CONFIG[v18.stratum(row)]
    log_dir.mkdir(parents=True)
    t=stamp()
    programs,records={},[]
    p,r=construct(row,row,config,arm,build,remaining,log_dir,"raw")
    records.append(r)
    if p is None: raise ValueError("raw scheduling failed")
    programs["raw"]=p
    # Identical production Bloom input and ranking; failure is fatal rather than silent.
    t_bloom=stamp()
    bloom=run_native([str(build/"bloom"),*v18.BLOOM_ARGS],
                     v18.puzzle_data(row),os.environ,v18.BLOOM_TIMEOUT,remaining,log_dir/"bloom.stderr")
    ranked=[]
    for line in bloom.stderr.splitlines():
        if line.startswith(" candidates "):ranked=[int(x) for x in line.split()[2:]]
    known,one_step=v18._seed_has(row); has=known|one_step
    starts=set(json.loads(row["starting_values"]));targets=set(json.loads(row["targets"]));limit=int(row["value_limit"])
    hubs=[]
    for hub in ranked:
        if hub in hubs or not 0<hub<=limit or hub in starts or hub in targets:continue
        if 2<=len(v18._hub_targets(row,hub,known,has))<=3:hubs.append(hub)
        if len(hubs)==2:break
    bloom_record=dict(ranked=ranked,usable=hubs,**elapsed(t_bloom))
    for name,amount in (("hub1",1),("hub12",2)):
        if len(hubs)<amount:continue
        context=dict(row,targets=json.dumps(sorted(targets|set(hubs[:amount]))))
        p,r=construct(row,context,config,arm,build,remaining,log_dir,name)
        records.append(r)
        if p is not None:programs[name]=p
    selected=min(programs,key=lambda name:len(programs[name]))
    final=next(r for r in records if r["name"]==selected)
    failed_N=[a["before_metric"]["N"] for r in records for a in r["attempts"]
              if not a["native_ok"] or a["python_ok"] is False]
    failed_N.extend(r["graph_metric"]["N"] for r in records if r["status"]=="schedule_rejected")
    G=max(0,len(programs[selected])-min(failed_N)) if failed_N else 0
    switches=sum(a["switches"] for a in final["attempts"] if a["attempt"]==final["selected_attempt"])
    # Full lineage is logged even when the selected candidate is a fallback.
    return dict(id=row["id"],arm=arm,stratum=v18.stratum(row),config=config,
        bloom=bloom_record,candidates=records,selected=selected,a=len(programs["raw"]),R=len(programs[selected]),
        g=len(programs["raw"])-len(programs[selected]),metrics=final["program_metric"],
        G=G,selected_switches=switches,programs={"raw":programs["raw"],"R":programs[selected]},**elapsed(t))

def csv_write(path,rows,fields=None):
    with path.open("w",newline="",encoding="utf-8") as f:
        w=csv.DictWriter(f,fieldnames=fields or list(rows[0]))
        w.writeheader();w.writerows(rows)
def write_subset(source,batch,path):
    if sha(source)!=DATA_SHA:raise ValueError("not official frozen puzzles.csv")
    with source.open(newline="",encoding="utf-8") as f:
        rd=csv.DictReader(f);fields=rd.fieldnames;rows={r["id"]:r for r in rd}
    assert len(rows)==1000
    ids,expected=COHORTS[batch]; selected=[rows["scored_"+x] for x in ids.split()]
    assert [v18.stratum(x) for x in selected]==["independent"]*8+["bands"]*8+["compact"]*8
    csv_write(path,selected,fields)
    assert sha(path)==expected
    return selected

def replay_all(out,records):
    receipts={}
    for arm in "AB":
        for kind in ("raw","R"):
            csvpath=out/f"{arm}-{kind}.csv"
            csv_write(csvpath,[dict(id=x["id"],program=json.dumps(x["programs"][kind],separators=(",",":")))
                               for x in records if x["arm"]==arm])
            py=Path(str(csvpath)+".python.json");js=Path(str(csvpath)+".bigint.json")
            subprocess.run([sys.executable,str(ROOT/"src/verify.py"),str(out/"puzzles.csv"),str(csvpath),"--report",str(py)],check=True,stdout=subprocess.DEVNULL)
            with js.open("w") as f:
                subprocess.run(["node",str(ROOT/"research/joint-search/replay.cjs"),str(out/"puzzles.csv"),str(csvpath)],stdout=f,check=True)
            a,b=json.loads(py.read_text()),json.loads(js.read_text())
            assert a["validated"]==a["puzzles"]==24 and all(b[k]==v for k,v in a.items())
            assert b["simulator_sha256"]==sha(ROOT/"src/simulator.html")
            receipts[f"{arm}-{kind}"]=b
    return receipts

def pair(records):
    by={(r["id"],r["arm"]):r for r in records}
    result=[]
    for identifier in dict.fromkeys(r["id"] for r in records):
        A,B=by[identifier,"A"],by[identifier,"B"]; ma,mb=A["metrics"],B["metrics"]
        X=len(set(ma["U"])-set(mb["V"]))-len(set(mb["U"])-set(ma["V"]))
        delta=A["R"]-B["R"]
        assert delta==A["a"]-B["a"]+B["g"]-A["g"]
        N=ma["N"]-mb["N"]; overhead=(A["R"]-ma["N"])-(B["R"]-mb["N"])
        assert delta==N+overhead
        r=dict(id=identifier,stratum=A["stratum"],a_A=A["a"],a_B=B["a"],R_A=A["R"],R_B=B["R"],
               g_A=A["g"],g_B=B["g"],delta=delta,D_A=ma["D"],D_B=mb["D"],X=X,N_A=ma["N"],N_B=mb["N"],
               overhead_delta=overhead,peak_A=ma["peak"],peak_B=mb["peak"],G_A=A["G"],G_B=B["G"],
               switches_B=B["selected_switches"],cpu_A=A["cpu_seconds"],cpu_B=B["cpu_seconds"],
               wall_A=A["wall_seconds"],wall_B=B["wall_seconds"],select_A=A["selected"],select_B=B["selected"],
               hash_A=ma["program_sha256"],hash_B=mb["program_sha256"],
               fallback_A=any(c["fallback"] for c in A["candidates"]),fallback_B=any(c["fallback"] for c in B["candidates"]))
        result.append(r)
    return result

def baseline_check(out,rows):
    # Called only after all generated outputs / receipts are sealed.
    p=ROOT/"docs/reports/v18-p1/full-metrics.csv"
    with p.open(newline="") as f:history={r["id"]:r for r in csv.DictReader(f)}
    diffs=[]
    for r in rows:
        h=history[r["id"]]; old_a=int(h["A_steps"]); old_R=min(old_a,int(h["B_steps"]))
        if (r["a_A"],r["R_A"]) != (old_a,old_R):
            diffs.append({"id":r["id"],"historical_a":old_a,"actual_a":r["a_A"],"historical_R":old_R,"actual_R":r["R_A"]})
    dump(out/"baseline.json",{"source":str(p.relative_to(ROOT)),"sha256":sha(p),"drift":diffs})
    return diffs

def gate(rows,totals,drift):
    main=[r for r in rows if r["stratum"]!="compact"]
    S=lambda rr,k:sum(r[k] for r in rr)
    net=S(rows,"delta")
    strata={s:S([r for r in rows if r["stratum"]==s],"delta") for s in ("independent","bands","compact")}
    mechanisms=sum(r["switches_B"]>0 and r["X"]>0 and r["delta"]>0 for r in main)
    checks={
        "baseline_no_drift":not drift,
        "cpu_cap":all(totals[a]<=300 for a in "AB") and all(r["cpu_"+a]<=30 for r in rows for a in "AB"),
        "B_cpu_ratio":totals["B"]<=1.1*totals["A"],
        "net_16":net>=16,"wins_6":sum(r["delta"]>0 for r in rows)>=6,
        "excluding_best_8":net-max(r["delta"] for r in rows)>=8,
        "main_12":S(main,"delta")>=12,"independent_positive":strata["independent"]>0,
        "bands_positive":strata["bands"]>0,"compact_at_least_minus2":strata["compact"]>=-2,
        "raw_nonnegative":S(rows,"a_A")>=S(rows,"a_B"),
        "main_D_positive":S(main,"D_A")>S(main,"D_B"),"main_X_positive":S(main,"X")>0,
        "main_N_positive":S(main,"N_A")>S(main,"N_B"),"main_4_mechanism":mechanisms>=4,
    }
    flags={a:sum(r["G_"+a]>0 for r in main)>=4 and S(main,"G_"+a)>=12 for a in "AB"}
    return dict(passed=all(checks.values()),checks=checks,net=net,by_stratum=strata,
                wins=sum(r["delta"]>0 for r in rows),ties=sum(r["delta"]==0 for r in rows),losses=sum(r["delta"]<0 for r in rows),
                excluding_best=net-max(r["delta"] for r in rows),raw_net=S(rows,"a_A")-S(rows,"a_B"),
                main_D_delta=S(main,"D_A")-S(main,"D_B"),main_X=S(main,"X"),main_N_delta=S(main,"N_A")-S(main,"N_B"),
                mechanisms=mechanisms,main_G={a:S(main,"G_"+a) for a in "AB"},scheduling_unresolved=flags,
                cpu=totals,cpu_ratio=totals["B"]/totals["A"],net_per_100_B_cpu=100*net/totals["B"])

def main(args):
    out=args.out.resolve();build=args.build.resolve()
    out.mkdir(parents=True,exist_ok=False)
    if args.batch=="holdout":
        dev=args.dev.resolve()
        assert json.loads((dev/"summary.json").read_text())["passed"],"development failed"
        assert json.loads((dev/"metadata.json").read_text())["implementation"]==implementation(build),"implementation drift"
    rows=write_subset(args.puzzles,args.batch,out/"puzzles.csv")
    core=min(os.sched_getaffinity(0));os.sched_setaffinity(0,{core})
    for name in ("OMP_NUM_THREADS","OPENBLAS_NUM_THREADS","MKL_NUM_THREADS","NUMEXPR_NUM_THREADS"):os.environ[name]="1"
    meta=dict(batch=args.batch,source_sha256=sha(args.puzzles),subset_sha256=sha(out/"puzzles.csv"),
        implementation=implementation(build),commit=subprocess.check_output(["git","rev-parse","HEAD"],cwd=ROOT,text=True).strip(),
        platform=platform.platform(),python=sys.version,core=core,threads=1,cpu_cap=300,puzzle_cap=30,
        argv=sys.argv,seed_config=v18.RAW_CONFIG,bloom_args=v18.BLOOM_ARGS,
        build=json.loads((build/"build.json").read_text()))
    dump(out/"metadata.json",meta)
    totals={"A":0.,"B":0.};records=[]
    try:
        for i,row in enumerate(rows):
            for arm in ("AB" if i%2==0 else "BA"):
                start=stamp()
                remaining=lambda:min(30,300-totals[arm])-(cpu()-start[0])
                r=solve(row,arm,build,remaining,out/"logs"/row["id"]/arm)
                # Include writing full records in parent CPU measurements.
                with (out/"records.jsonl").open("a") as f:f.write(json.dumps(r,separators=(",",":"))+"\n")
                measured=elapsed(start)
                r.update(measured);totals[arm]+=r["cpu_seconds"];records.append(r)
                if r["cpu_seconds"]>30 or totals[arm]>300:raise TimeoutError("CPU cap exceeded")
                print(f"{i+1:02d}/24 {row['id']} {arm} raw={r['a']} R={r['R']} CPU={r['cpu_seconds']:.2f} total={totals[arm]:.2f}",flush=True)
        receipts=replay_all(out,records)
        paired=pair(records);csv_write(out/"pairs.csv",paired)
        dump(out/"sealed.json",{"outputs":{p.name:sha(p) for p in out.glob("*.csv")},
                                "receipts":receipts,"records_sha256":sha(out/"records.jsonl")})
        diffs=baseline_check(out,paired)
        summary=gate(paired,totals,diffs)
        summary.update(receipts=receipts,baseline_drift_count=len(diffs))
        dump(out/"summary.json",summary)
        print(json.dumps(summary,indent=2),flush=True)
    except Exception as e:
        dump(out/"failure.json",dict(reason=repr(e),complete_arms=len(records),cpu=totals))
        raise

def implementation(build):
    return {"research":{p.name:sha(p) for p in (HERE/"run.py",HERE/"instrument.py",HERE/"trace.hpp")},
            "bins":{t:sha(build/t) for t in ("refine","bands","ladder","bloom")},
            "build":sha(build/"build.json")}

if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--puzzles",type=Path,required=True)
    p.add_argument("--build",type=Path,required=True)
    p.add_argument("--batch",choices=COHORTS,required=True)
    p.add_argument("--out",type=Path,required=True)
    p.add_argument("--dev",type=Path)
    main(p.parse_args())
