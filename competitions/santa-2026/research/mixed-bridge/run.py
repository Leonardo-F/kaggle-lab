"""Single frozen hybrid A/B. Old archive is fixed, never overwritten."""
from profile import *
import concurrent.futures,os,time,math,resource,subprocess,platform
from algorithms.cone_graph import graph,schedule
from algorithms.construct import synthesis_data,parse_graph
FROZEN=HERE/"freeze.json"

def dump(p,x):Path(p).write_text(json.dumps(x,indent=2)+"\n")
def cpu():
    u=resource.getrusage(resource.RUSAGE_CHILDREN)
    return time.process_time()+u.ru_utime+u.ru_stime
def native(cmd,log,cap,**kwargs):
    if cap<=0:raise TimeoutError("CPU cap")
    def limit():
        sec=max(1,math.ceil(cap));resource.setrlimit(resource.RLIMIT_CPU,(sec,sec))
    env={**os.environ,"OMP_NUM_THREADS":"1","OPENBLAS_NUM_THREADS":"1","MKL_NUM_THREADS":"1"}
    p=subprocess.run(cmd,capture_output=True,text=True,timeout=180,env=env,preexec_fn=limit,**kwargs)
    Path(log).write_text(p.stderr)
    if p.returncode:raise RuntimeError(f"native exit {p.returncode} {log}")
    return p

def program_file(path,pid,program):
    write(path,[dict(id=pid,program=json.dumps(program,separators=(",",":")))])

def value_set(row,p):return {z for op,a,b,z in replay(row,p,trace=True)}-set(json.loads(row["starting_values"]))

def trial(row,base,prof,arm,tools,out,f):
    pid=row["id"];out.mkdir(parents=True);st=cpu();wall=time.monotonic()
    remaining=lambda: f["arm_hard_cpu_seconds"]-(cpu()-st)
    best=base;bridge=dict(cpu_seconds=0.,saved=0,python_rejected=False,ran=False)
    if arm=="B":
        before=cpu();q=unpack(row);g,_=graph(q,base)
        x=native([str(tools/"bridge"),row["registers"],str(f["bridge_cpu_seconds"]),str(f["seed"])],
                 out/"bridge.stderr",remaining(),input=synthesis_data(row,g))
        (out/"bridge.native").write_text(x.stdout)
        bridge.update(json.loads(x.stderr));bridge["ran"]=True
        if bridge["pairs"]!=int(prof["disjoint_target_pairs"]):raise ValueError("profile native disagreement")
        h=parse_graph(x.stdout)
        if len(h)<len(base):
            program=schedule(q,h,{v:i for i,v in enumerate(h)})
            if program is None:bridge["python_rejected"]=True
            else:
                replay(row,program)
                if len(program)>=len(base):raise ValueError("bridge did not preserve gain")
                best=program
        bridge["cpu_seconds"]=cpu()-before;bridge["saved"]=len(base)-len(best)
        oldv,newv=value_set(row,base),value_set(row,best)
        bridge["actual_removed"]=sorted(oldv-newv);bridge["actual_added"]=sorted(newv-oldv)
        if bridge["saved"]!=len(oldv-newv)-len(newv-oldv):raise ValueError("bridge score decomposition")
    bridge_prog=best
    program_file(out/"input.csv",pid,best)
    write(out/"puzzles.csv",[row])
    # Equal overall time target. V21's own process CPU timer excludes its
    # initialization; the 12s external budget is checked on measured total.
    requested=max(0.05,f["arm_search_cpu_seconds"]-(cpu()-st))
    cmd=[str(tools/"v21"),"--puzzles",str(out/"puzzles.csv"),"--in-csv",str(out/"input.csv"),
         "--out-csv",str(out/"v21.csv"),"--time",str(requested),"--seed",str(f["seed"]),
         "--threads","1","--multi-temp","--cpu"]
    before=cpu();native(cmd,out/"v21.stderr",remaining())
    used=cpu()-before
    produced=rows(out/"v21.csv")
    if set(produced)!={pid}:raise ValueError("V21 ID mismatch")
    candidate=json.loads(produced[pid]["program"]);replay(row,candidate)
    if len(candidate)<len(best):best=candidate
    replay(row,best);elapsed=cpu()-st
    if elapsed>f["arm_hard_cpu_seconds"]:raise TimeoutError(f"measured CPU exceeded {elapsed}")
    oldv,newv=value_set(row,base),value_set(row,best)
    telemetry=(out/"v21.stderr").read_text()
    result=dict(id=pid,arm=arm,stratum=prof["stratum"],baseline=len(base),steps=len(best),
                saved=len(base)-len(best),bridge=bridge,bridge_steps=len(bridge_prog),v21_saved=len(bridge_prog)-len(best),
                v21_seconds=used,v21_requested=requested,cpu_seconds=elapsed,wall_seconds=time.monotonic()-wall,
                seed=f["seed"],base_program_sha256=digest(base),bridge_program_sha256=digest(bridge_prog),
                program_sha256=digest(best),final_removed=sorted(oldv-newv),final_added=sorted(newv-oldv),
                v21_telemetry=[l.strip() for l in telemetry.splitlines() if pid in l or "SUMMARY]" in l],
                program=best,bridge_program=bridge_prog)
    dump(out/"result.json",result);return result

