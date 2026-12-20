"""Research-only V18 runner. Only official puzzle rows feed native constructors."""
from pathlib import Path
import argparse,csv,hashlib,json,math,os,platform,resource,subprocess,sys,time
from collections import Counter

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1]
sys.path.insert(0,str(ROOT/"src"))
from algorithms import raw_v18 as v18
from algorithms.common import unpack,replay,arithmetic
from algorithms.construct import parse_graph,synthesis_data
from algorithms.cone_graph import schedule,reachable

DIAG_IDS=("scored_0312","scored_0681","scored_0027")
OFFICIAL_SHA="b0c70d849eca078a0e1cf9a4f7b47fd40b7435663f6f84de6725f84724500428"
def sha(path):return hashlib.sha256(Path(path).read_bytes()).hexdigest()
def digest(value):return v18.digest(value)
def dump(path,obj):Path(path).write_text(json.dumps(obj,indent=2,ensure_ascii=False)+"\n")
def cpu():
    u=resource.getrusage(resource.RUSAGE_CHILDREN)
    return time.process_time()+u.ru_utime+u.ru_stime
def stamp():return cpu(),time.monotonic()
def elapsed(st):return dict(cpu_seconds=cpu()-st[0],wall_seconds=time.monotonic()-st[1])
def pin():
    core=min(os.sched_getaffinity(0));os.sched_setaffinity(0,{core})
    for x in ("OMP_NUM_THREADS","OPENBLAS_NUM_THREADS","MKL_NUM_THREADS","NUMEXPR_NUM_THREADS"):os.environ[x]="1"
    return core
def load_rows(path):
    if sha(path)!=OFFICIAL_SHA:raise ValueError("official puzzle hash mismatch")
    with Path(path).open(newline="",encoding="utf-8") as f:
        reader=csv.DictReader(f);fields=reader.fieldnames;rows={r["id"]:r for r in reader}
    if len(rows)!=1000:raise ValueError("official puzzle count")
    return rows,fields
def write_csv(path,rows,fields=None):
    with Path(path).open("w",newline="",encoding="utf-8") as f:
        w=csv.DictWriter(f,fieldnames=fields or list(rows[0]));w.writeheader();w.writerows(rows)
def subset(path,ids,out):
    rows,fields=load_rows(path)
    selected=[rows[i] for i in ids]
    if len(set(ids))!=len(ids):raise ValueError("duplicate IDs")
    write_csv(out,selected,fields);return selected
def program_metric(row,program):
    starts,targets,limit,n=unpack(row)
    regs=starts+[None]*(n-len(starts));g={}
    for op,a,b,d in program:
        x,y=regs[a],regs[b];v=arithmetic(op,x,y)
        if v in g or v in starts:raise ValueError("duplicate output in unique-value graph")
        g[v]=(op,x,y);regs[d]=v
    topo=reachable(unpack(row),g)
    if topo is None:raise ValueError("missing/cyclic target dependency")
    return dict(steps=len(program),N=len(topo),intermediates=len(set(topo)-set(targets)),
                excess=len(program)-len(topo),program_sha256=digest(program),
                output_values_sha256=digest(sorted(g)),cone_values_sha256=digest(sorted(topo)))

def native(cmd,data,env,timeout,log,remaining=None):
    opts={}
    if remaining:
        cap=remaining()
        if cap<=0:raise TimeoutError("CPU budget exhausted")
        def limit():
            sec=max(1,math.ceil(cap));resource.setrlimit(resource.RLIMIT_CPU,(sec,sec))
        opts["preexec_fn"]=limit
    try:
        p=subprocess.run(cmd,input=data,text=True,capture_output=True,env=env,timeout=timeout,**opts)
    except subprocess.TimeoutExpired as e:
        Path(log).write_text(str(e)+"\n"+str(e.stderr));raise
    Path(log).write_text(p.stderr)
    if p.returncode:raise RuntimeError(f"native exit {p.returncode}: {log}")
    if remaining and remaining()<0:raise TimeoutError("CPU budget exceeded")
    return p
def base_env():
    env=dict(os.environ)
    for k in list(env):
        if k.startswith(("SANTA_ORDER_","SANTA_CONSTRUCTOR_ORDER","SANTA_RESCUE_ORDER","SANTA_CONE_","SANTA_ORIGINAL_TARGETS","SANTA_EQUAL_ARM")):
            env.pop(k)
    return env

def construct(row,context,build,log,env=None,remaining=None):
    cfg=v18.RAW_CONFIG[v18.stratum(row)]
    seed=v18.child_seed(row["id"],cfg["seed"])
    cmd=[str(build/cfg["tool"]),str(seed),context["registers"],*cfg["params"]]
    st=stamp()
    data=synthesis_data(context,{})
    p=native(cmd,data,env or base_env(),v18.CONSTRUCTOR_TIMEOUT,log,remaining)
    g=parse_graph(p.stdout)
    program=schedule(unpack(context),g,{v:i for i,v in enumerate(g)})
    if program is None:raise ValueError("native winner rejected by Python scheduler")
    replay(context,program);replay(row,program)
    details=[json.loads(l) for l in p.stderr.splitlines() if l.startswith("{")]
    if len(details)!=1:raise ValueError("native summary missing")
    cone=[json.loads(l[6:]) for l in p.stderr.splitlines() if l.startswith("@cone ")]
    return dict(seed=seed,command=cmd,input_sha256=hashlib.sha256(data.encode()).hexdigest(),
                native_sha256=hashlib.sha256(p.stdout.encode()).hexdigest(),native_summary=details[0],
                metric=program_metric(row,program),cone_trace=cone,program=program,**elapsed(st))

