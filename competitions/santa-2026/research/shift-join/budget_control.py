"""Research-only replacement trial: cumulative CPU deadline and verified incumbents.

No search-policy changes. Original probe.py and its frozen artifacts stay intact.
The hard-stop path is an expected CPU-budget exit, never a retry.
"""
import argparse
import ctypes
import tempfile
import hashlib
import json
import math
import os
from pathlib import Path
import resource
import signal
import subprocess
import sys
import time

import probe as p

# Fixed accounting/finalization reserves, not search parameters. Leave the
# protocol's 4-second hard margin untouched; stop work slightly before target.
FINALIZE = 0.25
COOPERATIVE = 0.05
NATIVE_RESERVE = 0.10
MIN_CHILD = 0.10
IDS = ("scored_0581", "scored_0771", "scored_0728")

def usage():
    r = resource.getrusage(resource.RUSAGE_CHILDREN)
    return dict(parent=time.process_time(), child_user=r.ru_utime, child_system=r.ru_stime)

def difference(a,b):
    return {k:b[k]-a[k] for k in a}

def digest(program):
    return hashlib.sha256(p.compact(program).encode()).hexdigest()

class ArmBudget:
    def __init__(self):
        self.start = usage()
        self.events = []
    def used(self):
        return sum(difference(self.start,usage()).values())
    def work_left(self):
        return p.F["target_cpu_s"] - self.used() - FINALIZE
    def hard_left(self):
        return p.F["hard_cpu_s"] - self.used()
    def run(self, cmd, cap, folder, label, data=None, library=None):
        cap = min(cap, self.work_left())
        hard = math.floor(self.hard_left())
        p.require(cap >= MIN_CHILD and hard > cap, "insufficient guarded CPU")
        # Linux ITIMER_PROF (user + system CPU) survives exec; the signal
        # can interrupt a whole long call, including in-process reg compiler.
        # Separate integer RLIMIT is only a fail-closed hard backstop.
        def limit():
            resource.setrlimit(resource.RLIMIT_CORE,(0,0))
            resource.setrlimit(resource.RLIMIT_CPU,(hard,hard))
            signal.signal(signal.SIGPROF,signal.SIG_DFL)
            signal.setitimer(signal.ITIMER_PROF,cap)
        env=dict(os.environ, OMP_NUM_THREADS="1",OPENBLAS_NUM_THREADS="1",
                 MKL_NUM_THREADS="1",LD_LIBRARY_PATH=str((library or p.LIB).parent))
        start=usage()
        # Supervise the same live CPU clock used by V21, not the wall clock.
        # Poll in addition to ITIMER_PROF: attempt 1 showed the kernel timer
        # and RLIMIT alone did not interrupt a long regc call in this cloud.
        outpath=folder/f"{label}.stdout"
        errpath=folder/f"{label}.stderr"
        monitored=0.0
        sent=False
        wall_start=time.monotonic()
        with tempfile.TemporaryFile(mode="w+t") as inp, outpath.open("w") as out, errpath.open("w") as err:
            if data is not None:inp.write(data)
            inp.seek(0)
            with subprocess.Popen(list(map(str,cmd)),stdin=inp,stdout=out,stderr=err,
                                  text=True,preexec_fn=limit,env=env) as proc:
                libc=ctypes.CDLL(None)
                libc.clock_getcpuclockid.argtypes=[ctypes.c_int,ctypes.POINTER(ctypes.c_int)]
                libc.clock_getcpuclockid.restype=ctypes.c_int
                clock_id=ctypes.c_int()
                clk=clock_id.value if libc.clock_getcpuclockid(proc.pid,ctypes.byref(clock_id))==0 else None
                try:
                    while proc.poll() is None:
                        if time.monotonic()-wall_start>600:
                            raise TimeoutError("child wall watchdog")
                        if clk is not None:
                            try:
                                observed=time.clock_gettime(clk)
                            except OSError:
                                observed=None
                            if observed is not None:
                                monitored=max(monitored,observed)
                                parent=time.process_time()-start["parent"]
                                if observed+parent>=cap:
                                    try:proc.send_signal(signal.SIGPROF);sent=True
                                    except ProcessLookupError:pass
                        time.sleep(.01)
                    code=proc.returncode
                except BaseException:
                    proc.kill();proc.wait()
                    raise
        result=subprocess.CompletedProcess(cmd,code,outpath.read_text(),errpath.read_text())
        counts=difference(start,usage())
        status="normal" if result.returncode==0 else ("cpu_guard" if result.returncode==-signal.SIGPROF else "unexpected_failure")
        (folder/f"{label}.stdout").write_text(result.stdout)
        (folder/f"{label}.stderr").write_text(result.stderr)
        rec=dict(label=label,command=list(map(str,cmd)),cpu_guard=cap,rlimit_cpu=hard,
                 cpu=counts,child_cpu=counts["child_user"]+counts["child_system"],
                 returncode=result.returncode,exit_reason=status,arm_cpu_at_return=self.used(),
                 max_live_child_cpu=monitored,supervisor_sent_sigprof=sent)
        self.events.append(rec)
        p.save(folder/f"{label}.cpu.json",rec)
        p.require(status!="unexpected_failure",f"{label}: {result.returncode} {result.stderr[-800:]}")
        p.require(self.hard_left()>0,"hard CPU cap exceeded during "+label)
        return result,rec

