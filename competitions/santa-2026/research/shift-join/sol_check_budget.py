"""Locally rerun the frozen 100-case shift-join gate with the repaired CPU guard.

The original cloud run (0fec123) stopped at 58/100 pairs on a CPU hard-cap
violation.  The fixed budget control (b1f4368) has only been exercised on three
diagnostic rows.  This driver reuses the *same frozen 100 entries* and the
same pre-registered 60/64 CPU budget, but executes each pair in a fresh
process with the live CPU clock adapter in budget_control_mac.py.

Input baseline: submissions/joint-best-per-puzzle-score-131590.csv.  The
original freeze used the private 131,589 file.  The two differ only at
scored_0823, which the frozen exclusion list removes; all 100 frozen program
hashes, target-cut hashes and subset hashes are verified unchanged.

Usage (from competitions/santa-2026):
  python research/shift-join/sol_check_budget.py RUN data/puzzles.csv \
      submissions/joint-best-per-puzzle-score-131590.csv \
      experiments/shift-join/sol-check-131590 --jobs 4
  python research/shift-join/sol_check_budget.py VERIFY ...same paths...
"""
import argparse
import collections
import concurrent.futures
import hashlib
import json
import math
import multiprocessing as mp
import os
import platform
import re
import resource
import signal
import subprocess
import sys
import time
from pathlib import Path

import probe as p
import budget_control as bc
from budget_control_mac import MacArmBudget

HERE = Path(__file__).resolve().parent
ROOT = p.ROOT
FREEZE = ROOT / "docs/reports/shift-join/sol-check/freeze.json"
LOCAL_BINARY = ROOT / "experiments/shift-join/budget-local-build/v21_budget"


def available_bytes():
    """Reclaimable memory estimate from vm_stat, mirroring the cloud scheduler."""
    text = subprocess.check_output(["vm_stat"], text=True)
    m = re.search(r"page size of (\d+) bytes", text)
    page = int(m.group(1)) if m else 16384
    vals = {}
    for line in text.splitlines():
        mm = re.match(r"Pages ([a-zA-Z ]+):\s+(\d+)\.?$", line)
        if mm and mm.group(1).strip() in ("free", "inactive", "speculative", "purgeable"):
            vals[mm.group(1).strip()] = int(mm.group(2))
    return page * (vals.get("free", 0) + vals.get("inactive", 0) + vals.get("speculative", 0))


def local_fingerprints():
    files = [HERE / x for x in
             ("sol-check.json", "protocol.json", "probe.py", "join.cpp", "sol_check_budget.py",
              "budget_control.py", "budget_control_mac.py", "v21-budget.patch", "regc-budget.patch")]
    files += [LOCAL_BINARY, LOCAL_BINARY.with_name("libreg_compiler.so"),
              ROOT / "experiments/shift-join/join", ROOT / "research/v21/v21_triwalk_pro.cpp",
              ROOT / "research/v21/reg_compiler.cpp"]
    return {str(f.relative_to(ROOT)): p.sha(f) for f in files}


def load_and_check(qs, source, out=None):
    m = json.loads(FREEZE.read_text())
    require = p.require
    require(p.sha(qs) == m["official_sha256"], "official puzzle hash")
    rows = p.read(qs)
    src = p.read(source)
    require(len(src) == 1000 and set(src) == set(rows), "source coverage")
    base = {i: json.loads(r["program"]) for i, r in src.items()}
    require(sum(map(len, base.values())) == 131590, "source score must be 131590")
    import sol_check as sc
    entries, available = sc.selected(rows, base)
    require(entries == m["entries"], "frozen entries differ from reload of 131590")
    require(available == m["available_after_exclusions"], "excluded-selection availability")
    require(not (set(p.F["ids"]) & {e["id"] for e in entries}), "dev overlap")
    for e in entries:
        i = e["id"]
        require(hashlib.sha256(p.compact(base[i]).encode()).hexdigest() == e["program_sha256"], "program hash " + i)
        require(len(base[i]) == e["baseline_steps"], "baseline steps " + i)
        require(hashlib.sha256(p.compact(rows[i]).encode()).hexdigest() == e["puzzle_row_sha256"], "puzzle row " + i)
    if out is not None:
        out.mkdir(parents=True, exist_ok=False)
        p.write(out / "puzzles.csv", [rows[e["id"]] for e in entries])
        p.write(out / "input.csv", [p.answer(e["id"], base[e["id"]]) for e in entries])
        require(p.sha(out / "puzzles.csv") == m["subset_puzzles_sha256"], "subset puzzles hash")
        require(p.sha(out / "input.csv") == m["subset_input_sha256"], "subset input hash")
    return rows, base, m