def propose(row,bloom,log,remaining=None):
    st=stamp()
    cmd=[str(bloom),*v18.BLOOM_ARGS]
    p=native(cmd,v18.puzzle_data(row),base_env(),v18.BLOOM_TIMEOUT,log,remaining)
    raw=[]
    for line in p.stderr.splitlines():
        if line.startswith(" candidates "):raw=[int(x) for x in line.split()[2:]]
    known,one_step=v18._seed_has(row);has=known|one_step
    starts=set(json.loads(row["starting_values"]));targets=set(json.loads(row["targets"]))
    usable=[];limit=int(row["value_limit"])
    for hub in raw:
        if hub in usable or not 0<hub<=limit or hub in starts or hub in targets:continue
        if 2<=len(v18._hub_targets(row,hub,known,has))<=3:usable.append(hub)
        if len(usable)==2:break
    return dict(command=cmd,ranked_sha256=digest(raw),usable=usable,**elapsed(st))

def portfolio(row,build,bloom,logdir,env=None,remaining=None):
    logdir.mkdir(parents=True,exist_ok=False);st=stamp()
    env=env or base_env()
    rec={"raw":construct(row,row,build,logdir/"raw.stderr",env,remaining)}
    hub=propose(row,bloom,logdir/"bloom.stderr",remaining)
    targets=set(json.loads(row["targets"]))
    for name,n in (("hub1",1),("hub12",2)):
        if len(hub["usable"])<n:continue
        context=dict(row,targets=json.dumps(sorted(targets|set(hub["usable"][:n]))))
        try:rec[name]=construct(row,context,build,logdir/(name+".stderr"),env,remaining)
        except ValueError as e:
            if str(e)!="native winner rejected by Python scheduler":raise
            rec[name]=dict(error=str(e))
    win=min((k for k in rec if "metric" in rec[k]),key=lambda k:rec[k]["metric"]["steps"])
    return dict(id=row["id"],stratum=v18.stratum(row),hub=hub,candidates=rec,winner=win,
                a=rec["raw"]["metric"],R=rec[win]["metric"],**elapsed(st))

def fingerprint(r):
    return dict(winner=r["winner"],a=r["a"],R=r["R"],ranked_sha256=r["hub"]["ranked_sha256"],
                usable_sha256=digest(r["hub"]["usable"]),
                candidates={k:(dict(seed=v["seed"],input_sha256=v["input_sha256"],native_sha256=v["native_sha256"],
                                  metric=v["metric"],native_summary=v["native_summary"])
                                if "metric" in v else v) for k,v in r["candidates"].items()})

def outputs(out,rows,records,label):
    result={}
    for kind in ("raw","R"):
        path=out/f"{label}-{kind}.csv"
        write_csv(path,[dict(id=r["id"],program=json.dumps(r["candidates"]["raw" if kind=="raw" else r["winner"]]["program"],separators=(",",":"))) for r in records])
        py=Path(str(path)+".python.json");js=Path(str(path)+".bigint.json")
        subprocess.run([sys.executable,str(ROOT/"src/verify.py"),str(out/"puzzles.csv"),str(path),"--report",str(py)],check=True,stdout=subprocess.DEVNULL)
        with js.open("w") as f:
            subprocess.run(["node",str(ROOT/"research/joint-search/replay.cjs"),str(out/"puzzles.csv"),str(path)],check=True,stdout=f)
        a,b=json.loads(py.read_text()),json.loads(js.read_text())
        if a["validated"]!=len(rows) or a["puzzles"]!=len(rows) or any(b[k]!=v for k,v in a.items()):
            raise ValueError("replay disagreement")
        if b["simulator_sha256"]!=sha(ROOT/"src/simulator.html"):raise ValueError("simulator hash")
        result[kind]=b
    return result
def metadata(source,build,bloom,core):
    return dict(commit=subprocess.check_output(["git","rev-parse","HEAD"],cwd=ROOT,text=True).strip(),
        official_sha256=sha(source),core=core,platform=platform.platform(),python=sys.version,threads=1,
        node=subprocess.check_output(["node","--version"],text=True).strip(),config=v18.RAW_CONFIG,
        build=json.loads((build/"build.json").read_text()),bloom_sha256=sha(bloom),bloom_args=v18.BLOOM_ARGS,
        runner_sha256=sha(HERE/"runner.py"),scheduler_sha256=sha(ROOT/"src/algorithms/cone_graph.py"),
        verifier_sha256=sha(ROOT/"src/verify.py"),simulator_sha256=sha(ROOT/"src/simulator.html"))
