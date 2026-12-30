#!/usr/bin/env python3
"""Frozen same-CPU-budget A/B for the adjacent-target window rewriter.

Arm A: existing v21.6 value-set annealer, ``--cpu --multi-temp --threads 1``,
       10 CPU seconds per puzzle, seed 20261228, from the 131,535 research baseline.
Arm B: local window rewrite of the same baseline under the same 10 CPU s/puzzle
       budget: value-order slices of size 8/6/4 ending at a target; boundary = the
       slice's outside operands (entry values) and its targets / externally used
       values (outputs); the induced mini-puzzle is rebuilt with the existing
       native constructors/optimizers; a shorter snippet is embedded, the whole
       program is re-scheduled and must pass a full replay before acceptance.

Only the unmodified 131,535 baseline is input.  No shift-join, no register
relaxation, one seed.
"""
from __future__ import annotations

import argparse
import concurrent.futures
import csv
import json
import os
import resource
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(ROOT / "research/v22-roadmap"))

from window_rewrite import (load_rows, parse_programs, q_of, windows_for,  # noqa: E402
                            schedule, value_graph)
from algorithms.staged_v19 import _invoke  # noqa: E402
from algorithms.cone_graph import replay  # noqa: E402

BINARY = ROOT / "experiments" / "v21-tools" / "v21_triwalk_pro"
TOOLS_DIR = BINARY.parent
SEED = 20261228
BUDGET = 3.0

# Bounded snippet search inside a window: same strings as V19's stage arguments.
NATIVE = (
    ("refine", 84974, ("8", "16", "1", "0", "0.69", "31", "48"), False),
    ("walk", 334598, ("1260", "1700", "1", "6", "10", "8500", "129"), True),
    ("split", 871730, ("2", "10", "23", "0"), True),
    ("cascade", 41118, ("720", "155", "8", "3", "1", "10", "8000", "115"), True),
)


def child_cpu():
    r = resource.getrusage(resource.RUSAGE_CHILDREN)
    return r.ru_utime + r.ru_stime


def embed(q, g, order, window, mini_program):
    """Embed a mini-puzzle program back into the value graph; replay the whole."""
    W = window["W"]
    qmini = (sorted(window["B"]), sorted(window["O"]), q[2], min(48, q[3]))
    mg, _ = value_graph(qmini, mini_program)
    newg = {v: g[v] for v in g if v not in W}
    for v, d in mg.items():
        if v in newg:
            continue
        newg[v] = d
    order2 = dict(order)
    for i, v in enumerate(mg):
        if v not in order2:
            order2[v] = 10 ** 8 + i
    prog = schedule(q, newg, order2)
    if prog is None:
        return None
    try:
        replay(q, prog)
    except Exception:
        return None
    return prog


def try_window(q, g, order, window):
    """Return a strictly shorter full program obtained from this window."""
    qmini = (sorted(window["B"]), sorted(window["O"]), q[2], min(48, q[3]))
    if len(qmini[0]) > q[3]:
        return None
    gw = {v: g[v] for v in window["W"]}
    orderw = {v: j for j, v in enumerate(sorted(window["W"], key=lambda x: (order[x], x)))}
    mp = schedule(qmini, gw, orderw)
    if mp is None:
        return None
    rowm = dict(id="mini", starting_values=json.dumps(list(qmini[0])),
                targets=json.dumps(list(qmini[1])), value_limit=str(qmini[2]),
                registers=str(qmini[3]))
    for tool, seed, params, reads in NATIVE:
        try:
            r = _invoke(rowm, tool, seed, params, mp if reads else None, reads)
        except Exception:
            continue
        if r is None or len(r) >= len(mp):
            continue
        prog = embed(q, g, order, window, r)
        if prog is not None:
            return prog, tool, len(mp), len(r)
    return None


