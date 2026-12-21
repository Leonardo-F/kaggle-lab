"""100-case Sol preregistered replay. No changes to probe.pair or join.cpp."""
import argparse
import collections
import hashlib
import json
import math
import multiprocessing as mp
import os
from pathlib import Path
import platform
import signal
import subprocess
import time

import probe as p

HERE=p.HERE
C=json.loads((HERE/"sol-check.json").read_text())
PARENT="327925a11ea1a26440273f31adfd3667a8bb70e1"
OLD_META=p.ROOT/"docs/reports/shift-join/metadata.json"

def digest(x):
    return hashlib.sha256(p.compact(x).encode()).hexdigest()

def load_inputs(qs,source):
    p.require(p.sha(qs)==p.F["puzzles"] and p.sha(source)==C["input_sha256"]==p.F["input"],"wrong official/input hash")
    rows,files=p.read(qs),p.read(source)
    p.require(len(rows)==1000 and set(rows)==set(files),"wrong input coverage")
    base={i:json.loads(r["program"]) for i,r in files.items()}
    p.require(sum(map(len,base.values()))==131589,"wrong input score")
    return rows,base

def selected(rows,base):
    excluded=set(C["exclude_id_suffixes"])
    groups=collections.defaultdict(list)
    for i,r in rows.items():
        t,cut=p.select(r,base[i])
        s=p.stratum(r);n=len(cut)
        if int(i.split("_")[-1]) in excluded or (C["exclude_all_cost8"] and n==8):
            continue
        entry=dict(id=i,stratum=s,cost=n,rank_sha256=hashlib.sha256(("santa-shift-v1|"+i).encode()).hexdigest(),
                   puzzle_row_sha256=digest(r),program_sha256=digest(base[i]),target_cut_sha256=digest([t,sorted(cut)]),
                   baseline_steps=len(base[i]))
        # Exact upper bound on the two Index/vector allocations. Used only
        # for safe concurrent dispatch, never to change pair() or the cohort.
        g,_=p.graph(p.unpack(r),base[i]);k=len((set(g)-cut).union(p.unpack(r)[0]))
        entry["paid_count"]=k
        index=1 << (max(1024,3*k**3)-1).bit_length()
        # Index table + growing vector (worst capacity <= twice table) + S1/overhead.
        entry["memory_bound_bytes"]=3*8*index+64*1024**2
        groups[s,n].append(entry)
    queues=[];availability={}
    for d in C["strata"]:
        k=d["stratum"],d["cost"];g=sorted(groups[k],key=lambda x:x["rank_sha256"])
        p.require(len(g)>=d["n"],"insufficient stratum; no substitutions")
        availability[f"{k[0]}/{k[1]}"]=len(g);queues.append(collections.deque(g[:d["n"]]))
    result=[]
    while any(queues):
        for q in queues:
            if q:result.append(q.popleft())
    p.require(len(result)==100 and len({r["id"] for r in result})==100,"wrong cohort")
    p.require(not set(p.F["ids"])&{r["id"] for r in result},"dev overlap")
    for j,r in enumerate(result):
        r["order"]="BA" if j%2 else "AB"
        p.require(1<=r["paid_count"]<=300,"native dictionary bounds")
    return result,availability

def fingerprints():
    files=[HERE/x for x in ("sol-check.json","protocol.json","probe.py","join.cpp","sol_check.py","sol_replay.py")]
    files += [p.EXE,p.V21,p.LIB,p.ROOT/"research/v21/v21_triwalk_pro.cpp",p.ROOT/"research/v21/reg_compiler.cpp",
              p.PY,p.JS,p.ROOT/"src/simulator.html",p.ROOT/"src/algorithms/cone_graph.py",p.ROOT/"src/algorithms/common.py",
              p.ROOT/"src/algorithms/raw_v18.py"]
    result={str(f.relative_to(p.ROOT)):p.sha(f) for f in files}
    prior=json.loads(OLD_META.read_text())["sha256"]
    for name,h in prior.items():
        if not name.startswith("experiments/"):
            p.require(result[name]==h,"frozen source drift: "+name)
    return result

