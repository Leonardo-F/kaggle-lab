#!/usr/bin/env python3
"""v25 / cone-surgery: expanded "shortcut atoms" MILP for C(T) rebuild.

Improves on local_milp.py in two ways:

  * P (layer-1 shortcut pool, R1 values) is expanded iteratively: starting from
    P0 = R1 values in <=2-step derivations of cone nodes, add R1 values w such
    that op(w, x) or op(x, w) lands in C(T) union P for x in C(T) union P
    union U0.  k expansion rounds give a larger shortcut pool P_k.
  * R1 values are *atoms*: every w in R1 has a one-op derivation from U0, so a
    selected atom costs 1 and needs no z variable.  Only cone nodes c in
    C(T) \\ R1 need a derivation variable (from pairs of U0 union C(T) union P).

Model: x_v in {0,1} for v in C union P; z_d for v in C\\R1; exactly-one for
C\\R1; level big-M for operands in C\\R1; x_t=1 for removed targets; min sum x.
`optimal == |C|` proves no strict improvement in this universe.

Usage (from competitions/santa-2026/):
    python research/v25-cone-surgery/local_atoms.py --id scored_0729 \
      --T 193103735206698863,241512523431645633,764650928919770520 \
      --expand 1 --time-limit 60 --out experiments/v25-cone-surgery/atoms-0729-tri.json
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from collections import defaultdict
from pathlib import Path

import numpy as np
from scipy.optimize import Bounds, LinearConstraint, milp
from scipy.sparse import coo_matrix

HERE = Path(__file__).resolve()
sys.path.insert(0, str(HERE.parent))

import local_milp as lm  # noqa: E402
from algorithms import cone_graph as cg  # noqa: E402


def expand_pool(C, P, U0, R1, L):
    """One expansion round: R1 values pairing with C|P|U0 to a value in C|P."""
    CP = set(C) | set(P)
    new = set()
    for v in CP:
        for x in CP | U0:
            cands = [v - x, x - v, v + x]
            if x and v % x == 0:
                cands.append(v // x)
            if v and x % v == 0:
                cands.append(x // v)
            if x and v * x <= L:
                cands.append(v * x)
            for w in cands:
                if w > 0 and w in R1 and w not in CP:
                    new.add(w)
    return new


def build_atom_model(q, C, P, U0, R1, deriv0, L):
    """x over C|P (atoms R1 fixed to cost 1, no z); z for C \\ R1."""
    starts = set(q[0])
    targets = set(q[1])
    pool = sorted(set(C) | set(P))
    allv = sorted(set(U0) | set(pool))
    allv_set = set(allv)
    atoms = set(pool) & (R1 | starts)  # R1 values: one-op derivable from U0
    need = [v for v in pool if v not in atoms]
    xidx = {v: i for i, v in enumerate(pool)}
    nx = len(pool)
    atoms_set = atoms

    # derivations for need values from allv pairs
    derivs = []
    for c in need:
        seen = set()
        for a in allv:
            for b in (
                c - a,
                a - c,
                c + a,
                (c // a) if a and c % a == 0 else 0,
                (a // c) if c and a % c == 0 else 0,
                c * a if a and c * a <= L else 0,
            ):
                if b > 0 and b in allv_set and b != c and a != c:
                    key = (c, a, b)
                    if key in seen:
                        continue
                    seen.add(key)
                    derivs.append((c, a, b))
    # note: ordered (a,b) pairs are all included; duplicates removed above.

    by = defaultdict(list)
    for k, (v, a, b) in enumerate(derivs):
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

    for v in need:
        zs = by.get(v, [])
        add([(xidx[v], 1.0)] + [(nx + k, -1.0) for k in zs], -np.inf, 0.0)
        add([(nx + k, 1.0) for k in zs] + [(xidx[v], -1.0)], -np.inf, 0.0)
    for k, (v, a, b) in enumerate(derivs):
        zi = nx + k
        add([(zi, 1.0), (xidx[v], -1.0)], -np.inf, 0.0)
        for u in (a, b):
            if u in xidx:
                add([(zi, 1.0), (xidx[u], -1.0)], -np.inf, 0.0)
                if u in need:
                    add([(lx[v], 1.0), (lx[u], -1.0), (zi, -M)], 1.0 - M, np.inf)
    for t in sorted(targets & set(pool)):
        add([(xidx[t], 1.0)], 1.0, 1.0)

    A = coo_matrix((data, (rows, cols)), shape=(len(lo), nvar)).tocsr()
    c = np.zeros(nvar)
    c[:nx] = 1.0
    integ = np.zeros(nvar, dtype=np.uint8)
    integ[: nx + nz] = 1
    lbv = np.zeros(nvar)
    ubv = np.concatenate([np.ones(nx + nz), np.full(nx, float(nx))])
    return {
        "pool": pool,
        "atoms": sorted(atoms),
        "need": need,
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



def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--puzzles", default="data/puzzles.csv")
    ap.add_argument("--baseline", default="experiments/v23-next/merged-v23-best-131410.csv")
    ap.add_argument("--id", default="scored_0729")
    ap.add_argument("--T", required=True)
    ap.add_argument("--expand", type=int, default=1, help="expansion rounds of the R1 shortcut pool")
    ap.add_argument("--time-limit", type=float, default=60.0)
    ap.add_argument("--out", default="experiments/v25-cone-surgery/atoms.json")
    args = ap.parse_args()

    puzzles = lm.load_rows(args.puzzles)
    programs = lm.load_programs(args.baseline)
    row = puzzles[args.id]
    prog = programs[args.id]
    starts = json.loads(row["starting_values"])
    targets = json.loads(row["targets"])
    L = int(row["value_limit"])
    R = int(row["registers"])
    q = (starts, targets, L, R)
    g, order = cg.graph(q, prog)
    desc = lm.desc_targets(g, targets)
    S = set(g)
    T = [int(x) for x in args.T.split(",")]
    Tset = set(T)
    C = {v for v in S if desc.get(v, frozenset()) <= Tset}
    U0 = (S - C) | set(starts)
    t0 = time.time()
    deriv0 = lm.layer1(U0, L)
    R1 = set(deriv0)
    P, direct, per_c = lm.find_shortcut_pool(C, U0, R1, L)
    rounds = [len(P)]
    for _ in range(args.expand):
        new = expand_pool(C, P, U0, R1, L)
        P |= new
        rounds.append(len(P))
    pool_s = time.time() - t0
    print(f"{args.id}: |C|={len(C)} |U0|={len(U0)} |R1|={len(R1)} P rounds={rounds} ({pool_s:.1f}s)", flush=True)
    t1 = time.time()
    model = build_atom_model(q, C, P, U0, R1, deriv0, L)
    build_s = time.time() - t1
    print(f"atoms={len(model['atoms'])} need={len(model['need'])} nx={model['nx']} nz={model['nz']} rows={model['rows']} ({build_s:.1f}s)", flush=True)
    t2 = time.time()
    res = milp(
        model["c"],
        integrality=model["integrality"],
        bounds=model["bounds"],
        constraints=model["constraints"],
        options={"time_limit": float(args.time_limit), "mip_rel_gap": 0.0, "disp": False, "presolve": True},
    )
    solve_s = time.time() - t2
    out = {
        "id": args.id,
        "T": T,
        "cone_size": len(C),
        "universe": {"n_U0": len(U0), "n_R1": len(R1), "P_rounds": rounds, "n_atoms": len(model["atoms"]), "n_need": len(model["need"])},
        "model": {"nx": model["nx"], "nz": model["nz"], "rows": model["rows"]},
        "pool_s": round(pool_s, 2),
        "build_s": round(build_s, 2),
        "solve_s": round(solve_s, 2),
        "status": {0: "optimal", 1: "time_limit", 2: "infeasible", 3: "unbounded", 4: "other"}.get(int(res.status), str(res.status)),
        "status_code": int(res.status),
    }
    if res.fun is not None:
        out["objective"] = float(res.fun)
    if res.mip_dual_bound is not None:
        out["bound"] = float(res.mip_dual_bound)
    if getattr(res, "mip_node_count", None) is not None:
        out["nodes"] = int(res.mip_node_count)
    if res.x is not None:
        xv = res.x[: model["nx"]]
        sel = [v for v in model["pool"] if xv[model["xidx"][v]] > 0.5]
        out["selected"] = len(sel)
        out["improved"] = len(sel) < len(C)
        out["added_values"] = sorted(set(sel) - C)
        out["removed_values"] = sorted(C - set(sel))
        out["proved_no_strict_improvement"] = bool(int(res.status) == 0 and len(sel) >= len(C))
        out["sel"] = sel
        out["zv"] = [float(res.x[model["nx"] + k]) for k in range(model["nz"])]
    out["inputs"] = {
        "puzzles": args.puzzles,
        "baseline": args.baseline,
        "puzzles_sha256": lm.sha256_path(args.puzzles),
        "baseline_sha256": lm.sha256_path(args.baseline),
    }
    Path(args.out).parent.mkdir(parents=True, exist_ok=True)
    Path(args.out).write_text(json.dumps(out, indent=2) + "\n")
    print(json.dumps({k: out.get(k) for k in ("status", "objective", "bound", "selected", "improved", "added_values", "removed_values", "solve_s")}, ensure_ascii=False)[:800])
    print("wrote", args.out)


if __name__ == "__main__":
    raise SystemExit(main())