def allocator_entry(library, deadline):
    p.LIB=Path(library).resolve()
    lib=ctypes.CDLL(str(p.LIB))
    lib.regc_set_cpu_deadline.argtypes=[ctypes.c_double]
    lib.regc_set_cpu_deadline.restype=None
    lib.regc_set_cpu_deadline(deadline)
    q,items,rank=json.load(sys.stdin)
    h={int(k):tuple(v) for k,v in items}
    order={int(k):v for k,v in rank}
    result,method=p.allocate(q,h,order)
    if lib.regc_budget_expired():result,method=None,"cpu_guard_cooperative"
    print(p.compact([result,method]),flush=True)

def rewrite(row,base,budget,folder,library):
    # Exactly the original cone, paid values, candidate order, arithmetic
    # checks, schedule policy, and strict acceptance; isolate allocation.
    q=p.unpack(row)
    t,cut=p.select(row,base)
    g,_=p.graph(q,base)
    paid=sorted((set(g)-cut).union(q[0]))
    data=" ".join(map(str,[t,q[2],len(cut)-1,len(paid),*paid]))+"\n"
    cap=min(p.F["join_cpu_s"]-NATIVE_RESERVE,budget.work_left())
    ntime=cap-COOPERATIVE
    result,record=budget.run([p.EXE,str(ntime)],cap,folder,"join",data)
    if record["exit_reason"]=="normal":
        stats=json.loads(result.stderr)
        lines=result.stdout.splitlines()
        p.require(len(lines)==stats["hits"],"native witness count")
    else:
        # Native witnesses are printed as flushed complete lines. If the
        # guard interrupts a write, never consume a partial last line.
        lines=result.stdout.splitlines()
        if result.stdout and not result.stdout.endswith("\n"):
            lines=lines[:-1]
        stats=dict(hits=len(lines),native_cpu=record["child_cpu"],last_phase="cpu_guard",
                   telemetry_complete=False)
    stats.update(target=t,paid=len(paid),old=[[op,a,b,z] for z,(op,a,b) in g.items() if z in cut],
                 candidates=[],native_requested=ntime,native_exit=record["exit_reason"])
    p.require(record["child_cpu"]<=p.F["join_cpu_s"],"native CPU cap")
    best=base
    for idx,line in enumerate(lines):
        w=json.loads(line)
        h,rank=p.apply_steps(q,base,t,cut,w)
        stats["candidates"].append(w)
        if len(h)>=len(best) or budget.hard_left()<3 or budget.work_left()<MIN_CHILD:
            w["schedule"]="skipped_after_win_or_budget"
            continue
        data=p.compact([q,list(h.items()),list(rank.items())])
        cap=budget.work_left()
        allocated,ar=budget.run([sys.executable,Path(__file__).resolve(),"--allocator",library,str(cap-COOPERATIVE)],
                                 cap,folder,f"alloc-{idx}",data,library=library)
        if ar["exit_reason"]=="cpu_guard":
            w["schedule"]="cpu_guard"
            continue
        prog,w["schedule"]=json.loads(allocated.stdout)
        if prog is not None:
            p.replay(row,prog)
            p.require(len(prog)==len(h),"schedule changed graph size")
            if len(prog)<len(best):
                best=prog; stats["chosen"]=idx
    return best,stats