def task(args):
    row,base,prof,tools,out,f,j,arms=args
    rs=[]
    for arm in arms:
        try:rs.append(trial(row,base,prof,arm,tools,out/row["id"]/arm,f))
        except Exception as e:
            path=out/row["id"]/arm
            path.mkdir(parents=True,exist_ok=True)
            dump(path/"failure.json",dict(id=row["id"],arm=arm,error=repr(e)))
            return dict(id=row["id"],failure=repr(e),records=rs)
    return dict(id=row["id"],records=rs)

def replay_output(out,label,qs,records,kind="program"):
    p=out/(label+".csv")
    write(p,[dict(id=x["id"],program=json.dumps(x[kind],separators=(",",":"))) for x in records])
    py=out/(label+".python.json");js=out/(label+".bigint.json")
    subprocess.run([sys.executable,str(ROOT/"src/verify.py"),str(qs),str(p),"--report",str(py)],check=True,stdout=subprocess.DEVNULL)
    with js.open("w") as f:
        subprocess.run(["node",str(ROOT/"research/joint-search/replay.cjs"),str(qs),str(p)],check=True,stdout=f)
    a,b=json.loads(py.read_text()),json.loads(js.read_text())
    if a["validated"]!=len(records) or any(b[k]!=v for k,v in a.items()):raise ValueError("dual replay")
    return b

def paired_rows(records,prof):
    by={(r["id"],r["arm"]):r for r in records};rr=[]
    for i in dict.fromkeys(r["id"] for r in records):
        a,b=by[i,"A"],by[i,"B"];log=b["bridge"]
        rr.append(dict(id=i,stratum=prof[i]["stratum"],historical_saved=prof[i]["historical_saved"],
            private_roots=prof[i]["private_roots"],disjoint_target_pairs=prof[i]["disjoint_target_pairs"],
            H=a["baseline"],A=a["steps"],B=b["steps"],A_saved=a["saved"],B_saved=b["saved"],A_minus_B=a["steps"]-b["steps"],
            bridge_saved=log["saved"],B_v21_saved=b["v21_saved"],cpu_A=a["cpu_seconds"],cpu_B=b["cpu_seconds"],
            bridge_cpu=log["cpu_seconds"],v21_cpu_A=a["v21_seconds"],v21_cpu_B=b["v21_seconds"],
            pairs_visited=log["visited"],hubs=log["hubs"],direct_skip=log["direct_skip"],two_hop=log["two_hop"],
            smaller=log["smaller"],scheduled=log["scheduled"],rejected=log["rejected"],python_rejected=log["python_rejected"],
            exhausted=log["exhausted"],B_bridge_removed=len(log["actual_removed"]),B_bridge_added=len(log["actual_added"]),
            seed=a["seed"],base_hash=a["base_program_sha256"],A_hash=a["program_sha256"],B_hash=b["program_sha256"],
            bridge_hash=b["bridge_program_sha256"],A_telemetry=";".join(a["v21_telemetry"]),B_telemetry=";".join(b["v21_telemetry"])))
    return rr

def gate(rr,f):
    t=f["thresholds"];a=sum(x["A_saved"] for x in rr);b=sum(x["B_saved"] for x in rr)
    d=b-a
    aw=sum(x["cpu_A"] for x in rr);bw=sum(x["cpu_B"] for x in rr)
    ex=d-max(x["A_minus_B"] for x in rr)
    wins=sum(x["A_minus_B"]>0 for x in rr);direct=sum(x["bridge_saved"] for x in rr);dw=sum(x["bridge_saved"]>0 for x in rr)
    checks=dict(B_saved=b>=t["B_saved"],A_minus_B=d>=t["A_minus_B"],win_vs_A=wins>=t["win_vs_A"],
        leave_largest=ex>=t["leave_largest"],bridge_saved=direct>=t["bridge_saved"],bridge_wins=dw>=t["bridge_wins"],
        cpu_cap=all(x["cpu_"+arm]<=f["arm_hard_cpu_seconds"] for x in rr for arm in "AB") and max(aw,bw)<=f["batch_hard_cpu_seconds"],
        B_A_cpu_ratio=bw<=aw*t["B_A_cpu_ratio"])
    return dict(passed=all(checks.values()),checks=checks,A_saved=a,B_saved=b,A_minus_B=d,leave_largest=ex,
        B_wins_vs_A=wins,ties=sum(x["A_minus_B"]==0 for x in rr),losses=sum(x["A_minus_B"]<0 for x in rr),
        bridge_saved=direct,bridge_wins=dw,cpu_A=aw,cpu_B=bw,B_A_cpu_ratio=bw/aw,
        H_total=sum(x["H"] for x in rr),A_total=sum(x["A"] for x in rr),B_total=sum(x["B"] for x in rr))