def metadata(qs, source, m, jobs, memory_budget, started_utc):
    return {
        "purpose": "frozen 100-case shift-join gate, rerun with repaired CPU budget control",
        "original_freeze_sha256": p.sha(FREEZE),
        "original_freeze_parent": m["parent"],
        "official_sha256": p.sha(qs),
        "source": str(source),
        "source_sha256": p.sha(source),
        "source_score": 131590,
        "frozen_subset_input_sha256": m["subset_input_sha256"],
        "frozen_subset_puzzles_sha256": m["subset_puzzles_sha256"],
        "baseline_note": "freeze was drawn from 131,589; 131,590 differs only at scored_0823, which is excluded by the frozen suffix list; all 100 entries and subset hashes are identical",
        "target_cpu_s": p.F["target_cpu_s"], "hard_cpu_s": p.F["hard_cpu_s"],
        "join_cpu_s": p.F["join_cpu_s"], "seed": p.F["seed"],
        "jobs": jobs, "memory_budget_bytes": memory_budget,
        "started_utc": started_utc,
        "platform": platform.platform(), "python": platform.python_version(),
        "node": subprocess.check_output(["node", "--version"], text=True).strip(),
        "compiler": subprocess.check_output(["g++", "--version"], text=True).splitlines()[0],
        "fingerprints": local_fingerprints(),
        "macos_adapter": "proc_pid_rusage + mach_timebase_info live CPU watch; ITIMER_PROF and RLIMIT_CPU unchanged from budget_control.py",
        "cpu_affinity": "not available on macOS; not pinned",
        "budget_control_patch_note": "only live clock source and DYLD_LIBRARY_PATH differ from Linux budget_control.py",
    }


def worker(j, entry, row, base, cases, binary):
    """One pair in its own process: fresh RUSAGE_CHILDREN accounting."""
    bc.ArmBudget = MacArmBudget
    pid = entry["id"]
    order = entry["order"]
    folder = cases / pid
    folder.mkdir(parents=True)
    programs = {"input": base}
    ledger = {"id": pid, "stratum": entry["stratum"], "order": order}
    t0 = time.time()
    for arm in order:
        armdir = folder / arm
        armdir.mkdir()
        pure, prog, rec = bc.trial(row, base, arm, armdir, binary)
        ledger[arm] = rec
        programs[arm] = prog
        if arm == "B":
            programs["pure"] = pure
    ledger["hashes"] = {k: hashlib.sha256(p.compact(v).encode()).hexdigest() for k, v in programs.items()}
    ledger["wall_seconds"] = time.time() - t0
    ledger["ru_maxrss"] = resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss
    p.save(folder / "result.json", {"ledger": ledger, "programs": programs})
    return pid


def start_worker(j, entry, row, base, cases, binary, ctx):
    return ctx.Process(target=worker, args=(j, entry, row, base, cases, binary))


def run(qs, source, out, jobs, memory_gb=None):
    rows, base, m = load_and_check(qs, source, out)
    entries = m["entries"]
    started_utc = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    avail = available_bytes()
    memory_budget = int(memory_gb * 2**30) if memory_gb is not None else int(avail * 0.82)
    p.save(out / "started.json", metadata(qs, source, m, jobs, memory_budget, started_utc))
    print("start", len(entries), "jobs", jobs, "memory_budget_GB", round(memory_budget / 2**30, 2), flush=True)
    require = p.require
    for e in entries:
        require(e["memory_bound_bytes"] <= memory_budget, "frozen pair exceeds memory budget")
    cases = out / "cases"
    cases.mkdir()
    ctx = mp.get_context("spawn")
    waiting = collections.deque(range(100))
    active = {}
    finished = {}
    failure = None
    try:
        while waiting or active:
            while waiting and len(active) < jobs:
                j = waiting[0]
                e = entries[j]
                reserved = sum(v[2]["memory_bound_bytes"] for v in active.values())
                if reserved + e["memory_bound_bytes"] > memory_budget:
                    break
                waiting.popleft()
                proc = start_worker(j, e, rows[e["id"]], base[e["id"]], cases, LOCAL_BINARY, ctx)
                proc.start()
                active[j] = (proc, out / "cases" / e["id"], e)
            for j in list(active):
                proc, folder, e = active[j]
                if proc.is_alive():
                    continue
                proc.join()
                if proc.exitcode != 0 or not (folder / "result.json").is_file():
                    failure = f"failed pair {e['id']} exit={proc.exitcode}"
                    break
                result = json.loads((folder / "result.json").read_text())
                ledger = result["ledger"]
                require(ledger["id"] == e["id"] and ledger["order"] == e["order"], "result id/order")
                require(all(math.isfinite(ledger[a]["cpu"]) and ledger[a]["cpu"] <= 64 for a in "AB"), "CPU cap")
                finished[j] = result
                del active[j]
            if failure:
                break
            if finished and len(finished) != getattr(run, "last_reported", -1):
                run.last_reported = len(finished)
                print("completed", len(finished), "/100; running", len(active), flush=True)
            if waiting or active:
                time.sleep(0.25)
    except BaseException as exc:
        failure = repr(exc)
    if failure:
        for j, (proc, folder, e) in active.items():
            if proc.is_alive():
                try:
                    os.killpg(proc.pid, signal.SIGTERM)
                except (ProcessLookupError, PermissionError):
                    proc.terminate()
        for proc, folder, e in active.values():
            proc.join(timeout=3)
            if proc.is_alive():
                proc.kill()
                proc.join()
        p.save(out / "failure.json", {"error": failure, "completed": len(finished),
                                      "active": [e["id"] for _, _, e in active.values()]})
        raise SystemExit("run stopped: " + failure)
    require(len(finished) == 100, "incomplete")
    data = [finished[j] for j in range(100)]
    p.save(out / "ledger.json", [d["ledger"] for d in data])
    for label in ("A", "pure", "B"):
        p.write(out / f"{label}.csv", [p.answer(e["id"], d["programs"][label])
                                       for e, d in zip(entries, data)])
    verify(qs, source, out)