def window_arm(row, prog, budget=BUDGET):
    """Arm B on one puzzle; return program, ledger."""
    q = q_of(row)
    cur = prog
    start_c = child_cpu()
    start_p = time.process_time()
    tried = 0
    accepted = []
    while child_cpu() - start_c + time.process_time() - start_p < budget:
        g, order = value_graph(q, cur)
        wins = windows_for(cur, q, (8, 6, 4))[2]
        hit = False
        for w in wins:
            if child_cpu() - start_c + time.process_time() - start_p >= budget:
                break
            tried += 1
            r = try_window(q, g, order, w)
            if r is not None:
                newprog, tool, oldlen, newlen = r
                if len(newprog) < len(cur):
                    accepted.append(dict(tool=tool, window=len(w["W"]), old=len(cur),
                                         new=len(newprog)))
                    cur = newprog
                    hit = True
                    break
        if not hit:
            break
    cpu = child_cpu() - start_c + time.process_time() - start_p
    return cur, dict(cpu_seconds=round(cpu, 4), windows_tried=tried, accepts=accepted)


def _window_task(args):
    pid, row, prog = args
    p, info = window_arm(row, prog)
    return pid, p, info


def read_sub(path):
    return {r["id"]: json.loads(r["program"]) for r in csv.DictReader(open(path, newline=""))}