def trial(row,base,arm,folder,binary):
    budget=ArmBudget()
    library=binary.with_name("libreg_compiler.so")
    p.require(library.is_file(),"budget compiler library missing")
    p.require(arm in ("A","B"),"arm")
    p.replay(row,base)
    pure,detail=base,None
    if arm=="B":
        pure,detail=rewrite(row,base,budget,folder,library)
    join_time=budget.used() if arm=="B" else 0.0
    pid=row["id"]
    p.write(folder/"p.csv",[row]);p.write(folder/"in.csv",[p.answer(pid,pure)])
    # Preserve original anneal time argument; only the separate stop deadline
    # cuts off work that would exceed the cumulative arm budget.
    requested=p.F["target_cpu_s"]-budget.used()
    prog=pure;reason="no_remaining_cpu";checkpoint=folder/"incumbent.json"
    if budget.work_left()>=MIN_CHILD:
        cutoff=budget.work_left()
        cmd=[binary,"--puzzles",folder/"p.csv","--in-csv",folder/"in.csv",
             "--out-csv",folder/"out.csv","--time",str(requested),"--cpu","--multi-temp",
             "--seed",str(p.F["seed"]),"--threads","1","--budget-checkpoint",checkpoint,
             "--budget-deadline",str(cutoff-COOPERATIVE)]
        result,rec=budget.run(cmd,cutoff,folder,"v21",library=library)
        reason=rec["exit_reason"]
        if reason=="normal" and "BUDGET_COOPERATIVE_STOP" in result.stderr:
            reason="cooperative_deadline"
        if checkpoint.exists():
            cand=json.loads(checkpoint.read_text())
            p.replay(row,cand)
            p.require(len(cand)<=len(pure),"checkpoint longer than input")
            if len(cand)<len(prog):prog=cand
        if reason in ("normal","cooperative_deadline"):
            output=p.read(folder/"out.csv")
            p.require(list(output)==[pid],"control output coverage")
            cand=json.loads(output[pid]["program"]);p.replay(row,cand)
            p.require(len(cand)<=len(pure),"normal output longer than input")
            if len(cand)<len(prog):prog=cand
            # A completed normal run cannot lose an earlier strictly shorter
            # committed incumbent. If this assertion fails, don't silently
            # change the search policy by selecting between inconsistent outputs.
            p.require(len(cand)==len(prog),"normal output lost incumbent")
    p.replay(row,prog)
    counts=difference(budget.start,usage());total=sum(counts.values())
    p.require(total<=p.F["hard_cpu_s"],"hard CPU cap exceeded")
    return pure,prog,dict(cpu=total,cpu_breakdown=counts,join_cpu=join_time,
                          v21_requested=max(0,requested),exit_reason=reason,join=detail,
                          checkpoint_sha256=p.sha(checkpoint) if checkpoint.exists() else None,
                          program_sha256=digest(prog),pure_sha256=digest(pure),children=budget.events)

def diagnose(qs,base_path,out,binary,pid):
    p.require(p.sha(qs)==p.F["puzzles"] and p.sha(base_path)==p.F["input"],"input hash")
    manifest=json.loads((p.ROOT/"docs/reports/shift-join/sol-check/freeze.json").read_text())
    entry=next(e for e in manifest["entries"] if e["id"]==pid)
    row=p.read(qs)[pid];base=json.loads(p.read(base_path)[pid]["program"])
    p.require(digest(base)==entry["program_sha256"],"frozen row drift")
    out.mkdir(parents=True)
    programs={"input":base};records={}
    for arm in entry["order"]:
        folder=out/arm;folder.mkdir()
        pure,prog,record=trial(row,base,arm,folder,binary)
        programs[arm]=prog;records[arm]=record
        if arm=="B":programs["pure"]=pure
        print(pid,arm,record["cpu"],record["exit_reason"],len(prog),flush=True)
    q=out/"row.csv";p.write(q,[row])
    receipts={}
    for label in p.LABELS:
        csv=out/f"{label}.csv";p.write(csv,[p.answer(pid,programs[label])])
        receipts[label]=p.dual(q,csv)
        p.require(receipts[label]["python"]["score"]==len(programs[label]),"replay length")
    p.save(out/"receipt.json",dict(id=pid,order=entry["order"],diagnostic_only=True,
           target=p.F["target_cpu_s"],hard=p.F["hard_cpu_s"],seed=p.F["seed"],
           binary_sha256=p.sha(binary),library_sha256=p.sha(binary.with_name("libreg_compiler.so")),lengths={k:len(v) for k,v in programs.items()},
           hashes={k:digest(v) for k,v in programs.items()},arms=records,replay=receipts))
if __name__=="__main__":
    if len(sys.argv)==4 and sys.argv[1]=="--allocator":
        allocator_entry(sys.argv[2],float(sys.argv[3]))
    else:
        a=argparse.ArgumentParser()
        for k in ("puzzles","source","out","binary"):a.add_argument(k,type=Path)
        a.add_argument("id",choices=IDS)
        z=a.parse_args();diagnose(z.puzzles,z.source,z.out,z.binary.resolve(),z.id)