def freeze(qs,source,out):
    p.require(not out.exists(),"freeze output exists")
    p.require(p.F["target_cpu_s"]==60 and p.F["hard_cpu_s"]==64 and p.F["join_cpu_s"]==55 and p.F["seed"]==20261225,"budget drift")
    rows,base=load_inputs(qs,source)
    full=p.dual(qs,source)
    p.require(full["python"]["score"]==131589 and full["python"]["validated"]==1000,"baseline replay")
    entries,availability=selected(rows,base)
    out.mkdir(parents=True)
    ids=[r["id"] for r in entries]
    p.write(out/"puzzles.csv",[rows[i] for i in ids])
    p.write(out/"input.csv",[p.answer(i,base[i]) for i in ids])
    p.save(out/"baseline_replay.json",full)
    # Freeze inputs, cohort, budgets, source hashes before running ANY pair.
    manifest=dict(parent=PARENT,protocol_sha256=p.sha(HERE/"sol-check.json"),
        baseline_sha256=p.sha(source),official_sha256=p.sha(qs),
        subset_puzzles_sha256=p.sha(out/"puzzles.csv"),subset_input_sha256=p.sha(out/"input.csv"),
        entries=entries,available_after_exclusions=availability,protocol=C,
        fingerprints=fingerprints(),toolchain=dict(platform=platform.platform(),python=platform.python_version(),
        node=subprocess.check_output(["node","--version"],text=True).strip(),
        compiler=subprocess.check_output(["g++","--version"],text=True).splitlines()[0]))
    p.save(out/"freeze.json",manifest)
    print("frozen",len(ids),"strata",dict(collections.Counter(f'{r["stratum"]}/{r["cost"]}' for r in entries)),
          "available",availability,"freeze",p.sha(out/"freeze.json"),flush=True)

def check_frozen(qs,source,out):
    rows,base=load_inputs(qs,source)
    m=json.loads((out/"freeze.json").read_text())
    entries,available=selected(rows,base)
    p.require(m["parent"]==PARENT and m["protocol"]==C and m["entries"]==entries and m["available_after_exclusions"]==available,"cohort/protocol drift")
    p.require(m["baseline_sha256"]==p.sha(source) and m["official_sha256"]==p.sha(qs) and m["fingerprints"]==fingerprints(),"input/implementation drift")
    p.require(m["subset_input_sha256"]==p.sha(out/"input.csv") and m["subset_puzzles_sha256"]==p.sha(out/"puzzles.csv"),"subset hash drift")
    p.require(p.read(out/"puzzles.csv")=={r["id"]:rows[r["id"]] for r in entries},"subset puzzles drift")
    p.require(p.read(out/"input.csv")=={r["id"]:p.answer(r["id"],base[r["id"]]) for r in entries},"subset input drift")
    return rows,base,m

def worker(j,row,base,folder,core):
    # Each pair runs exactly once, on one physical CPU affinity set. Separate
    # process group lets the coordinator stop children on any failure.
    os.setsid()
    os.sched_setaffinity(0,{core})
    try:
        ledger,programs=p.pair((j,row,base,folder))
        p.save(folder/"pair.json",dict(ledger=ledger,programs=programs))
    except BaseException as exc:
        p.save(folder/"failure.json",dict(id=row["id"],error=repr(exc)))
        raise

