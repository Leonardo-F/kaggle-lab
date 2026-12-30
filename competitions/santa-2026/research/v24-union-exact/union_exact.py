#!/usr/bin/env python3
"""v24 / union-exact: exact minimum closed value set over a multi-parent union U.

Exploratory prototype (NOT a production solver).  Adapts
`research/v23-next/exactset/exact_proto.py` (same MILP: x_v / z_d / level l_v,
scipy.optimize.milp / HiGHS) to a *multi-parent* universe:

    U = S(base) union (value sets of 1..3 alternate parent programs) union starts

where the alternate parents are value sets drawn from the archived variant pool
(`experiments/v23-next/variants/variants.jsonl`, itself built from 500 archived
id,program CSVs) or explicitly supplied by a plan file.

New relative to exact_proto:
  * U is an arbitrary union (any derivation among the values of U is allowed,
    not only the derivations used by one parent);
  * value-reduction preprocessing (exact, WLOG):
      - "free" values: if v has a derivation whose operands are all starts, we
        keep only that derivation (always available, level 1) and drop the rest;
      - ancestor pruning: only values reachable (backwards) from targets remain;
      - forced propagation: targets are forced; a forced value with exactly one
        remaining derivation forces its operands;
  * exactly-one derivation per selected value (sum_d z_d = x_v), WLOG and
    removes z-symmetry;
  * two-stage ("core", "union") + optional strict feasibility bound
    (sum x_v <= |S|-1) for a "is there any strict improvement?" probe.

Model (variables over the pruned universe; starts are free):

    x_v in {0,1}   value v selected
    z_d in {0,1}   derivation d = (v, op, a, b) selected (non-free v only)
    l_v >= 0       topological level (continuous; free values fixed to 1)

    x_t = 1                                        for every non-start target t
    x_v <= sum_{d->v} z_d,  sum_{d->v} z_d <= x_v  selected value <-> one derivation
    z_d <= x_v,  z_d <= x_a,  z_d <= x_b            selected derivation needs its operands
    l_v >= l_a + 1 - M (1 - z_d)  (same for b)      no cycles; M = |nonstart| + 1
    min  sum_{v in nonstart} x_v

Any integer solution is topological-ordered by l_v, one derivation per selected
value is chosen, and `src/algorithms/cone_graph.schedule` (48-register no-spill)
turns the value graph into a program; the program is accepted only after
cone_graph.replay, common.replay and value-set/target checks.

Usage (from competitions/santa-2026/):

    python research/v24-union-exact/union_exact.py --self-test
    python research/v24-union-exact/union_exact.py \
        --baseline experiments/v23-next/merged-v23-best-131426.csv \
        --ids scored_0729 --stage core --time-limit 120 \
        --out experiments/v24-union-exact/probe-core-0729.json
    python research/v24-union-exact/union_exact.py \
        --baseline experiments/v23-next/merged-v23-best-131426.csv \
        --ids scored_0729 --stage union \
        --plan research/v24-union-exact/plan-union.json \
        --time-limit 120 --out experiments/v24-union-exact/union-0729.json
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import platform
import random
import sys
import time
from collections import defaultdict
from pathlib import Path

import numpy as np
from scipy.optimize import Bounds, LinearConstraint, milp
from scipy.sparse import coo_matrix

HERE = Path(__file__).resolve()
ROOT = next(p for p in HERE.parents if (p / "src" / "algorithms" / "cone_graph.py").exists())  # competitions/santa-2026
sys.path.insert(0, str(ROOT / "src"))

from algorithms import cone_graph as cg  # noqa: E402

DEFAULT_PUZZLES = "data/puzzles.csv"
DEFAULT_BASELINE = "experiments/v23-next/merged-v23-best-131426.csv"
DEFAULT_VARIANTS = "experiments/v23-next/variants/variants.jsonl"
DEFAULT_OUT = "experiments/v24-union-exact/proto-results.json"
SOLVER_NAME = "scipy.optimize.milp (HiGHS)"


# --------------------------------------------------------------------------- #
# I/O helpers
# --------------------------------------------------------------------------- #
def sha256_path(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def sha256_values(values) -> str:
    """Stable digest of a value set (sorted ints)."""
    return hashlib.sha256(json.dumps(sorted(int(v) for v in values), separators=(",", ":")).encode()).hexdigest()


def load_puzzles(path: str) -> dict:
    with open(path, newline="") as f:
        return {r["id"]: r for r in csv.DictReader(f)}


def load_programs(path: str) -> dict:
    out = {}
    with open(path, newline="") as f:
        for r in csv.DictReader(f):
            out[r["id"]] = json.loads(r["program"])
    return out


def load_variants(path: str) -> dict:
    """id -> list of value-set records, in file order (deterministic index)."""
    out = defaultdict(list)
    with open(path) as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            r = json.loads(line)
            out[r["id"]].append({"values": [int(v) for v in r["values"]]})
    return dict(out)


# --------------------------------------------------------------------------- #
# Replay / value sets
# --------------------------------------------------------------------------- #
def distinct_values(starts, program):
    """Replay a program; return (S, trace, dup_count).

    S = distinct non-start values that appear as instruction results.
    trace = [(op, x, y, z, d), ...] in program order.
    """
    starts = list(starts)
    regs = list(starts)
    trace = []
    seen = set(starts)
    S = set()
    dup = 0
    for ins in program:
        op, a, b, d = ins
        x, y = regs[a], regs[b]
        if op == "+":
            z = x + y
        elif op == "-":
            z = x - y
        elif op == "*":
            z = x * y
        elif op == "/":
            assert y and x % y == 0
            z = x // y
        else:
            raise ValueError(op)
        if z in S or z in seen:
            dup += 1
        else:
            S.add(z)
        seen.add(z)
        trace.append((op, x, y, z, d))
        if d >= len(regs):
            regs.extend([None] * (d + 1 - len(regs)))
        regs[d] = z
    return S, trace, dup


def pair_results(a: int, b: int, L: int):
    """All one-op results of the unordered pair (a<=b), with operand order."""
    if a + b <= L:
        yield a + b, "+", a, b
    if a * b <= L:
        yield a * b, "*", a, b
    if b > a:
        yield b - a, "-", b, a
    if a and b % a == 0:
        yield b // a, "/", b, a


def enumerate_derivations(U, nonstart, L):
    """All useful derivations v = op(a,b), v in nonstart, operands in U, a<=b.

    Self-loops (v == a or v == b) are dropped: they can never be the first
    definition of v in an acyclic program.
    """
    U = sorted(U)
    derivs = []  # (v, op, a, b)
    by = defaultdict(list)
    for i, a in enumerate(U):
        for b in U[i:]:
            for v, op, x, y in pair_results(a, b, L):
                if v not in nonstart:
                    continue
                if v == x or v == y:
                    continue
                by[v].append(len(derivs))
                derivs.append((v, op, x, y))
    return derivs, by


# --------------------------------------------------------------------------- #
# Model build (with exact WLOG reductions)
# --------------------------------------------------------------------------- #
def build_model(
    U,
    starts,
    targets,
    L,
    *,
    reduce_free: bool = True,
    exactly_one: bool = True,
    strict_bound: int | None = None,
):
    """Build the sparse MILP.  Returns a dict with arrays + indexing metadata.

    The reduction steps (free values, ancestor pruning, forced propagation) are
    WLOG for the *minimum* closure problem: any feasible closure can be
    represented with one derivation per selected value and only values that are
    ancestors of targets; a value with a start-only derivation can always use
    it.
    """
    starts_set = set(int(v) for v in starts)
    targets_set = set(int(v) for v in targets)
    U = sorted(set(int(v) for v in U) | starts_set | targets_set)
    if not targets_set <= set(U):
        return None
    nonstart_all = [v for v in U if v not in starts_set]

    derivs_all, by_all = enumerate_derivations(U, set(nonstart_all), L)

    # --- 1. free values: a derivation with only start operands --------------- #
    free_deriv = {}  # v -> deriv index into derivs_all
    if reduce_free:
        for v in nonstart_all:
            ok = [
                d
                for d in by_all.get(v, [])
                if derivs_all[d][2] in starts_set and derivs_all[d][3] in starts_set
            ]
            if ok:
                # canonical: op then sorted operands
                free_deriv[v] = min(ok, key=lambda d: (derivs_all[d][1], derivs_all[d][2], derivs_all[d][3]))

    # --- 2. ancestor pruning: only values that can reach a target ----------- #
    needed = set(v for v in targets_set if v not in starts_set)
    stack = list(needed)
    while stack:
        v = stack.pop()
        if v in free_deriv:
            continue
        for d in by_all.get(v, []):
            _, _, x, y = derivs_all[d]
            for u in (x, y):
                if u not in starts_set and u not in needed:
                    needed.add(u)
                    stack.append(u)

    nonstart = sorted(needed)
    xidx = {v: i for i, v in enumerate(nonstart)}
    nx = len(nonstart)

    zderivs = []  # derivations that keep a z variable (non-free values)
    by = defaultdict(list)  # v -> z indices (into zderivs)
    for v in nonstart:
        if v in free_deriv:
            continue
        for d in by_all.get(v, []):
            _, _, x, y = derivs_all[d]
            if x not in (starts_set | needed) or y not in (starts_set | needed):
                # cannot happen after ancestor pruning; keep model self-consistent
                continue
            by[v].append(len(zderivs))
            zderivs.append(derivs_all[d])
    nz = len(zderivs)

    # --- 3. forced propagation ------------------------------------------------ #
    forced = set(v for v in targets_set if v not in starts_set)
    changed = True
    while changed:
        changed = False
        for v in list(forced):
            if v in free_deriv:
                continue
            ds = by.get(v, [])
            if len(ds) == 1:
                _, _, x, y = zderivs[ds[0]]
                for u in (x, y):
                    if u not in starts_set and u not in forced:
                        forced.add(u)
                        changed = True
    bad_forced = sorted(v for v in forced if v not in free_deriv and not by.get(v))

    lx = {v: nx + nz + i for i, v in enumerate(nonstart)}
    nvar = nx + nz + nx
    M = nx + 1  # max level <= nx

    rows, cols, data, lo, hi = [], [], [], [], []

    def add(coefs, lb, ub):
        r = len(lo)
        for c, val in coefs:
            if val:
                rows.append(r)
                cols.append(c)
                data.append(float(val))
        lo.append(lb)
        hi.append(ub)

    # selected value <-> exactly one selected derivation (non-free values)
    for v in nonstart:
        if v in free_deriv:
            continue
        zs = by.get(v, [])
        add([(xidx[v], 1.0)] + [(nx + k, -1.0) for k in zs], -np.inf, 0.0)
        if exactly_one:
            add([(nx + k, 1.0) for k in zs] + [(xidx[v], -1.0)], -np.inf, 0.0)

    for k, (v, op, a, b) in enumerate(zderivs):
        zi = nx + k
        add([(zi, 1.0), (xidx[v], -1.0)], -np.inf, 0.0)  # z <= x_v
        for u in (a, b) if a != b else (a,):
            if u in xidx:
                add([(zi, 1.0), (xidx[u], -1.0)], -np.inf, 0.0)
        # level big-M: l_v >= l_operand + 1 - M (1 - z)
        for u in (a, b) if a != b else (a,):
            if u in xidx:
                add([(lx[v], 1.0), (lx[u], -1.0), (zi, -M)], 1.0 - M, np.inf)
            else:
                add([(lx[v], 1.0), (zi, -M)], 1.0 - M, np.inf)

    # targets / forced values must be selected
    for t in sorted(targets_set):
        if t in xidx:
            add([(xidx[t], 1.0)], 1.0, 1.0)
    for v in sorted(forced):
        if v in xidx:
            add([(xidx[v], 1.0)], 1.0, 1.0)

    # optional strict upper bound: sum x <= |S|-1
    if strict_bound is not None:
        add([(i, 1.0) for i in range(nx)], -np.inf, float(strict_bound))

    A = coo_matrix((data, (rows, cols)), shape=(len(lo), nvar)).tocsr()
    c = np.zeros(nvar)
    c[:nx] = 1.0
    integ = np.zeros(nvar, dtype=np.uint8)
    integ[: nx + nz] = 1

    lbv = np.zeros(nvar)
    ubv = np.concatenate([np.ones(nx + nz), np.full(nx, float(nx))])
    for v in nonstart:
        if v in free_deriv:
            lbv[lx[v]] = 1.0
            ubv[lx[v]] = 1.0
        if v in forced:
            lbv[xidx[v]] = 1.0
            ubv[xidx[v]] = 1.0
    if exactly_one:
        for v in sorted(forced):
            if v in free_deriv:
                continue
            ds = by.get(v, [])
            if len(ds) == 1:
                lbv[nx + ds[0]] = 1.0
                ubv[nx + ds[0]] = 1.0

    return {
        "U": U,
        "starts": starts_set,
        "targets": targets_set,
        "n_nonstart_raw": len(nonstart_all),
        "n_derivs_raw": len(derivs_all),
        "nonstart": nonstart,
        "xidx": xidx,
        "lx": lx,
        "zderivs": zderivs,
        "by": by,
        "free_deriv": {v: derivs_all[d] for v, d in free_deriv.items() if v in xidx},
        "nx": nx,
        "nz": nz,
        "nvar": nvar,
        "n_rows": len(lo),
        "A": A,
        "c": c,
        "integrality": integ,
        "bounds": Bounds(lbv, ubv),
        "constraints": LinearConstraint(A, np.asarray(lo), np.asarray(hi)),
        "forced": forced,
        "M": M,
        "bad_forced": bad_forced,
    }


# --------------------------------------------------------------------------- #
# Extraction + checks
# --------------------------------------------------------------------------- #
def trim_reachable(q, g):
    """Return (sel_eff, topo) = ancestors of targets under g; None on cycle/missing."""
    try:
        topo = cg.reachable(q, g)
    except Exception:  # noqa: BLE001
        return None, None
    if topo is None:
        return None, None
    return set(topo), topo


def prod_schedule_attempt(row, g, n):
    """Fallback: try the production register-pressure schedulers on a fixed DAG.

    `cone_graph.schedule` is a single greedy list scheduler and can fail on
    long programs even when the DAG is schedulable (scored_0979 core: original
    derivation graph fails cone_graph.schedule with level/DFS orders).  The
    production `algorithms.schedule` + `algorithms.schedule_local` search over
    orders / small local moves and find a 48-register program for the same DAG.
    We only use their output as a *candidate program*; it is still checked by
    cone_graph.replay, common.replay and the value-set/target checks below.
    """
    try:
        from algorithms.schedule import schedule as prod_schedule
        from algorithms.schedule_local import schedule_local
    except Exception:  # noqa: BLE001
        return None
    dummy = [[0, 0, 0, 0]] * (n + 1)
    try:
        p, _stats = prod_schedule(row, g, dummy, tries=16)
        if p is not None and len(p) == n:
            return p
        best = p if (p is not None and len(p) < len(dummy)) else dummy
        p2, _stats2 = schedule_local(row, g, best)
        if p2 is not None and len(p2) == n:
            return p2
    except Exception:  # noqa: BLE001
        return None
    return None


def extract_program(row, model, xvals, zvals, lvals, tries=40, seed=20261224):
    """Turn a MILP solution into (selected values, program) or a failure reason."""
    starts = list(json.loads(row["starting_values"]))
    targets = list(json.loads(row["targets"]))
    L = int(row["value_limit"])
    R = int(row["registers"])
    starts_set = set(starts)
    nonstart = model["nonstart"]
    xidx = model["xidx"]
    zderivs = model["zderivs"]
    by = model["by"]
    free_deriv = model["free_deriv"]

    sel = [v for v in nonstart if xvals[xidx[v]] > 0.5]
    sel_set = set(sel)

    # candidate selected derivations per selected value (free values have the
    # canonical start-only derivation)
    cand = {}
    for v in sel:
        if v in free_deriv:
            cand[v] = [("free", free_deriv[v])]
        else:
            cand[v] = [(k, zderivs[k]) for k in by[v] if zvals[k] > 0.5]
            if not cand[v]:
                return None, f"selected value {v} has no selected derivation"

    rng = random.Random(seed)
    level_rank = {v: (1.0 if v in free_deriv else lvals[model["lx"][v]]) for v in sel}
    orders = [
        sorted(sel, key=lambda v: (round(level_rank[v], 6), v)),
        sorted(sel),
        sorted(sel, reverse=True),
        sorted(sel, key=lambda v: (-round(level_rank[v], 6), v)),
    ]

    last_err = "schedule returned None"
    ntry = 0
    prod_attempts = 0
    while ntry < tries:
        chose = {}
        for v in sel:
            alts = cand[v]
            if ntry == 0:
                if v in free_deriv:
                    chose[v] = alts[0]
                else:
                    def key(k):
                        _, _, a, b = zderivs[k]
                        la = level_rank.get(a, -1.0)
                        lb = level_rank.get(b, -1.0)
                        return (max(la, lb), k)
                    chose[v] = min(alts, key=lambda kv: key(kv[0]))
            else:
                chose[v] = alts[rng.randrange(len(alts))]
        g = {}
        for v in sel:
            if v in free_deriv:
                _, op, a, b = free_deriv[v]
            else:
                _k, (_, op, a, b) = chose[v]
            if a not in sel_set and a not in starts_set:
                last_err = "selected derivation has unselected operand a"
                break
            if b not in sel_set and b not in starts_set:
                last_err = "selected derivation has unselected operand b"
                break
            g[v] = (op, a, b)
        else:
            q = (starts, targets, L, R)
            sel_eff, topo = trim_reachable(q, g)
            if topo is None:
                last_err = "reachable() cycle/missing"
                ntry += 1
                continue
            # optimal solutions have no dead values; tolerate & trim if any
            geff = {v: g[v] for v in sel_eff}
            best = None
            for od in orders:
                od_eff = [v for v in od if v in sel_eff]
                order = {v: i for i, v in enumerate(od_eff)}
                prog = cg.schedule(q, geff, order, topo=topo)
                if prog is not None and len(prog) == len(sel_eff):
                    best = prog
                    break
            if best is not None:
                return {"sel": sel, "sel_eff": sorted(sel_eff), "g": geff, "program": best}, None
            last_err = "schedule returned None"
            # fallback: production schedule + local search on this fixed DAG
            if prod_attempts < 4 and geff:
                prod_attempts += 1
                best2 = prod_schedule_attempt(row, geff, len(sel_eff))
                if best2 is not None:
                    return {"sel": sel, "sel_eff": sorted(sel_eff), "g": geff, "program": best2}, None
        ntry += 1
    return None, last_err


def check_program(row, program, sel):
    """Independent in-process checks (cone_graph + common replay + targets)."""
    starts = list(json.loads(row["starting_values"]))
    targets = set(json.loads(row["targets"]))
    L = int(row["value_limit"])
    R = int(row["registers"])
    q = (starts, targets, L, R)
    try:
        cg.replay(q, program)
    except Exception as e:  # noqa: BLE001
        return {"ok": False, "error": f"cone_graph.replay: {e}"}
    try:
        from algorithms.common import replay as common_replay

        n = common_replay(row, program)
    except Exception as e:  # noqa: BLE001
        return {"ok": False, "error": f"common.replay: {e}"}
    if n != len(program):
        return {"ok": False, "error": "common.replay length mismatch"}
    regs = list(starts)
    got = set()
    for op, a, b, d in program:
        x, y = regs[a], regs[b]
        z = {"+": x + y, "-": x - y, "*": x * y, "/": x // y}[op]
        got.add(z)
        if d >= len(regs):
            regs.extend([None] * (d + 1 - len(regs)))
        regs[d] = z
    produced = {z for z in got if z not in set(starts)}
    if produced != set(sel):
        return {"ok": False, "error": "value set differs from MILP selection"}
    if not targets <= got | set(starts):
        return {"ok": False, "error": "missing targets"}
    return {"ok": True, "n": len(program), "n_values": len(produced)}


# --------------------------------------------------------------------------- #
# Solve one stage / universe
# --------------------------------------------------------------------------- #
def solve_stage(row, S, U, time_limit, stage, extra=None, *, strict_bound=None,
                reduce_free=True, exactly_one=True, extra_options=None):
    """Build + solve + extract for one universe.  Returns a JSON-able summary."""
    starts = json.loads(row["starting_values"])
    targets = json.loads(row["targets"])
    L = int(row["value_limit"])
    t0 = time.time()
    model = build_model(
        U,
        starts,
        targets,
        L,
        reduce_free=reduce_free,
        exactly_one=exactly_one,
        strict_bound=strict_bound,
    )
    if model is None:
        return {"stage": stage, "status": "target_out_of_universe"}
    build_s = time.time() - t0
    out = {"stage": stage, "solver": SOLVER_NAME, "strict_bound": strict_bound}
    if extra:
        out.update(extra)
    out.update(
        {
            "universe_size_raw": len(set(int(v) for v in U) | set(starts) | set(targets)),
            "universe_size": len(model["U"]),
            "n_x": model["nx"],
            "n_z": model["nz"],
            "n_vars": model["nvar"],
            "n_constraints": model["n_rows"],
            "n_free_values": len(model["free_deriv"]),
            "n_forced_values": len(model["forced"]),
            "n_nonstart_raw": model.get("n_nonstart_raw"),
            "n_derivations_raw": model.get("n_derivs_raw"),
            "build_s": round(build_s, 3),
        }
    )
    if model.get("bad_forced"):
        out["result"] = "forced_value_without_derivation"
        out["bad_forced"] = model["bad_forced"][:20]
        out["total_s"] = round(time.time() - t0, 3)
        return out

    t1 = time.time()
    opts = {"time_limit": float(time_limit), "mip_rel_gap": 0.0, "disp": False, "presolve": True}
    if extra_options:
        opts.update(extra_options)
    out["milp_options"] = {k: v for k, v in opts.items() if k != "disp"}
    res = milp(
        model["c"],
        integrality=model["integrality"],
        bounds=model["bounds"],
        constraints=model["constraints"],
        options=opts,
    )
    solve_s = time.time() - t1
    out.update(
        {
            "status_code": int(res.status),
            "status": {0: "optimal", 1: "time_limit", 2: "infeasible", 3: "unbounded", 4: "other"}.get(
                int(res.status), str(res.status)
            ),
            "message": str(res.message),
            "time_limit_s": float(time_limit),
            "solve_s": round(solve_s, 3),
            "total_s": round(build_s + solve_s, 3),
        }
    )
    if res.fun is not None:
        out["objective"] = float(res.fun)
    if res.mip_dual_bound is not None:
        out["bound"] = float(res.mip_dual_bound)
    if res.mip_gap is not None:
        out["gap"] = float(res.mip_gap)
    if getattr(res, "mip_node_count", None) is not None:
        out["nodes"] = int(res.mip_node_count)
    if res.x is None:
        if int(res.status) == 2:
            out["result"] = "infeasible"
            if strict_bound is not None:
                out["proved_no_strict_improvement"] = True
        else:
            out["result"] = "no_feasible_solution"
        return out

    xv = res.x[: model["nx"]]
    zv = res.x[model["nx"] : model["nx"] + model["nz"]]
    sel_x = [v for v in model["nonstart"] if xv[model["xidx"][v]] > 0.5]
    out["mip_selected_count"] = len(sel_x)
    out["mip_selected_equals_S"] = set(sel_x) == set(S)
    out["mip_selected_values"] = sel_x
    ext, err = extract_program(row, model, xv, zv, res.x)
    if ext is None:
        out["extraction"] = "failed"
        out["extraction_error"] = err
        if out.get("status") == "optimal" and out.get("objective") is not None and out["objective"] >= len(S) - 1e-6:
            out["result"] = "optimal_no_program"
            out["proved_no_strict_improvement"] = True
        elif out.get("status") == "optimal":
            out["result"] = "improvement_extract_failed"
        else:
            out["result"] = "extract_failed"
        return out
    checks = check_program(row, ext["program"], ext["sel_eff"])
    out["selected"] = len(ext["sel_eff"])
    out["selected_with_dead"] = len(ext["sel"])
    out["improved"] = len(ext["sel_eff"]) < len(S)
    out["delta"] = len(S) - len(ext["sel_eff"])
    out["checks"] = checks
    out["program"] = ext["program"]
    out["added_values"] = sorted(set(ext["sel_eff"]) - set(S))
    out["removed_values"] = sorted(set(S) - set(ext["sel_eff"]))
    out["result"] = "ok" if checks.get("ok") else "check_failed"
    if out["result"] == "ok" and out.get("status") == "optimal" and len(ext["sel_eff"]) >= len(S):
        out["proved_no_strict_improvement"] = True
    return out


# --------------------------------------------------------------------------- #
# Universe construction from a plan
# --------------------------------------------------------------------------- #
def resolve_plan_entry(pid, entry, variants, baseline_S, starts, targets, L):
    """Resolve one plan entry into (U, parent_info).

    entry may contain:
      "variants": [index, ...]  -> indices into variants[pid] (file order)
      "target_values": [int,...] -> explicit value sets (list of lists)
    Every parent set is a graph of valid values; the union must stay a superset
    of S (base) and starts/targets.
    """
    U = set(baseline_S) | set(starts) | set(targets)
    info = {
        "baseline_values": len(baseline_S),
        "parents": [],
    }
    vals = entry.get("variants", []) if entry else []
    for i in vals:
        rec = variants[pid][i]
        V = set(rec["values"])
        info["parents"].append(
            {
                "source": "variants.jsonl",
                "index": int(i),
                "size": len(V),
                "values_sha256": sha256_values(V),
                "new_values": len(V - U),
            }
        )
        U |= V
    tv = entry.get("target_values", []) if entry else []
    for j, V in enumerate(tv):
        V = set(int(v) for v in V)
        info["parents"].append(
            {
                "source": "plan.target_values",
                "index": j,
                "size": len(V),
                "values_sha256": sha256_values(V),
                "new_values": len(V - U),
            }
        )
        U |= V
    info["union_size"] = len(U)
    info["added_over_baseline"] = len(U - (set(baseline_S) | set(starts) | set(targets)))
    return U, info


# --------------------------------------------------------------------------- #
# Synthetic self-test
# --------------------------------------------------------------------------- #
SELF_TEST_CASES = [
    {
        "name": "core_drops_redundant_values",
        "row": {
            "id": "syn_core",
            "starting_values": "[2, 3]",
            "targets": "[10]",
            "value_limit": "100",
            "registers": "48",
        },
        "program": [["*", 0, 0, 2], ["+", 0, 1, 3], ["*", 0, 1, 4], ["+", 2, 4, 5]],
        "expect_core": 2,
    },
    {
        "name": "union_two_parents_combine",
        "row": {
            "id": "syn_union",
            "starting_values": "[2, 3]",
            "targets": "[11]",
            "value_limit": "100",
            "registers": "48",
        },
        # base parent: S={5,6,10,11}; alt parent: S={9,11} (2 values: 9=3*3, 11=9+2)
        "program": [["+", 0, 1, 2], ["*", 0, 1, 3], ["+", 2, 2, 4], ["+", 2, 3, 5]],
        "alt_values": [9, 11],
        "expect_core": 3,
        "expect_union": 2,
    },
]


def self_test(out_path=None):
    report = {"test": "union-exact synthetic sanity checks", "cases": {}}
    ok = True
    for case in SELF_TEST_CASES:
        row = case["row"]
        starts = json.loads(row["starting_values"])
        targets = json.loads(row["targets"])
        L = int(row["value_limit"])
        S, _trace, _dup = distinct_values(starts, case["program"])
        S = set(S)
        rcore = solve_stage(row, S, sorted(S | set(starts)), 30, "core")
        entry = {
            "S": sorted(S),
            "expect_core": case.get("expect_core"),
            "core": {k: rcore.get(k) for k in ("status", "objective", "selected", "improved", "program", "checks", "solve_s")},
        }
        good = rcore.get("result") == "ok" and rcore.get("selected") == case.get("expect_core", rcore.get("selected"))
        if "alt_values" in case:
            U = sorted(S | set(starts) | set(case["alt_values"]))
            runion = solve_stage(row, S, U, 30, "union")
            entry["union"] = {
                k: runion.get(k)
                for k in ("status", "objective", "selected", "improved", "program", "checks", "solve_s")
            }
            good = good and runion.get("result") == "ok" and runion.get("selected") == case["expect_union"]
        entry["ok"] = good
        ok = ok and good
        report["cases"][case["name"]] = entry
        print(case["name"], "core", rcore.get("objective"), "ok" if good else "FAIL")
    report["ok"] = ok
    if out_path:
        Path(out_path).parent.mkdir(parents=True, exist_ok=True)
        Path(out_path).write_text(json.dumps(report, indent=2) + "\n")
    return 0 if ok else 1


# --------------------------------------------------------------------------- #
# Main
# --------------------------------------------------------------------------- #
def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--puzzles", default=DEFAULT_PUZZLES)
    ap.add_argument("--baseline", default=DEFAULT_BASELINE)
    ap.add_argument("--variants", default=DEFAULT_VARIANTS)
    ap.add_argument("--ids", default="scored_0729")
    ap.add_argument("--ids-file", default=None)
    ap.add_argument("--stage", default="core,union", help="comma list: core,union")
    ap.add_argument("--plan", default=None, help="JSON plan: id -> {variants|target_values}")
    ap.add_argument("--time-limit", type=float, default=120.0)
    ap.add_argument("--strict-bound", action="store_true",
                    help="add sum x <= |S|-1 (feasibility probe for a strict improvement)")
    ap.add_argument("--no-reduce-free", action="store_true")
    ap.add_argument("--no-exactly-one", action="store_true")
    ap.add_argument("--disp", action="store_true", help="HiGHS console log (for debugging)")
    ap.add_argument("--mip-heuristic-effort", type=float, default=None)
    ap.add_argument("--threads", type=int, default=None)
    ap.add_argument("--random-seed", type=int, default=None)
    ap.add_argument("--max-union", type=int, default=None,
                    help="skip union stage for universes larger than this")
    ap.add_argument("--out", default=DEFAULT_OUT)
    ap.add_argument("--csv-out", default=None)
    ap.add_argument("--subset-puzzles", default=None)
    ap.add_argument("--self-test", action="store_true")
    args = ap.parse_args()

    if args.self_test:
        out = args.out if args.out != DEFAULT_OUT else "experiments/v24-union-exact/self-test.json"
        return self_test(out)

    puzzles_path = Path(args.puzzles)
    baseline_path = Path(args.baseline)
    out_path = Path(args.out)
    out_path.parent.mkdir(parents=True, exist_ok=True)

    puzzles = load_puzzles(args.puzzles)
    programs = load_programs(args.baseline)
    variants = load_variants(args.variants) if Path(args.variants).exists() else {}
    plan = {}
    if args.plan:
        plan = json.loads(Path(args.plan).read_text())
    if args.ids_file:
        ids = [x.strip() for x in Path(args.ids_file).read_text().split() if x.strip()]
    else:
        ids = [x.strip() for x in args.ids.split(",") if x.strip()]
    stages = [s.strip() for s in args.stage.split(",") if s.strip()]
    extra_options = {}
    if args.mip_heuristic_effort is not None:
        extra_options["mip_heuristic_effort"] = float(args.mip_heuristic_effort)
    if args.threads is not None:
        extra_options["threads"] = int(args.threads)
    if args.random_seed is not None:
        extra_options["random_seed"] = int(args.random_seed)

    report = {
        "created": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
        "solver": SOLVER_NAME,
        "versions": {
            "python": sys.version.split()[0],
            "platform": platform.platform(),
            "scipy": __import__("scipy").__version__,
            "numpy": np.__version__,
        },
        "inputs": {
            "puzzles": str(puzzles_path),
            "puzzles_sha256": sha256_path(puzzles_path),
            "baseline": str(baseline_path),
            "baseline_sha256": sha256_path(baseline_path),
        },
        "config": {
            "ids": ids,
            "stage": stages,
            "time_limit_s": args.time_limit,
            "strict_bound": bool(args.strict_bound),
            "reduce_free": not args.no_reduce_free,
            "exactly_one": not args.no_exactly_one,
            "plan": args.plan,
            "max_union": args.max_union,
            "extra_options": extra_options,
        },
        "puzzles": {},
    }
    if plan:
        report["inputs"]["plan_sha256"] = sha256_path(Path(args.plan))
    if args.variants and Path(args.variants).exists():
        report["inputs"]["variants"] = str(args.variants)
        report["inputs"]["variants_sha256"] = sha256_path(Path(args.variants))

    changed = {}
    for pid in ids:
        row = puzzles[pid]
        starts = json.loads(row["starting_values"])
        targets = json.loads(row["targets"])
        L = int(row["value_limit"])
        prog = programs[pid]
        S, trace, dup = distinct_values(starts, prog)
        S = set(S)
        entry = {
            "baseline_len": len(prog),
            "baseline_S": len(S),
            "baseline_duplicate_defs": dup,
            "baseline_targets": len(targets),
            "stages": {},
        }
        base_u = sorted(S | set(starts))
        if "core" in stages:
            entry["stages"]["core"] = solve_stage(
                row, S, base_u, args.time_limit, "core",
                extra={"universe_kind": "core: U = S union starts"},
                strict_bound=(len(S) - 1) if args.strict_bound else None,
                reduce_free=not args.no_reduce_free,
                exactly_one=not args.no_exactly_one,
                extra_options=extra_options or None,
            )
        if "union" in stages:
            entry_plan = plan.get(pid) if plan else None
            if entry_plan is None:
                # default union: all variants for this id (documented fallback)
                entry_plan = {"variants": list(range(len(variants.get(pid, []))))}
            U, info = resolve_plan_entry(pid, entry_plan, variants, S, starts, targets, L)
            if args.max_union is not None and len(U) > args.max_union:
                entry["stages"]["union"] = {
                    "stage": "union",
                    "result": "skipped_union_too_large",
                    "universe_size": len(U),
                    "max_union": args.max_union,
                    **info,
                }
            else:
                entry["stages"]["union"] = solve_stage(
                    row, S, sorted(U), args.time_limit, "union",
                    extra={"universe_kind": "union: S + parent value sets", **info},
                    strict_bound=(len(S) - 1) if args.strict_bound else None,
                    reduce_free=not args.no_reduce_free,
                    exactly_one=not args.no_exactly_one,
                    extra_options=extra_options or None,
                )

        best = None
        for st in stages:
            r = entry["stages"].get(st) or {}
            if r.get("result") == "ok" and r.get("checks", {}).get("ok"):
                if best is None or len(r["program"]) < len(best["program"]):
                    best = r
        if best is not None and len(best["program"]) < len(prog):
            changed[pid] = best["program"]
            entry["accepted"] = {
                "from_stage": best["stage"],
                "old_len": len(prog),
                "new_len": len(best["program"]),
                "delta": len(prog) - len(best["program"]),
            }
        entry["proved_no_strict_improvement"] = bool(
            any((entry["stages"].get(st) or {}).get("proved_no_strict_improvement") for st in stages)
        )
        report["puzzles"][pid] = entry

        parts = [f"{pid}: |S|={len(S)}"]
        for st in stages:
            r = entry["stages"].get(st, {})
            parts.append(
                f"{st}={r.get('status', r.get('result', '?'))}/obj={r.get('objective', '-')}"
                f"/U={r.get('universe_size', '-')}/nz={r.get('n_z', '-')}"
                f"({r.get('solve_s', '-')}s)"
            )
        print("  ".join(parts), flush=True)

    report["summary"] = {
        "puzzles_evaluated": len(ids),
        "improved": sorted(changed),
        "total_saved": sum(len(programs[p]) - len(changed[p]) for p in changed),
    }
    out_path.write_text(json.dumps(report, indent=2) + "\n")
    print(f"wrote {out_path}")
    print("summary:", json.dumps(report["summary"], ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
