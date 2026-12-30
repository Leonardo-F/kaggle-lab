#!/usr/bin/env python3
"""v25 / cone-surgery: v21 annealer on a mini puzzle for a cone rebuild.

For a target subset T with exclusive cone C(T) and remaining U0, build a *mini
puzzle*:

    starting_values = leaves = { u in U0 : u is an operand of a C(T) value }
    targets         = T
    value_limit     = L, registers = 48
    input program   = C(T) in baseline definition order, operands re-indexed to
                      leaves + earlier cone values (len = |C(T)|)

Running the v21.6 value-set annealer (`experiments/v21-tools/v21_triwalk_pro`)
on this mini puzzle searches for a value set of size < |C(T)| rebuilt from the
same leaf values.  A shorter output would be a strict-improvement candidate:
its new values can be translated back to a value graph, merged with U0, then
scheduled with `cone_graph.schedule` and replayed.  This script only reports
the annealer result (`out_len < in_len`); it never treats an unscheduled result
as accepted.

Usage (from competitions/santa-2026/):
    python research/v25-cone-surgery/mini_surgery.py \
      --survey experiments/v25-cone-surgery/cone-survey.json \
      --top 1 --singles 1 --time 30 \
      --out experiments/v25-cone-surgery/mini-batch-5.json
"""
from __future__ import annotations

import argparse
import csv
import json
import os
import subprocess
import sys
import time
from collections import defaultdict
from pathlib import Path

HERE = Path(__file__).resolve()
ROOT = next(p for p in HERE.parents if (p / "src" / "algorithms" / "cone_graph.py").exists())
sys.path.insert(0, str(ROOT / "src"))

from algorithms import cone_graph as cg  # noqa: E402

BINARY = ROOT / "experiments" / "v21-tools" / "v21_triwalk_pro"
DEFAULT_PUZZLES = "data/puzzles.csv"
DEFAULT_BASELINE = "experiments/v23-next/merged-v23-best-131410.csv"


def desc_targets(g, targets):
    desc = defaultdict(set)
    for t in targets:
        seen = set()
        stack = [t]
        while stack:
            v = stack.pop()
            if v in seen:
                continue
            seen.add(v)
            if v in g:
                for u in g[v][1:]:
                    if u not in seen:
                        stack.append(u)
        for v in seen:
            if v in g:
                desc[v].add(t)
    return {v: frozenset(s) for v, s in desc.items()}


def build_mini(row, program, T):
    starts = json.loads(row["starting_values"])
    targets = json.loads(row["targets"])
    L = int(row["value_limit"])
    R = int(row["registers"])
    q = (starts, targets, L, R)
    g, order = cg.graph(q, program)
    desc = desc_targets(g, targets)
    Tset = set(T)
    C = {v for v in g if desc.get(v, frozenset()) <= Tset}
    Corder = sorted(C, key=lambda v: order[v])
    leaves = set()
    for v in C:
        _op, x, y = g[v]
        for u in (x, y):
            if u not in C:
                leaves.add(u)
    U0 = (set(g) - C) | set(starts)
    assert leaves <= U0, "cone operand outside U0"
    leaves = sorted(leaves)
    if len(leaves) + len(C) > 48:
        return None, f"leaves({len(leaves)})+cone({len(C)}) > 48 registers"
    lmap = {v: i for i, v in enumerate(leaves)}
    regmap = dict(lmap)
    mini = []
    for i, v in enumerate(Corder):
        op, x, y = g[v]
        a, b = regmap[x], regmap[y]
        d = len(leaves) + i
        regmap[v] = d
        mini.append([op, a, b, d])
    mq = (leaves, list(T), L, 48)
    cg.replay(mq, mini)
    return {"leaves": leaves, "cone": Corder, "mini": mini, "q": mq, "C": C}, None


