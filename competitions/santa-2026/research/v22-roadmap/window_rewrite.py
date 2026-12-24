#!/usr/bin/env python3
"""Minimal prototype: rewrite a small window of a legal program across adjacent targets.

A window is a contiguous span of the value-graph's first-definition order that
ends at a target node.  Its boundary values (operands produced outside the
window == entry values) are kept; its outputs (targets or values read outside
the window) must still be produced.  The same puzzle semantics and 48-register
limit apply; the replacement is only accepted after a full replay and a strict
length decrease.  Inside the window we call the existing v21.6 value-set
annealer on the induced mini-puzzle with a bounded CPU budget.
"""
from __future__ import annotations

import csv
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))
from algorithms.cone_graph import graph as value_graph, schedule, replay

TOOLS = ROOT / "experiments" / "v21-tools"
BINARY = TOOLS / "v21_triwalk_pro"


def load_rows(path):
    return {r["id"]: r for r in csv.DictReader(open(path, newline=""))}


def parse_programs(path):
    return {r["id"]: json.loads(r["program"]) for r in csv.DictReader(open(path, newline=""))}


def q_of(row):
    return (json.loads(row["starting_values"]), json.loads(row["targets"]),
            int(row["value_limit"]), int(row["registers"]))


def windows_for(p, q, window_sizes=(8, 6, 4), limit_windows=40):
    """Return candidate boundary descriptions for a legal program (deterministic)."""
    g, order = value_graph(q, p)
    targets = set(q[1])
    by_order = sorted(g, key=lambda v: (order[v], v))
    out = []
    for w in window_sizes:
        for end in range(w - 1, len(by_order)):
            span = by_order[end - w + 1:end + 1]
            if span[-1] not in targets:
                continue
            W = set(span)
            # outputs: targets in W, or values in W consumed by a node outside W
            O = {v for v in W if v in targets}
            for v in W:
                for u, (op, a, b) in g.items():
                    if u not in W and (a == v or b == v):
                        O.add(v)
            B = set()
            for v in W:
                op, a, b = g[v]
                if a not in W: B.add(a)
                if b not in W: B.add(b)
            out.append(dict(end=end, w=w, W=W, O=O, B=B))
    # deterministic preference: larger w first? keep stable ordering by end then w
    return g, order, out


def run_v21_mini(qmini, mini_program, pid, seed, time_s, workdir):
    """Call the existing annealer on a mini puzzle; return its output program."""
    workdir = Path(workdir)
    workdir.mkdir(parents=True, exist_ok=True)
    pz = workdir / "puzzle.csv"
    inp = workdir / "in.csv"
    out = workdir / "out.csv"
    ids = workdir / "ids.txt"
    with pz.open("w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["id", "starting_values", "targets", "value_limit", "registers"])
        w.writerow([pid, json.dumps(list(qmini[0])), json.dumps(list(qmini[1])),
                    str(qmini[2]), str(qmini[3])])
    with inp.open("w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["id", "program"])
        w.writerow([pid, json.dumps(mini_program, separators=(",", ":"))])
    ids.write_text(pid + "\n")
    env = dict(os.environ)
    env["DYLD_LIBRARY_PATH"] = str(TOOLS) + ":" + env.get("DYLD_LIBRARY_PATH", "")
    env["LD_LIBRARY_PATH"] = str(TOOLS) + ":" + env.get("LD_LIBRARY_PATH", "")
    env["OMP_NUM_THREADS"] = "1"
    cmd = [str(BINARY), "--puzzles", str(pz), "--in-csv", str(inp),
           "--ids-file", str(ids), "--out-csv", str(out), "--time", str(time_s),
           "--seed", str(seed), "--threads", "1", "--cpu", "--multi-temp"]
    proc = subprocess.run(cmd, env=env, capture_output=True, text=True, timeout=max(30, time_s*20))
    if proc.returncode != 0 or not out.exists():
        return None
    rows = list(csv.DictReader(out.open(newline="")))
    if not rows:
        return None
    return json.loads(rows[0]["program"])


def try_window(q, g, order, window, seed, time_s, workdir):
    """Try to replace one window; return new program or None."""
    W = window["W"]; O = window["O"]; B = window["B"]
    if len(B) > 48 or not O:
        return None
    qmini = (sorted(B), sorted(O), q[2], min(48, q[3]))
    gw = {v: g[v] for v in W}
    orderw = {v: i for i, v in enumerate(sorted(W, key=lambda x: (order[x], x)))}
    mini_prog = schedule(qmini, gw, orderw)
    if mini_prog is None:
        return None
    out = run_v21_mini(qmini, mini_prog, "W", seed, time_s, workdir)
    if not out or len(out) >= len(mini_prog):
        return None
    mg, morder = value_graph(qmini, out)
    newg = {v: g[v] for v in g if v not in W}
    for v, d in mg.items():
        if v in newg:
            if newg[v] != d:
                return None
        else:
            newg[v] = d
    order2 = dict(order)
    for v in mg:
        if v not in order2:
            order2[v] = 10**8
    prog = schedule(q, newg, order2)
    if prog is None or len(prog) >= len(schedule(q, g, order)):
        return None
    try:
        replay(q, prog)
    except Exception:
        return None
    return prog


if __name__ == "__main__":
    import argparse, time
    ap = argparse.ArgumentParser()
    ap.add_argument("puzzles")
    ap.add_argument("input")
    ap.add_argument("--ids", nargs="+")
    ap.add_argument("--time", type=float, default=0.2)
    ap.add_argument("--seed", type=int, default=20261228)
    ap.add_argument("--window-sizes", default="8,6,4")
    ap.add_argument("--limit-windows", type=int, default=40)
    ap.add_argument("--workdir", default="/tmp/v22-window")
    a = ap.parse_args()
    rows = load_rows(a.puzzles); progs = parse_programs(a.input)
    sizes = tuple(int(x) for x in a.window_sizes.split(","))
    for pid in a.ids or list(rows)[:3]:
        q = q_of(rows[pid]); p = progs[pid]
        gg, order, wins = windows_for(p, q, sizes, a.limit_windows)
        print(pid, "len", len(p), "nodes", len(gg), "windows", len(wins), flush=True)
        tried = 0
        for w in wins[:a.limit_windows]:
            r = try_window(q, gg, order, w, a.seed, a.time, Path(a.workdir))
            tried += 1
            if r is not None:
                print("  improved", len(p), "->", len(r), "w", w["w"], "O", len(w["O"]), "B", len(w["B"]))
                p = r; gg, order = value_graph(q, p); break
        print("  final", len(p), "tried", tried)