def run(qs,source,out,jobs):
    rows,base,m=check_frozen(qs,source,out)
    p.require(not (out/"started.json").exists() and not (out/"cases").exists(),"one run only; no retry")
    cores=sorted(os.sched_getaffinity(0))
    p.require(1<=jobs<=len(cores),"worker count")
    cores=cores[:jobs]
    # Conservative cap, avoids memory pressure from simultaneous cubic S2 tables.
    avail=int(next(l.split()[1] for l in Path("/proc/meminfo").read_text().splitlines() if l.startswith("MemAvailable:")))*1024
    memory_budget=int(avail*0.82)
    p.require(all(r["memory_bound_bytes"]<=memory_budget for r in m["entries"]),"insufficient memory for frozen pair")
    p.save(out/"started.json",dict(freeze_sha256=p.sha(out/"freeze.json"),jobs=jobs,cores=cores,memory_budget=memory_budget,
                                 started_utc=time.strftime("%Y-%m-%dT%H:%M:%SZ",time.gmtime())))
    cases=out/"cases";cases.mkdir()
    waiting=collections.deque(enumerate(m["entries"]));active={};finished={}
    try:
        while waiting or active:
            # Start in frozen interleaved order, never replace or reorder IDs.
            while waiting and len(active)<jobs:
                j,r=waiting[0];reserved=sum(x[2]["memory_bound_bytes"] for x in active.values())
                if reserved+r["memory_bound_bytes"]>memory_budget:break
                waiting.popleft();core=next(c for c in cores if c not in [x[3] for x in active.values()])
                folder=cases/r["id"];folder.mkdir()
                proc=mp.Process(target=worker,args=(j,rows[r["id"]],base[r["id"]],folder,core))
                proc.start();active[j]=(proc,folder,r,core)
            completed=[]
            for j,(proc,folder,r,core) in active.items():
                if proc.is_alive():continue
                proc.join()
                p.require(proc.exitcode==0 and (folder/"pair.json").is_file(),f"failed pair {r['id']} exit={proc.exitcode}")
                result=json.loads((folder/"pair.json").read_text())
                p.require(result["ledger"]["id"]==r["id"] and result["ledger"]["order"]==r["order"],"pair id/order")
                p.require(all(math.isfinite(result["ledger"][a]["cpu"]) and result["ledger"][a]["cpu"]<=64 for a in "AB"),"CPU cap")
                finished[j]=result;completed.append(j)
            for j in completed:del active[j]
            if completed:
                print("completed",len(finished),"/100; running",len(active),flush=True)
            if waiting or active:time.sleep(.25)
    except BaseException as exc:
        # No further pairs; terminate in-flight processes and native children.
        for proc,folder,r,core in active.values():
            if proc.is_alive():
                try:os.killpg(proc.pid,signal.SIGTERM)
                except ProcessLookupError:proc.terminate()
        for proc,folder,r,core in active.values():
            proc.join(timeout=3)
            if proc.is_alive():
                try:os.killpg(proc.pid,signal.SIGKILL)
                except ProcessLookupError:proc.kill()
                proc.join()
        p.save(out/"failure.json",dict(error=repr(exc),completed=len(finished),active=[r["id"] for _,_,r,_ in active.values()]))
        raise
    p.require(len(finished)==100,"incomplete")
    data=[finished[j] for j in range(100)]
    p.save(out/"ledger.json",[d["ledger"] for d in data])
    # input.csv was frozen, not regenerated.
    for label in ("A","pure","B"):
        p.write(out/f"{label}.csv",[p.answer(r["id"],d["programs"][label]) for r,d in zip(m["entries"],data)])
    from sol_replay import verify
    verify(qs,source,out,save=True)

def main():
    a=argparse.ArgumentParser()
    a.add_argument("mode",choices=("freeze","run","verify"))
    a.add_argument("puzzles",type=Path);a.add_argument("source",type=Path);a.add_argument("out",type=Path)
    a.add_argument("--jobs",type=int,default=8)
    z=a.parse_args()
    if z.mode=="freeze":freeze(z.puzzles,z.source,z.out)
    elif z.mode=="run":run(z.puzzles,z.source,z.out,z.jobs)
    else:
        from sol_replay import verify
        verify(z.puzzles,z.source,z.out)
if __name__=="__main__":main()