def run_v21(workdir, mid, leaves, T, mini, L, t, seed, multi=True):
    workdir.mkdir(parents=True, exist_ok=True)
    with open(workdir / "puzzles.csv", "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["id", "starting_values", "targets", "value_limit", "registers"])
        w.writerow([mid, json.dumps(leaves), json.dumps(T), L, 48])
    with open(workdir / "input.csv", "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["id", "program"])
        w.writerow([mid, json.dumps(mini)])
    (workdir / "ids.txt").write_text(mid + "\n")
    env = os.environ.copy()
    tools = str(ROOT / "experiments" / "v21-tools")
    env["DYLD_LIBRARY_PATH"] = tools + ":" + env.get("DYLD_LIBRARY_PATH", "")
    env["LD_LIBRARY_PATH"] = tools + ":" + env.get("LD_LIBRARY_PATH", "")
    env["OMP_NUM_THREADS"] = "1"
    cmd = [
        str(BINARY), "--puzzles", str(workdir / "puzzles.csv"), "--in-csv", str(workdir / "input.csv"),
        "--ids-file", str(workdir / "ids.txt"), "--out-csv", str(workdir / "out.csv"),
        "--time", str(t), "--seed", str(seed), "--threads", "1",
    ]
    if multi:
        cmd.append("--multi-temp")
    p = subprocess.run(cmd, env=env, capture_output=True, text=True, cwd=str(ROOT))
    if p.returncode != 0:
        return None, p.stderr[-500:]
    out = {r["id"]: json.loads(r["program"]) for r in csv.DictReader(open(workdir / "out.csv"))}
    return out[mid], None


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--survey", default="experiments/v25-cone-surgery/cone-survey.json")
    ap.add_argument("--screen", default="experiments/v25-cone-surgery/screen-5-all.json")
    ap.add_argument("--puzzles", default=DEFAULT_PUZZLES)
    ap.add_argument("--baseline", default=DEFAULT_BASELINE)
    ap.add_argument("--top", type=int, default=1, help="triple cones per puzzle")
    ap.add_argument("--singles", type=int, default=1, help="single-target cones per puzzle")
    ap.add_argument("--time", type=float, default=30.0)
    ap.add_argument("--seed", type=int, default=20261224)
    ap.add_argument("--out", default="experiments/v25-cone-surgery/mini-batch-5.json")
    args = ap.parse_args()

    survey = json.loads(Path(args.survey).read_text())
    screen = json.loads(Path(args.screen).read_text()) if Path(args.screen).exists() else None
    with open(args.puzzles, newline="") as f:
        puzzles = {r["id"]: r for r in csv.DictReader(f)}
    with open(args.baseline, newline="") as f:
        programs = {r["id"]: json.loads(r["program"]) for r in csv.DictReader(f)}
    workroot = Path("experiments/v25-cone-surgery/mini-runs")
    report = {"config": {"top": args.top, "singles": args.singles, "time": args.time, "seed": args.seed}, "cases": {}}
    t0 = time.time()
    for pid, e in survey["puzzles"].items():
        cases = []
        picks = []
        # top triple cones from the cone survey (top_candidates are ranked by cone size)
        triples = [c["T"] for c in e["top_candidates"] if len(c["T"]) == 3][: args.top]
        picks.extend(("triple", T) for T in triples)
        # best single-target cones: use the per-target desc group sizes
        # (rebuild by scanning top_candidates for size-1 entries)
        if screen is not None:
            sc = [c for c in screen["puzzles"][pid]["candidates"] if len(c["T"]) == 1]
            sc.sort(key=lambda c: (-c["cone_size"], c["T"]))
            singles = [c["T"] for c in sc[: args.singles]]
            picks.extend(("single", T) for T in singles)
        for kind, T in picks:
            built, err = build_mini(puzzles[pid], programs[pid], T)
            if built is None:
                cases.append({"kind": kind, "T": T, "error": err})
                print(f"{pid} {kind} build failed: {err}", flush=True)
                continue
            mid = f"mini_{pid}_{kind}_{len(cases)}"
            wd = workroot / mid
            prog, err = run_v21(wd, mid, built["leaves"], T, built["mini"], int(puzzles[pid]["value_limit"]), args.time, args.seed)
            if prog is None:
                cases.append({"kind": kind, "T": T, "error": err})
                print(f"{pid} {kind} v21 failed: {err[:200]}", flush=True)
                continue
            rec = {
                "kind": kind,
                "T": T,
                "input_len": len(built["mini"]),
                "out_len": len(prog),
                "improved": len(prog) < len(built["mini"]),
                "leaves": len(built["leaves"]),
                "out_program": prog,
            }
            cases.append(rec)
            print(f"{pid} {kind} T={T}: {rec['input_len']} -> {rec['out_len']} improved={rec['improved']}", flush=True)
        report["cases"][pid] = cases
        print(f"  [{pid} done] elapsed={time.time() - t0:.0f}s", flush=True)
    report["summary"] = {
        "cases": sum(len(v) for v in report["cases"].values()),
        "improved": sum(1 for cs in report["cases"].values() for c in cs if c.get("improved")),
        "elapsed_s": round(time.time() - t0, 1),
    }
    Path(args.out).parent.mkdir(parents=True, exist_ok=True)
    Path(args.out).write_text(json.dumps(report, indent=2) + "\n")
    print("summary:", json.dumps(report["summary"]))
    print("wrote", args.out)


if __name__ == "__main__":
    raise SystemExit(main())