def verify(qs, source, out):
    """Replay and audit, with the same gate definitions as sol_replay.py."""
    require = p.require
    m = json.loads(FREEZE.read_text())
    rows, base, _ = load_and_check(qs, source)
    entries = m["entries"]
    ids = [e["id"] for e in entries]
    ledger = json.loads((out / "ledger.json").read_text())
    require([r["id"] for r in ledger] == ids, "ledger ids")

    programs = {}
    batch = {}
    for label in p.LABELS:
        path = out / f"{label}.csv"
        sub = p.read(path)
        require(list(sub) == ids, "output ids " + label)
        programs[label] = {i: json.loads(r["program"]) for i, r in sub.items()}
        result = p.dual(out / "puzzles.csv", path)
        require(result["python"]["validated"] == 100 and result["python"]["puzzles"] == 100 and
                result["python"]["score"] == sum(map(len, programs[label].values())) and
                result["python"]["submission_sha256"] == p.sha(path) and
                result["python"]["puzzles_sha256"] == p.sha(out / "puzzles.csv"),
                "batch replay/hash " + label)
        batch[label] = result

    rr = []
    tasks = []
    for rec, entry in zip(ledger, entries):
        i = rec["id"]
        row = rows[i]
        old = base[i]
        q = p.unpack(row)
        x = {k: v[i] for k, v in programs.items()}
        require(rec["stratum"] == entry["stratum"] and rec["order"] == entry["order"] and
                x["input"] == old, "base/order")
        require(all(hashlib.sha256(p.compact(v).encode()).hexdigest() == rec["hashes"][k]
                    for k, v in x.items()), "program hash")
        require(len(x["A"]) <= len(old) and len(x["B"]) <= len(x["pure"]) <= len(old), "nonmonotone arm")
        t, cut = p.select(row, old)
        g, _ = p.graph(q, old)
        d = rec["B"]["join"]
        require(len(cut) == entry["cost"] and t == d["target"] and
                d["old"] == [[op, a, b, z] for z, (op, a, b) in g.items() if z in cut], "cut witness")
        require(len(d["candidates"]) == d["hits"] and d["paid"] == entry["paid_count"], "witness count/paid")
        require(d["native_cpu"] <= 64, "native CPU cap")
        for w in d["candidates"]:
            p.apply_steps(q, old, t, cut, w)
        if "chosen" in d:
            witness = d["candidates"][d["chosen"]]
            h, _ = p.apply_steps(q, old, t, cut, witness)
            require(p.graph(q, x["pure"])[0] == h and len(x["pure"]) < len(old),
                    "pure changed retained recipes")
        else:
            require(x["pure"] == old, "unattributed arithmetic")
        h, a, pure, b = (len(x[k]) for k in p.LABELS)
        rr.append(dict(id=i, stratum=entry["stratum"], cost=entry["cost"], order=entry["order"],
                       H=h, A=a, pure=pure, B=b, A_saved=h - a, pure_saved=h - pure,
                       B_v21=pure - b, B_saved=h - b, A_minus_pure=a - pure,
                       A_minus_B=a - b, cpu_A=rec["A"]["cpu"], cpu_pure=rec["B"]["join_cpu"],
                       cpu_B=rec["B"]["cpu"], hits=d["hits"], native_cpu=d["native_cpu"],
                       hashes=rec["hashes"]))
        tasks.append((row, x))

    # Independent per-puzzle receipts for all four programs.
    import sol_replay
    workers = min(4, max(2, os.cpu_count() or 2))
    with concurrent.futures.ProcessPoolExecutor(max_workers=workers) as pool:
        single = dict(pool.map(sol_replay.row_dual, tasks))
    require(set(single) == set(ids), "single replay coverage")
    report = sol_replay.gate(rr, True)
    for name, obj in (("paired.json", rr), ("replay.json", dict(batch=batch, single=single)),
                      ("summary.json", report)):
        p.save(out / name, obj)
    print(json.dumps(report, indent=2), flush=True)
    return report


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("mode", choices=("run", "verify"))
    ap.add_argument("puzzles", type=Path)
    ap.add_argument("source", type=Path)
    ap.add_argument("out", type=Path)
    ap.add_argument("--jobs", type=int, default=4)
    ap.add_argument("--memory-gb", type=float, default=None,
                    help="optional local memory-budget override (default 82% of vm_stat available)")
    a = ap.parse_args()
    if a.mode == "run":
        run(a.puzzles.resolve(), a.source.resolve(), a.out.resolve(), a.jobs, a.memory_gb)
    else:
        verify(a.puzzles.resolve(), a.source.resolve(), a.out.resolve())


if __name__ == "__main__":
    main()
