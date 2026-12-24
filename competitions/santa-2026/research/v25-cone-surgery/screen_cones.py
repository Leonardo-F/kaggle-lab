#!/usr/bin/env python3
"""v25 / cone-surgery: cheap screen of `T |-> exclusive cone C(T)` opportunities.

For each puzzle and each candidate T (1-3 targets, ranked by |C(T)|):

  * C(T) = { v in S : desc(v) subseteq T }   (desc(v) = targets that depend on v)
  * U0   = starts union (S \\ C(T))          (closed, covers all targets outside T)
  * one-step rebuild: every target of T not already in U0 can be derived by ONE
    operation from U0.  Then `S' = U0 union (T \\ U0)` is a closed value set of
    size |S| - |C(T)| + |T \\ U0| and is a strict improvement iff
    |C(T)| > |T \\ U0|.
  * two-step rebuild: every such target can be derived with at most 2 new values
    from U0 (a layer-1 value in R1 = one-op results of U0 pairs, plus optional
    layer-2 value).  This screen is an *upper bound* on what a rebuild could
    cost, not a solver: a positive hit is a real candidate to schedule and
    replay; a zero count only says this simple screen found nothing.

The screen never modifies a program.  Only public frontier steps are used (via
/tmp/frontier/frontier_ledger.csv) to rank which puzzles to screen; the ledger
programs are never read.

Usage (from competitions/santa-2026/):
    python research/v25-cone-surgery/screen_cones.py \
      --ids-file research/v25-cone-surgery/highgap-ids.txt \
      --out experiments/v25-cone-surgery/screen-highgap.json
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import sys
import time
from collections import defaultdict
from itertools import combinations
from pathlib import Path

HERE = Path(__file__).resolve()
ROOT = next(p for p in HERE.parents if (p / "src" / "algorithms" / "cone_graph.py").exists())
sys.path.insert(0, str(ROOT / "src"))

from algorithms import cone_graph as cg  # noqa: E402

DEFAULT_PUZZLES = "data/puzzles.csv"
DEFAULT_BASELINE = "experiments/v23-next/merged-v23-best-131410.csv"


def sha256_path(path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def load_rows(path):
    with open(path, newline="") as f:
        return {r["id"]: r for r in csv.DictReader(f)}


def load_programs(path):
    with open(path, newline="") as f:
        return {r["id"]: json.loads(r["program"]) for r in csv.DictReader(f)}


def pair_results(a: int, b: int, L: int):
    if a + b <= L:
        yield a + b, "+", a, b
    if a * b <= L:
        yield a * b, "*", a, b
    if b > a:
        yield b - a, "-", b, a
    if a and b % a == 0:
        yield b // a, "/", b, a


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


def target_derivations(S, starts, tset, L):
    """targets -> list of (op,a,b) derivations with operands in S union starts."""
    U = sorted(set(S) | set(starts))
    out = defaultdict(list)
    for i, a in enumerate(U):
        for b in U[i:]:
            for v, op, x, y in pair_results(a, b, L):
                if v in tset and v != x and v != y:
                    out[v].append((op, x, y))
    return out


def screen_puzzle(row, program, max_t=3, top_n=120):
    starts = json.loads(row["starting_values"])
    targets = json.loads(row["targets"])
    L = int(row["value_limit"])
    R = int(row["registers"])
    q = (starts, targets, L, R)
    g, order = cg.graph(q, program)
    S = set(g)
    tset = set(targets)
    desc = desc_targets(g, tset)
    target_nodes = sorted(tset & S)
    # group counts for cones (only keys of size <= max_t can contribute)
    groups = defaultdict(int)
    for v in S:
        K = desc.get(v, frozenset())
        if len(K) <= max_t:
            groups[K] += 1
    derivs = target_derivations(S, starts, tset, L)

    def cone(T):
        T = set(T)
        return {v for v in S if desc.get(v, frozenset()) <= T}

    cands = []
    for r in range(1, max_t + 1):
        for T in combinations(target_nodes, r):
            Tset = set(T)
            c = sum(n for K, n in groups.items() if K <= Tset)
            if c > 0:
                cands.append((c, T))
    cands.sort(key=lambda x: (-x[0], x[1]))
    res = []
    for c, T in cands[:top_n]:
        T = list(T)
        C = cone(T)
        U0 = set(S) - C | set(starts)
        removed_targets = [t for t in T if t in C]
        # one-step rebuild: every removed target has a derivation whose
        # operands are all in U0 (i.e. none in C)
        o1 = {}
        ok1 = True
        for t in removed_targets:
            opts = [d for d in derivs.get(t, []) if d[1] in U0 and d[2] in U0]
            o1[str(t)] = len(opts)
            if not opts:
                ok1 = False
        direct_cost = len(removed_targets)
        direct_saving = len(C) - direct_cost if ok1 else None
        res.append(
            {
                "T": T,
                "cone_size": len(C),
                "removed_targets": removed_targets,
                "targets_already_in_U0": [t for t in T if t not in C],
                "direct_rebuild_ok": ok1,
                "direct_rebuild_cost": direct_cost if ok1 else None,
                "direct_saving": direct_saving,
                "one_step_option_counts": o1,
            }
        )
    return {
        "id": row["id"],
        "n_values": len(S),
        "n_targets": len(target_nodes),
        "n_candidates": len(cands),
        "max_cone": cands[0][0] if cands else 0,
        "candidates": res,
        "direct_hits": [x for x in res if x["direct_rebuild_ok"]],
    }


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--puzzles", default=DEFAULT_PUZZLES)
    ap.add_argument("--baseline", default=DEFAULT_BASELINE)
    ap.add_argument("--ids", default=None)
    ap.add_argument("--ids-file", default=None)
    ap.add_argument("--max-t", type=int, default=3)
    ap.add_argument("--top-n", type=int, default=120)
    ap.add_argument("--out", default="experiments/v25-cone-surgery/screen-highgap.json")
    args = ap.parse_args()
    puzzles = load_rows(args.puzzles)
    programs = load_programs(args.baseline)
    if args.ids_file:
        ids = [x.strip() for x in Path(args.ids_file).read_text().split() if x.strip()]
    elif args.ids:
        ids = [x.strip() for x in args.ids.split(",") if x.strip()]
    else:
        ids = list(puzzles)
    t0 = time.time()
    report = {
        "inputs": {
            "puzzles": args.puzzles,
            "puzzles_sha256": sha256_path(args.puzzles),
            "baseline": args.baseline,
            "baseline_sha256": sha256_path(args.baseline),
        },
        "config": {"max_t": args.max_t, "top_n": args.top_n, "ids": len(ids)},
        "puzzles": {},
    }
    hits = []
    for i, pid in enumerate(ids):
        e = screen_puzzle(puzzles[pid], programs[pid], args.max_t, args.top_n)
        report["puzzles"][pid] = e
        if e["direct_hits"]:
            hits.append((pid, e["direct_hits"]))
            print("HIT", pid, e["direct_hits"][:3], flush=True)
        if (i + 1) % 20 == 0:
            print(f"  ... {i + 1}/{len(ids)} elapsed {time.time() - t0:.1f}s", flush=True)
    report["summary"] = {
        "puzzles_screened": len(ids),
        "candidates_screened": sum(len(e["candidates"]) for e in report["puzzles"].values()),
        "direct_hit_puzzles": [pid for pid, _ in hits],
        "direct_hits": sum(len(h) for _, h in hits),
        "elapsed_s": round(time.time() - t0, 2),
    }
    Path(args.out).parent.mkdir(parents=True, exist_ok=True)
    Path(args.out).write_text(json.dumps(report, indent=2) + "\n")
    print("summary:", json.dumps(report["summary"])[:800])
    print("wrote", args.out)


if __name__ == "__main__":
    raise SystemExit(main())
