#!/usr/bin/env python3
"""v24 union-exact / warm validation: the baseline program must satisfy the reduced MILP.

For a puzzle id and a universe U (core, or S union plan parents) this builds the
same reduc ed model as `union_exact.build_model`, then constructs a concrete
MILP assignment from the *baseline program* (its first-definition derivation per
value) and checks every constraint and bound.

If that assignment is feasible with objective |S|, the reduced model is a valid
relaxation of the real problem for that universe: any program corresponds to a
feasible point, so an optimal objective of |S| is a genuine lower bound and a
smaller objective is a genuine candidate improvement.

Usage (from competitions/santa-2026/):
    python research/v24-union-exact/validate_warm.py --id scored_0729 --stage core
    python research/v24-union-exact/validate_warm.py --id scored_0729 \
        --plan experiments/v24-union-exact/plan-union-round1.json --stage union
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve()
sys.path.insert(0, str(HERE.parent))

import union_exact as ux  # noqa: E402

DEFAULT_BASELINE = "experiments/v23-next/merged-v23-best-131426.csv"
DEFAULT_VARIANTS = "experiments/v23-next/variants/variants.jsonl"


def warm_assignment(row, model, program):
    starts = json.loads(row["starting_values"])
    starts_set = set(starts)
    S, trace, _dup = ux.distinct_values(starts, program)
    S = set(S)
    nonstart = model["nonstart"]
    xidx = model["xidx"]
    lx = model["lx"]
    zderivs = model["zderivs"]
    by = model["by"]
    free_deriv = model["free_deriv"]
    nx, nz = model["nx"], model["nz"]

    nvar = nx + nz + nx
    vec = np.zeros(nvar)
    chosen = {}  # v -> (op, a, b)
    order = {}
    g0 = {}
    for i, (op, x, y, z, d) in enumerate(trace):
        if z in g0 or z in starts_set:
            continue
        g0[z] = (op, x, y)
        order[z] = i + 1

    errors = []
    for v in nonstart:
        in_S = v in S
        vec[xidx[v]] = 1.0 if in_S else 0.0
        if v in free_deriv:
            vec[lx[v]] = 1.0
            if in_S:
                _, op, a, b = free_deriv[v]
                chosen[v] = (op, a, b)
            continue
        if not in_S:
            # x=0, z=0: level constraints are non-binding (M = nx+1)
            vec[lx[v]] = 0.0
            continue
        if v not in g0:
            errors.append(f"value {v} in model but not defined by baseline program")
            continue
        op, a, b = g0[v]
        chosen[v] = (op, a, b)
        matches = [k for k in by.get(v, []) if canon_deriv(zderivs[k]) == canon_deriv((v, op, a, b))]
        if not matches:
            errors.append(f"baseline derivation {(v, op, a, b)} not in zderivs")
            continue
        vec[nx + matches[0]] = 1.0
        vec[lx[v]] = float(order.get(v, 1))
    return vec, chosen, order, errors


def canon_deriv(d):
    """Canonical operand order for commutative ops (mirrors pair_results)."""
    v, op, a, b = d
    if op in ("+", "*"):
        a, b = min(a, b), max(a, b)
    return (v, op, a, b)


def check(row, U, stage, baseline, plan, variants):
    starts = json.loads(row["starting_values"])
    targets = json.loads(row["targets"])
    L = int(row["value_limit"])
    programs = ux.load_programs(baseline)
    prog = programs[row["id"]]
    S, _trace, _dup = ux.distinct_values(starts, prog)
    S = set(S)
    if stage == "core":
        Uuse = sorted(S | set(starts))
        info = {"universe_kind": "core"}
    else:
        entry = plan[row["id"]]
        Uuse, info = ux.resolve_plan_entry(row["id"], entry, variants, S, starts, targets, L)
        Uuse = sorted(Uuse)
    model = ux.build_model(Uuse, starts, targets, L)
    vec, chosen, order, errors = warm_assignment(row, model, prog)

    out = {
        "id": row["id"],
        "stage": stage,
        "|S|": len(S),
        "U": len(Uuse),
        "nx": model["nx"],
        "nz": model["nz"],
        "rows": model["n_rows"],
        "errors": errors,
    }
    if errors:
        out["ok"] = False
        return out
    lb = model["bounds"].lb
    ub = model["bounds"].ub
    btol = 1e-7
    viol_b = np.where((vec < lb - btol) | (vec > ub + btol))[0]
    A = model["constraints"].A
    lo = np.asarray(model["constraints"].lb)
    hi = np.asarray(model["constraints"].ub)
    y = A @ vec
    # allow tiny tolerance; inf entries are +/- np.inf
    tol = 1e-7
    bad_lo = np.where((lo > -np.inf) & (y < lo - tol))[0]
    bad_hi = np.where((hi < np.inf) & (y > hi + tol))[0]
    out["bound_violations"] = int(len(viol_b))
    out["lo_violations"] = int(len(bad_lo))
    out["hi_violations"] = int(len(bad_hi))
    out["objective"] = float(vec[: model["nx"]].sum())
    out["ok"] = len(viol_b) == 0 and len(bad_lo) == 0 and len(bad_hi) == 0
    if bad_lo.size:
        out["lo_examples"] = [(int(i), float(y[i]), float(lo[i])) for i in bad_lo[:5]]
    if bad_hi.size:
        out["hi_examples"] = [(int(i), float(y[i]), float(hi[i])) for i in bad_hi[:5]]
    if viol_b.size:
        out["bound_examples"] = [(int(i), float(vec[i]), float(lb[i]), float(ub[i])) for i in viol_b[:5]]
    if not out["ok"]:
        # useful: list a few violated rows' nonzeros
        rows = list(bad_lo[:3]) + list(bad_hi[:3])
        out["row_slices"] = [
            [int(j) for j in A[i].indices[:20]] for i in rows
        ]
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--puzzles", default="data/puzzles.csv")
    ap.add_argument("--baseline", default=DEFAULT_BASELINE)
    ap.add_argument("--variants", default=DEFAULT_VARIANTS)
    ap.add_argument("--id", default="scored_0729")
    ap.add_argument("--stage", default="core", choices=["core", "union"])
    ap.add_argument("--plan", default=None)
    ap.add_argument("--out", default=None)
    args = ap.parse_args()

    puzzles = ux.load_puzzles(args.puzzles)
    variants = ux.load_variants(args.variants)
    plan = json.loads(Path(args.plan).read_text()) if args.plan else {}
    res = check(puzzles[args.id], None, args.stage, args.baseline, plan, variants)
    print(json.dumps(res, indent=2))
    if args.out:
        Path(args.out).parent.mkdir(parents=True, exist_ok=True)
        Path(args.out).write_text(json.dumps(res, indent=2) + "\n")
    return 0 if res.get("ok") else 1


if __name__ == "__main__":
    raise SystemExit(main())