def write_sub(path, ids, progs):
    with open(path, "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["id", "program"])
        for pid in ids:
            w.writerow([pid, json.dumps(progs[pid], separators=(",", ":"))])


def run_v21_arm(ids, puzzles_path, input_path, work, seed=SEED, budget=BUDGET, jobs=8):
    """Arm A: one v21.6 process per shard, --cpu time per puzzle."""
    work.mkdir(parents=True, exist_ok=True)
    shards = [[] for _ in range(jobs)]
    for i, pid in enumerate(ids):
        shards[i % jobs].append(pid)
    env = dict(os.environ)
    env["DYLD_LIBRARY_PATH"] = str(TOOLS_DIR) + ":" + env.get("DYLD_LIBRARY_PATH", "")
    env["LD_LIBRARY_PATH"] = str(TOOLS_DIR) + ":" + env.get("LD_LIBRARY_PATH", "")
    env["OMP_NUM_THREADS"] = "1"
    before = child_cpu()
    wall0 = time.time()

    def one(k, shard):
        idsf = work / f"ids-{k:02d}.txt"
        outf = work / f"out-{k:02d}.csv"
        logf = work / f"log-{k:02d}.txt"
        idsf.write_text("\n".join(shard) + "\n")
        cmd = [str(BINARY), "--puzzles", str(puzzles_path), "--in-csv", str(input_path),
               "--ids-file", str(idsf), "--out-csv", str(outf), "--time", str(budget),
               "--seed", str(seed), "--threads", "1", "--cpu", "--multi-temp"]
        with logf.open("w") as log:
            r = subprocess.run(cmd, env=env, stdout=log, stderr=subprocess.STDOUT,
                               timeout=budget * len(shard) + 300)
        if r.returncode:
            raise RuntimeError(f"shard {k} rc={r.returncode}")
        return outf

    base = read_sub(input_path)
    with concurrent.futures.ThreadPoolExecutor(max_workers=len(shards)) as ex:
        outs = list(ex.map(lambda kv: one(*kv), enumerate(shards)))
    cpu = child_cpu() - before
    merged = {}
    seen = set()
    for outf in outs:
        for pid, prog in read_sub(outf).items():
            seen.add(pid)
            if pid not in base:
                raise RuntimeError("unexpected id")
            try:
                replay(q_of(rowmap_for(pid)), prog)
            except Exception:
                continue
            if len(prog) < len(merged.get(pid, base[pid])):
                merged[pid] = prog
    result = {pid: merged.get(pid, base[pid]) for pid in ids}
    return result, dict(cpu_seconds=round(cpu, 3), wall_seconds=round(time.time() - wall0, 1),
                        seen=len(seen), shard_outputs=[str(x) for x in outs])


_ROWS = None


def rowmap_for(pid):
    global _ROWS
    if _ROWS is None:
        _ROWS = load_rows(str(ROOT / "data" / "puzzles.csv"))
    return _ROWS[pid]


def dual_validate(puzzles_path, csv_path, report_prefix):
    """Run src/verify.py and the BigInt replay; save JSON receipts."""
    py = json.loads(subprocess.check_output(
        [sys.executable, str(ROOT / "src" / "verify.py"), str(puzzles_path), str(csv_path)],
        text=True))
    js_text = subprocess.check_output(
        ["node", str(ROOT / "research" / "joint-search" / "replay.cjs"),
         str(puzzles_path), str(csv_path)], text=True)
    js = json.loads(js_text)
    Path(str(report_prefix) + ".python.json").write_text(json.dumps(py, indent=2) + "\n")
    Path(str(report_prefix) + ".bigint.json").write_text(json.dumps(js, indent=2) + "\n")
    ok = (py["puzzles"] == py["validated"] == js["validated"] and
          all(js.get(k) == v for k, v in py.items()))
    return py, js, bool(ok)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("stage", choices=("dev", "holdout"))
    ap.add_argument("--outdir", required=True)
    ap.add_argument("--jobs", type=int, default=8)
    a = ap.parse_args()
    stage_dir = Path(a.outdir)
    stage_dir.mkdir(parents=True, exist_ok=True)
    cohort = json.loads((HERE / "cohorts.json").read_text())
    ids = cohort[a.stage]
    rows = load_rows(str(ROOT / "data" / "puzzles.csv"))
    base = parse_programs(str(ROOT / "experiments/merged-best-131535.csv"))
    pz = ROOT / "research/v22-roadmap" / f"{a.stage}_puzzles.csv"
    inp = stage_dir / "input.csv"
    write_sub(inp, ids, {i: base[i] for i in ids})

    # Arm A (v21.6, --cpu)
    a_out, a_info = run_v21_arm(ids, pz, inp, stage_dir / "A-work", jobs=a.jobs)
    write_sub(stage_dir / "A.csv", ids, a_out)

    # Arm B (window rewrite)
    t0 = time.time()
    b_out = {}
    b_info = {}
    with concurrent.futures.ProcessPoolExecutor(max_workers=a.jobs) as ex:
        for pid, prog, info in ex.map(_window_task, [(i, rows[i], base[i]) for i in ids]):
            b_out[pid] = prog
            b_info[pid] = info
    write_sub(stage_dir / "B.csv", ids, b_out)

    per = []
    for pid in ids:
        per.append(dict(id=pid, baseline=len(base[pid]), A=len(a_out[pid]), B=len(b_out[pid]),
                        saved_A=len(base[pid]) - len(a_out[pid]),
                        saved_B=len(base[pid]) - len(b_out[pid]),
                        A_minus_B=len(a_out[pid]) - len(b_out[pid]),
                        window=dict(cpu_seconds=b_info[pid]["cpu_seconds"],
                                    windows_tried=b_info[pid]["windows_tried"],
                                    accepts=b_info[pid]["accepts"])))
    pyA, jsA, okA = dual_validate(pz, stage_dir / "A.csv", stage_dir / "A")
    pyB, jsB, okB = dual_validate(pz, stage_dir / "B.csv", stage_dir / "B")
    summary = dict(
        stage=a.stage, n=len(ids), seed=SEED, budget_cpu_seconds=BUDGET,
        baseline_score=sum(len(base[i]) for i in ids),
        A_score=sum(len(a_out[i]) for i in ids),
        B_score=sum(len(b_out[i]) for i in ids),
        saved_A=sum(len(base[i]) - len(a_out[i]) for i in ids),
        saved_B=sum(len(base[i]) - len(b_out[i]) for i in ids),
        sum_A_minus_B=sum(len(a_out[i]) - len(b_out[i]) for i in ids),
        wins=sum(len(a_out[i]) > len(b_out[i]) for i in ids),
        losses=sum(len(a_out[i]) < len(b_out[i]) for i in ids),
        ties=sum(len(a_out[i]) == len(b_out[i]) for i in ids),
        A_cpu=a_info["cpu_seconds"],
        B_cpu=round(sum(b_info[i]["cpu_seconds"] for i in ids), 3),
        A_wall=a_info["wall_seconds"],
        B_wall=round(time.time() - t0, 1),
        windows_tried=sum(b_info[i]["windows_tried"] for i in ids),
        window_accepts=sum(len(b_info[i]["accepts"]) for i in ids),
        validation=dict(A=dict(python=pyA, bigint=jsA, equal=okA),
                        B=dict(python=pyB, bigint=jsB, equal=okB)),
        per=per,
    )
    (stage_dir / "summary.json").write_text(json.dumps(summary, indent=2) + "\n")
    print(json.dumps({k: v for k, v in summary.items() if k not in ("per", "validation")},
                     indent=2))


if __name__ == "__main__":
    main()