def main(a):
    f=json.loads(FROZEN.read_text());tools=a.tools.resolve();out=a.out.resolve()
    q,b,_=load(a.puzzles);prof=rows(a.profile)
    if sha(a.profile)!=f["profile_sha256"]:raise ValueError("profile drift")
    ids=f["samples"][a.phase]
    if len(ids)!=12 or len(set(ids))!=12 or not all(int(prof[i]["eligible"]) for i in ids):raise ValueError("invalid cohort")
    sig={p.name:sha(p) for p in HERE.iterdir() if p.suffix in (".py",".cpp",".json")}
    binaries={p:sha(tools/p) for p in ("bridge","v21","libreg_compiler.so")}
    if a.phase=="check":
        if not a.dev:raise ValueError("check needs sealed dev")
        old=json.loads((a.dev/"metadata.json").read_text());summary=json.loads((a.dev/"summary.json").read_text())
        if not summary["passed"] or old["implementation"]!=sig or old["binaries"]!=binaries:raise ValueError("dev gate or identity not passed")
    out.mkdir(parents=True);qs=out/"puzzles.csv";write(qs,[q[i] for i in ids])
    meta=dict(phase=a.phase,freeze=f,implementation=sig,binaries=binaries,puzzle_sha256=sha(a.puzzles),
        base_sha256=sha(BASE),subset_sha256=sha(qs),platform=platform.platform(),python=sys.version,
        compiler=subprocess.check_output(["g++","--version"],text=True),node=subprocess.check_output(["node","--version"],text=True).strip(),
        v21_source_sha256=sha(ROOT/"research/v21/v21_triwalk_pro.cpp"),reg_compiler_sha256=sha(ROOT/"research/v21/reg_compiler.cpp"),
        scheduler_sha256=sha(ROOT/"src/algorithms/native/arrange.hpp"),verifier_sha256=sha(ROOT/"src/verify.py"),
        simulator_sha256=sha(ROOT/"src/simulator.html"),flags=["-O3","C++17 bridge/reg compiler","C++20 V21","-Wl,-rpath,$ORIGIN"])
    dump(out/"metadata.json",meta)
    tasks=[(q[i],json.loads(b[i]["program"]),prof[i],tools,out/"cases",f,j,"AB" if j%2==0 else "BA") for j,i in enumerate(ids)]
    all_results=[]
    with concurrent.futures.ProcessPoolExecutor(max_workers=f["workers"]) as pool:
        # Fixed simultaneous worker count; all budgets measured process CPU.
        for x in pool.map(task,tasks):
            if "failure" in x:
                dump(out/"failure.json",x);raise RuntimeError(f"stopped: {x['id']} {x['failure']}")
            all_results.extend(x["records"])
            with (out/"records.jsonl").open("a") as fp:
                for r in x["records"]:fp.write(json.dumps(r,separators=(",",":"))+"\n")
            print(x["id"],[(r["arm"],r["steps"],r["saved"],r["bridge"]["saved"],round(r["cpu_seconds"],2)) for r in x["records"]],flush=True)
    if len(all_results)!=2*len(ids):raise ValueError("incomplete")
    rr=paired_rows(all_results,prof);write(out/"pairs.csv",rr)
    receipts={arm:replay_output(out,arm,qs,[r for r in all_results if r["arm"]==arm]) for arm in "AB"}
    receipts["B_bridge"]=replay_output(out,"B-bridge",qs,[r for r in all_results if r["arm"]=="B"],"bridge_program")
    summary=gate(rr,f);summary["receipts"]=receipts;dump(out/"summary.json",summary)
    dump(out/"sealed.json",{str(p.relative_to(out)):sha(p) for p in sorted(out.rglob("*")) if p.is_file() and p.name!="puzzles.csv"})
    print(json.dumps(summary,indent=2),flush=True)

if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--puzzles",required=True,type=Path);p.add_argument("--profile",required=True,type=Path)
    p.add_argument("--tools",required=True,type=Path);p.add_argument("--phase",choices=("dev","check"),required=True);p.add_argument("--out",required=True,type=Path);p.add_argument("--dev",type=Path)
    main(p.parse_args())
