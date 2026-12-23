#!/usr/bin/env python3
"""v25 / cone-surgery: local exact MILP over a "shortcut universe" for C(T).

After removing the exclusive cone C(T) of a target subset T, the remaining
U0 = starts union (S \\ C(T)) is closed and covers all other targets.  Rebuilding
T with new values needs a set N of new values (targets in C(T) count as new too)
such that:

    every v in N has a derivation from U0 union N,
    every removed target t in T is in N,
    |N| < |C(T)|                          (strict improvement).

Two-step screening (screen_twostep.py) only lets each *removed target's last
step* use layer-1 values R1.  The local MILP also allows replacing intermediates
anywhere in C(T) by layer-1 values.  Universe:

    U = U0  union  C(T)  union  P

where P is the set of R1 values that occur in a <=2-step derivation (operands in
U0 union R1) of ANY c in C(T) (so P is a "shortcut pool" for the cone nodes).
U0 values are free (already selected, objective 0); x_v for v in C(T) union P
costs 1.  All derivations among U are allowed (not only the parent program's
edges).  This is the same x_v / z_d / level-l MILP as
research/v24-union-exact/union_exact.py, adapted to a free U0 and cost on the
surgery candidates.

Usage (from competitions/santa-2026/):
    python research/v25-cone-surgery/local_milp.py --id scored_0729 \
      --T 193103735206698863,241512523431645633,764650928919770520 \
      --time-limit 120 --out experiments/v25-cone-surgery/local-0729-tri.json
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

import numpy as np
from scipy.optimize import Bounds, LinearConstraint, milp
from scipy.sparse import coo_matrix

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


def layer1(U0, L):
    """R1 = one-op results of U0 pairs (not in U0). Returns dict value->[derivs]."""
    U = sorted(U0)
    deriv = defaultdict(list)
    for i, a in enumerate(U):
        for b in U[i:]:
            for v, op, x, y in pair_results(a, b, L):
                if v not in U0:
                    deriv[v].append((op, x, y))
    return deriv


def find_shortcut_pool(C, U0, R1, L):
    """P = R1 values used by a <=2-step derivation of some c in C from U0 union R1.

    Also returns direct1 = {c in C : c in R1} and per-c counts.
    """
    P = set()
    direct = sorted(c for c in C if c in R1)
    per_c = {}
    for c in C:
        if c in R1:
            per_c[c] = {"direct": True, "u0_r1": 0, "r1_r1": 0}
            continue
        n01 = 0
        n11 = 0
        # one operand in U0, other in R1
        for u in U0:
            for w in (
                c - u,
                u - c,
                c + u,
                (c // u) if u and c % u == 0 else 0,
                (u // c) if c and u % c == 0 else 0,
                c * u if c * u <= L else 0,
            ):
                if w and w in R1:
                    n01 += 1
                    P.add(w)
        # both operands in R1
        for w1 in R1:
            cw = (
                c - w1,
                w1 - c,
                c + w1,
                (c // w1) if w1 and c % w1 == 0 else 0,
                (w1 // c) if c and w1 % c == 0 else 0,
                c * w1 if c * w1 <= L else 0,
            )
            for w2 in cw:
                if w2 and w2 in R1:
                    n11 += 1
                    P.add(w1)
                    P.add(w2)
        per_c[c] = {"direct": False, "u0_r1": n01, "r1_r1": n11}
    return P, direct, per_c


# --------------------------------------------------------------------------- #
# MILP build for the shortcut universe
# --------------------------------------------------------------------------- #
def build_model(q, C, P, U0, L, strict_bound=None):
    """x_v (v in C union P) + z_d derivations among U=U0 union C union P."""
    starts = set(q[0])
    targets = set(q[1])
    free = set(U0)  # U0 includes starts (and all S\\C)
    pool = sorted(set(C) | set(P))
    allv = sorted(free | set(pool))
    # derivations v=op(a,b) with a<=b in allv, v in pool, v != a,b
    derivs = []  # (v, op, a, b)
    for i, a in enumerate(allv):
        for b in allv[i:]:
            for v, op, x, y in pair_results(a, b, L):
                if v in pool and v != x and v != y:
                    derivs.append((v, op, x, y))
    # index
    nx = len(pool)
    xidx = {v: i for i, v in enumerate(pool)}
    by = defaultdict(list)
    for k, (v, op, a, b) in enumerate(derivs):
        by[v].append(k)
    nz = len(derivs)
    lx = {v: nx + nz + i for i, v in enumerate(pool)}
    nvar = nx + nz + nx
    M = nx + 1
    rows, cols, data, lo, hi = [], [], [], [], []

    def add(coefs, lb, ub):
        r = len(lo)
        for i, val in coefs:
            if val:
                rows.append(r)
                cols.append(i)
                data.append(float(val))
        lo.append(lb)
        hi.append(ub)

    for v in pool:
        zs = by.get(v, [])
        add([(xidx[v], 1.0)] + [(nx + k, -1.0) for k in zs], -np.inf, 0.0)
        add([(nx + k, 1.0) for k in zs] + [(xidx[v], -1.0)], -np.inf, 0.0)
    for k, (v, op, a, b) in enumerate(derivs):
        zi = nx + k
        add([(zi, 1.0), (xidx[v], -1.0)], -np.inf, 0.0)
        for u in (a, b) if a != b else (a,):
            if u in xidx:
                add([(zi, 1.0), (xidx[u], -1.0)], -np.inf, 0.0)
                add([(lx[v], 1.0), (lx[u], -1.0), (zi, -M)], 1.0 - M, np.inf)
            # operand in U0/starts: always available, no level constraint
    for t in sorted(targets & set(pool)):
        add([(xidx[t], 1.0)], 1.0, 1.0)
    if strict_bound is not None:
        add([(i, 1.0) for i in range(nx)], -np.inf, float(strict_bound))

    A = coo_matrix((data, (rows, cols)), shape=(len(lo), nvar)).tocsr()
    c = np.zeros(nvar)
    c[:nx] = 1.0
    integ = np.zeros(nvar, dtype=np.uint8)
    integ[: nx + nz] = 1
    lbv = np.zeros(nvar)
    ubv = np.concatenate([np.ones(nx + nz), np.full(nx, float(nx))])
    return {
        "pool": pool,
        "xidx": xidx,
        "lx": lx,
        "derivs": derivs,
        "by": by,
        "nx": nx,
        "nz": nz,
        "nvar": nvar,
        "rows": len(lo),
        "A": A,
        "c": c,
        "integrality": integ,
        "bounds": Bounds(lbv, ubv),
        "constraints": LinearConstraint(A, np.asarray(lo), np.asarray(hi)),
    }


def extract(q, model, xv, zv, lvals):
    """Turn MILP solution into a value graph + program (or error string)."""
    starts, targets, L, R = q
    pool = model["pool"]
    xidx = model["xidx"]
    derivs = model["derivs"]
    by = model["by"]
    sel = [v for v in pool if xv[xidx[v]] > 0.5]
    selset = set(sel)
    chosen = {}
    for v in sel:
        ks = [k for k in by.get(v, []) if zv[k] > 0.5]
        if not ks:
            return None, f"selected {v} has no selected derivation"
        # prefer derivation with smallest max level
        def key(k):
            _, _, a, b = derivs[k]
            return (max(lvals.get(a, 0.0), lvals.get(b, 0.0)), k)
        chosen[v] = min(ks, key=key)
    # selected derivations must have operands in starts union U0 union sel
    base = set(q[0]) | (set(q[0]) | set())  # placeholder
    # rebuild full g: U0 values keep baseline derivations (passed in separately)
    return {"sel": sel, "chosen": {v: derivs[k] for v, k in chosen.items()}}, None


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--puzzles", default=DEFAULT_PUZZLES)
    ap.add_argument("--baseline", default=DEFAULT_BASELINE)
    ap.add_argument("--id", default="scored_0729")
    ap.add_argument("--T", default=None, help="comma list of target values")
    ap.add_argument("--time-limit", type=float, default=120.0)
    ap.add_argument("--strict-bound", action="store_true")
    ap.add_argument("--out", default="experiments/v25-cone-surgery/local-milp.json")
    args = ap.parse_args()
    puzzles = load_rows(args.puzzles)
    programs = load_programs(args.baseline)
    row = puzzles[args.id]
    prog = programs[args.id]
    starts = json.loads(row["starting_values"])
    targets = json.loads(row["targets"])
    L = int(row["value_limit"])
    R = int(row["registers"])
    q = (starts, targets, L, R)
    g, order = cg.graph(q, prog)
    desc = desc_targets(g, targets)
    S = set(g)
    T = [int(x) for x in args.T.split(",")] if args.T else targets[:1]
    Tset = set(T)
    C = {v for v in S if desc.get(v, frozenset()) <= Tset}
    U0 = (S - C) | set(starts)

    t0 = time.time()
    deriv0 = layer1(U0, L)
    R1 = set(deriv0)
    P, direct, per_c = find_shortcut_pool(C, U0, R1, L)
    print(
        f"{args.id}: |S|={len(S)} |T|={len(T)} |C|={len(C)} |U0|={len(U0)} |R1|={len(R1)} "
        f"|P|={len(P)} direct_in_R1={len(direct)} pool_build={time.time() - t0:.1f}s",
        flush=True,
    )
    t_build = time.time()
    model = build_model(q, C, P, U0, L, strict_bound=(len(C) - 1) if args.strict_bound else None)
    print(
        f"model: nx={model['nx']} nz={model['nz']} nvar={model['nvar']} rows={model['rows']} "
        f"build={time.time() - t_build:.1f}s",
        flush=True,
    )
    t1 = time.time()
    res = milp(
        model["c"],
        integrality=model["integrality"],
        bounds=model["bounds"],
        constraints=model["constraints"],
        options={"time_limit": float(args.time_limit), "mip_rel_gap": 0.0, "disp": False, "presolve": True},
    )
    solve_s = time.time() - t1
    out = {
        "created": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
        "id": args.id,
        "T": T,
        "cone_size": len(C),
        "universe": {"U0": len(U0), "R1": len(R1), "P": len(P), "C": len(C)},
        "model": {"nx": model["nx"], "nz": model["nz"], "nvar": model["nvar"], "rows": model["rows"]},
        "pool_build_s": round(t_build - t0, 3),
        "solve_s": round(solve_s, 3),
        "status_code": int(res.status),
        "status": {0: "optimal", 1: "time_limit", 2: "infeasible", 3: "unbounded", 4: "other"}.get(int(res.status), str(res.status)),
        "message": str(res.message),
    }
    if res.fun is not None:
        out["objective"] = float(res.fun)
    if res.mip_dual_bound is not None:
        out["bound"] = float(res.mip_dual_bound)
    if res.mip_gap is not None:
        out["gap"] = float(res.mip_gap)
    if getattr(res, "mip_node_count", None) is not None:
        out["nodes"] = int(res.mip_node_count)
    if res.x is not None:
        xv = res.x[: model["nx"]]
        zv = res.x[model["nx"] : model["nx"] + model["nz"]]
        sel = [v for v in model["pool"] if xv[model["xidx"][v]] > 0.5]
        out["selected"] = len(sel)
        out["selected_values"] = sel
        out["improved"] = len(sel) < len(C)
        out["added_values"] = sorted(set(sel) - C)
        out["removed_values"] = sorted(C - set(sel))
    out["inputs"] = {
        "puzzles": args.puzzles,
        "puzzles_sha256": sha256_path(args.puzzles),
        "baseline": args.baseline,
        "baseline_sha256": sha256_path(args.baseline),
    }
    Path(args.out).parent.mkdir(parents=True, exist_ok=True)
    Path(args.out).write_text(json.dumps(out, indent=2) + "\n")
    print(json.dumps({k: out.get(k) for k in ("status", "objective", "bound", "gap", "nodes", "selected", "improved", "solve_s")}, ensure_ascii=False))
    print("wrote", args.out)


if __name__ == "__main__":
    raise SystemExit(main())
