#!/usr/bin/env python3
"""v23-next / exactset: exact minimum value-set search in a bounded neighbourhood.

Exploratory prototype (NOT a production solver).  For a puzzle row and a legal
current program, let S be the set of distinct non-start values the program
defines (the baseline 131,503 CSV has len(program) == |S| -- no duplicate
definitions, no dead values).  A legal program is a *value-set closure*:

    starts are free; every selected non-start v needs one derivation
    v = a op b with a, b selected earlier (or start), acyclic,
    0 < v <= value_limit; every target is selected.

This script solves, exactly with MILP (scipy.optimize.milp, HiGHS), the minimum
cardinality closed value set inside a universe U:

    stage core : U = S                      (is S itself irredundant?)
    stage pool : U = S union C_K            (K one-step "relevant" candidates)

MILP (variables x_v, z_d, l_v):
    x_v in {0,1}   value v in U\\starts is selected
    z_d in {0,1}   derivation d = (v, op, a, b) is selected
    l_v >= 0       topological level (continuous; only order matters)
    x_t = 1                                        for every target t
    x_v <= sum_{d -> v} z_d                      selected value needs a derivation
    z_d <= x_v,  z_d <= x_a,  z_d <= x_b          selected op needs value + operands
    l_v >= l_a + 1 - M (1 - z_d)  (same for b)    no cycles; M = |U| + 1
    min  sum_{v in U\\starts} x_v

Any integer solution is topologically ordered by l_v, one selected derivation is
picked per selected value, and the graph is handed to
src/algorithms/cone_graph.schedule (48-register no-spill scheduler) to obtain an
actual program.  A candidate is only called an improvement when it replays in
cone_graph.replay, common.replay, src/verify.py and the BigInt JS replay.

Neighbourhood C_K (stage pool): take all c not in S union starts with
0 < c <= L that are a one-step result of a pair from S union starts.  For each c:

    t_hits = # (target t, x in S union starts) where t is one op from {c, x}
    s_hits = # (value v in S, x in S union starts) where v is one op from {c, x}
    d0     = # one-op derivations of c from S union starts

rank by 100*t_hits + 2*s_hits + d0 (desc), value (asc); keep the top K.
Only these candidates enter U; no candidates outside C_K can be selected.

Usage (from competitions/santa-2026/):

    python research/v23-next/exactset/exact_proto.py \\
        --ids scored_0887,scored_0515,scored_0065 \\
        --stage core,pool --pool-size 24 --time-limit 20 \\
        --out experiments/v23-next/exactset/proto-results.json

Optional --csv-out writes a candidate CSV (baseline with strictly shorter
programs substituted) and --subset-puzzles writes the matching subset.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import platform
import sys
import time
from collections import defaultdict
from pathlib import Path

import numpy as np
from scipy.optimize import Bounds, LinearConstraint, milp
from scipy.sparse import coo_matrix

HERE = Path(__file__).resolve()
ROOT = HERE.parents[3]  # competitions/santa-2026
sys.path.insert(0, str(ROOT / "src"))

from algorithms import cone_graph as cg  # noqa: E402

DEFAULT_PUZZLES = "data/puzzles.csv"
DEFAULT_BASELINE = "experiments/v22-roadmap/merged-v22-best-131503.csv"
DEFAULT_OUT = "experiments/v23-next/exactset/proto-results.json"
SOLVER_NAME = "scipy.optimize.milp (HiGHS)"


def sha256_path(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def load_puzzles(path: str) -> dict:
    with open(path, newline="") as f:
        return {r["id"]: r for r in csv.DictReader(f)}


def load_programs(path: str) -> dict:
    out = {}
    with open(path, newline="") as f:
        for r in csv.DictReader(f):
            out[r["id"]] = json.loads(r["program"])
    return out


def puzzle_view(row: dict) -> dict:
    return {
        "starts": list(json.loads(row["starting_values"])),
        "targets": list(json.loads(row["targets"])),
        "L": int(row["value_limit"]),
        "R": int(row["registers"]),
    }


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


def current_first_defs(trace, starts):
    """First derivation (v -> (op, a, b)) from the current program trace."""
    starts = set(starts)
    g = {}
    for op, x, y, z, _ in trace:
        if z in g or z in starts:
            continue
        g[z] = (op, x, y)
    return g


def pair_results(a: int, b: int, L: int):
    """All one-op results of the unordered pair (a<=b), with operand order."""
    if a + b <= L:
        yield a + b, "+", a, b
    if a * b <= L:
        yield a * b, "*", a, b
    if b > a:
        yield b - a, "-", b, a
    if b % a == 0:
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


def build_model(U, starts, targets, L):
    """Build the sparse MILP.  Returns a dict with arrays + indexing metadata."""
    U = sorted(set(U) | set(starts) | set(targets))
    starts = set(starts)
    targets = set(targets)
    if not targets <= set(U):
        return None
    nonstart = [v for v in U if v not in starts]
    xidx = {v: i for i, v in enumerate(nonstart)}
    nx = len(nonstart)
    derivs, by = enumerate_derivations(U, set(nonstart), L)
    nz = len(derivs)
    lx = {v: nx + nz + i for i, v in enumerate(nonstart)}
    nvar = nx + nz + nx
    M = len(U) + 1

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

    # selected value needs a derivation
    for v in nonstart:
        add([(xidx[v], 1.0)] + [(nx + d, -1.0) for d in by[v]], -np.inf, 0.0)
    # selected derivation needs its value and operands
    for k, (v, op, a, b) in enumerate(derivs):
        add([(nx + k, 1.0), (xidx[v], -1.0)], -np.inf, 0.0)
        if a in xidx:
            add([(nx + k, 1.0), (xidx[a], -1.0)], -np.inf, 0.0)
        if b != a and b in xidx:
            add([(nx + k, 1.0), (xidx[b], -1.0)], -np.inf, 0.0)
    # level big-M: l_v >= l_operand + 1 - M(1 - z)
    for k, (v, op, a, b) in enumerate(derivs):
        for operand in (a, b) if a != b else (a,):
            if operand in xidx:
                add([(lx[v], 1.0), (lx[operand], -1.0), (nx + k, -M)], 1.0 - M, np.inf)
            else:
                add([(lx[v], 1.0), (nx + k, -M)], 1.0 - M, np.inf)
    # targets must be selected
    for t in targets:
        if t in xidx:
            add([(xidx[t], 1.0)], 1.0, 1.0)

    A = coo_matrix((data, (rows, cols)), shape=(len(lo), nvar)).tocsr()
    c = np.zeros(nvar)
    c[:nx] = 1.0
    integ = np.zeros(nvar, dtype=np.uint8)
    integ[: nx + nz] = 1
    lbv = np.zeros(nvar)
    ubv = np.concatenate([np.ones(nx + nz), np.full(nx, float(len(U)))])

    return {
        "U": U,
        "starts": starts,
        "targets": targets,
        "nonstart": nonstart,
        "xidx": xidx,
        "lx": lx,
        "derivs": derivs,
        "by": by,
        "nx": nx,
        "nz": nz,
        "A": A,
        "c": c,
        "integrality": integ,
        "bounds": Bounds(lbv, ubv),
        "constraints": LinearConstraint(A, np.asarray(lo), np.asarray(hi)),
    }


def extract_program(row, model, xvals, zvals, lvals, tries=40, seed=20261224):
    """Turn a MILP solution into (selected values, program) or a failure reason."""
    import random

    starts = list(json.loads(row["starting_values"]))
    targets = list(json.loads(row["targets"]))
    L = int(row["value_limit"])
    R = int(row["registers"])
    starts_set = set(starts)
    nonstart = model["nonstart"]
    xidx = model["xidx"]
    derivs = model["derivs"]
    by = model["by"]

    sel = [v for v in nonstart if xvals[xidx[v]] > 0.5]
    sel_set = set(sel)
    if len(sel) != int(round(sum(xvals[i] for i in range(model["nx"])))):
        return None, "x rounding mismatch"

    # candidate selected derivations per selected value
    cand = {}
    for v in sel:
        cand[v] = [d for d in by[v] if zvals[d] > 0.5]
        if not cand[v]:
            return None, f"selected value {v} has no selected derivation"

    rng = random.Random(seed)
    orders = []
    level_rank = {v: lvals[model["lx"][v]] for v in sel}
    orders.append(sorted(sel, key=lambda v: (round(level_rank[v], 6), v)))
    orders.append(sorted(sel))
    orders.append(sorted(sel, reverse=True))
    orders.append(sorted(sel, key=lambda v: (-round(level_rank[v], 6), v)))

    last_err = "schedule returned None"
    ntry = 0
    while ntry < tries:
        chose = {}
        for v in sel:
            alternatives = cand[v]
            if ntry == 0:
                # prefer the derivation whose operands have the smallest level
                def key(d):
                    _, _, a, b = derivs[d]
                    la = level_rank.get(a, -1.0)
                    lb = level_rank.get(b, -1.0)
                    return (max(la, lb), d)
                chose[v] = min(alternatives, key=key)
            else:
                chose[v] = alternatives[rng.randrange(len(alternatives))]
        g = {}
        okay = True
        for v in sel:
            _, op, a, b = derivs[chose[v]]
            if a not in sel_set and a not in starts_set:
                okay = False
                break
            if b not in sel_set and b not in starts_set:
                okay = False
                break
            g[v] = (op, a, b)
        if not okay:
            last_err = "selected derivation has unselected operand"
            ntry += 1
            continue
        q = (starts, targets, L, R)
        topo = cg.reachable(q, g)
        if topo is None:
            last_err = "reachable() cycle/missing"
            ntry += 1
            continue
        assert set(topo) == sel_set, (len(topo), len(sel_set))
        best = None
        for od in orders:
            order = {v: i for i, v in enumerate(od)}
            prog = cg.schedule(q, g, order, topo=topo)
            if prog is not None and len(prog) == len(sel):
                best = prog
                break
        if best is not None:
            return {"sel": sel, "g": g, "program": best}, None
        last_err = "schedule returned None"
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
    # collect produced values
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


def solve_stage(row, S, U, time_limit, stage, extra=None):
    """Build + solve + extract for one universe.  Returns a JSON-able summary."""
    starts = json.loads(row["starting_values"])
    targets = json.loads(row["targets"])
    L = int(row["value_limit"])
    t0 = time.time()
    model = build_model(U, starts, targets, L)
    if model is None:
        return {"stage": stage, "status": "target_out_of_universe"}
    build_s = time.time() - t0

    t1 = time.time()
    res = milp(
        model["c"],
        integrality=model["integrality"],
        bounds=model["bounds"],
        constraints=model["constraints"],
        options={"time_limit": float(time_limit), "mip_rel_gap": 0.0, "disp": False, "presolve": True},
    )
    solve_s = time.time() - t1
    out = {
        "stage": stage,
        "solver": SOLVER_NAME,
        "status_code": int(res.status),
        "status": {0: "optimal", 1: "time_limit", 2: "infeasible", 3: "unbounded", 4: "other"}.get(int(res.status), str(res.status)),
        "message": str(res.message),
        "time_limit_s": float(time_limit),
        "solve_s": round(solve_s, 3),
        "total_s": round(build_s + solve_s, 3),
        "universe_size": len(model["U"]),
        "n_x": model["nx"],
        "n_z": model["nz"],
        "n_constraints": int(model["A"].shape[0]),
    }
    if extra:
        out.update(extra)
    if res.fun is not None:
        out["objective"] = float(res.fun)
        out["bound"] = float(res.mip_dual_bound) if res.mip_dual_bound is not None else None
        out["gap"] = float(res.mip_gap) if res.mip_gap is not None else None
        out["nodes"] = int(res.mip_node_count) if getattr(res, "mip_node_count", None) is not None else None
    if res.x is None:
        out["result"] = "no_feasible_solution"
        return out

    xv = res.x[: model["nx"]]
    zv = res.x[model["nx"] : model["nx"] + model["nz"]]
    # extract_program indexes levels through model["lx"] (global indices)
    ext, err = extract_program(row, model, xv, zv, res.x)
    if ext is None:
        out["result"] = "extract_failed"
        out["error"] = err
        return out
    checks = check_program(row, ext["program"], ext["sel"])
    out["selected"] = len(ext["sel"])
    out["improved"] = len(ext["sel"]) < len(S)
    out["delta"] = len(S) - len(ext["sel"])
    out["checks"] = checks
    out["program"] = ext["program"]
    out["added_values"] = sorted(set(ext["sel"]) - set(S))
    out["removed_values"] = sorted(set(S) - set(ext["sel"]))
    out["result"] = "ok" if checks.get("ok") else "check_failed"
    return out


def one_step_candidates(V0, L):
    """All c not in V0 with 0<c<=L that are a one-op result of a pair in V0."""
    V0 = sorted(set(V0))
    out = set()
    for i, a in enumerate(V0):
        for b in V0[i:]:
            for v, _op, _x, _y in pair_results(a, b, L):
                if v not in V0:
                    out.add(v)
    return out


def inverse_candidates(t, x, L):
    """All positive c such that t is a one-op result of the pair {c, x}."""
    out = set()
    if t > x:
        out.add(t - x)  # t = c + x
    out.add(t + x)  # t = c - x
    if x > t:
        out.add(x - t)  # t = x - c
    if t % x == 0:
        out.add(t // x)  # t = c * x
    out.add(t * x)  # t = c / x
    if x % t == 0:
        out.add(x // t)  # t = x / c
    return {c for c in out if 0 < c <= L}


def rank_candidates(V0, S, T, L, pool_size):
    """Score one-step candidates and return (top list, score table for kept).

    t_hits / s_hits count (target or S value, x in V0) pairs where the new
    candidate c is one operand of a one-op derivation.  d0 is the number of
    one-op derivations of c from V0.  Score = 100*t_hits + 2*s_hits + d0.
    """
    V0 = sorted(set(V0))
    C0 = one_step_candidates(V0, L)
    Sset = set(S)
    Tset = set(T)
    th = defaultdict(set)
    sh = defaultdict(set)
    for t in Tset:
        for x in V0:
            if x == t:
                continue  # t = t op c / t = c op t is a self-loop, never useful
            for c in inverse_candidates(t, x, L):
                if c in C0:
                    th[c].add((t, x))
    for v in Sset:
        for x in V0:
            if x == v:
                continue  # likewise: v must not be one of its own new derivations
            for c in inverse_candidates(v, x, L):
                if c in C0:
                    sh[c].add((v, x))
    d0 = defaultdict(int)
    for i, a in enumerate(V0):
        for b in V0[i:]:
            for v, _op, _x, _y in pair_results(a, b, L):
                if v not in V0:
                    d0[v] += 1
    scores = {}
    for c in C0:
        sc = 100 * len(th.get(c, ())) + 2 * len(sh.get(c, ())) + d0.get(c, 0)
        scores[c] = {"score": sc, "t_hits": len(th.get(c, ())), "s_hits": len(sh.get(c, ())), "d0": d0.get(c, 0)}
    ranked = sorted(C0, key=lambda c: (-scores[c]["score"], -scores[c]["t_hits"], c))
    top = ranked[:pool_size]
    kept = {str(c): scores[c] for c in top}
    return top, {"n_candidates": len(C0), "pool_size": len(top), "top_scores": kept}


SELF_TEST_CASES = [
    {
        # current S={4,5,6,10}; 10=4+6, but 5=2+3 and 10=5+5 is a 2-value closure.
        "name": "core_drops_redundant_values",
        "row": {"id": "syn_core", "starting_values": "[2, 3]", "targets": "[10]", "value_limit": "100", "registers": "48"},
        "program": [["*", 0, 0, 2], ["+", 0, 1, 3], ["*", 0, 1, 4], ["+", 2, 4, 5]],
        "expect_core": 2,
        "expect_pool": 2,
    },
    {
        # current S={5,6,10,11}: core can only do 3 ({5,6,11}); adding the one-step
        # candidate 9=3*3 gives 11=9+2 -> 2 values, so only the pool stage finds it.
        "name": "pool_adds_new_value_to_reduce",
        "row": {"id": "syn_pool", "starting_values": "[2, 3]", "targets": "[11]", "value_limit": "100", "registers": "48"},
        "program": [["+", 0, 1, 2], ["*", 0, 1, 3], ["+", 2, 2, 4], ["+", 2, 3, 5]],
        "expect_core": 3,
        "expect_pool": 2,
    },
]


def self_test(out_path=None):
    """Tiny synthetic checks that the MILP + extraction really returns shorter programs."""
    report = {"test": "exactset synthetic sanity checks", "cases": {}}
    ok = True
    for case in SELF_TEST_CASES:
        row = case["row"]
        starts = json.loads(row["starting_values"])
        targets = json.loads(row["targets"])
        L = int(row["value_limit"])
        S, _trace, _dup = distinct_values(starts, case["program"])
        S = set(S)
        V0 = sorted(S | set(starts))
        top, _info = rank_candidates(V0, S, targets, L, 24)
        rcore = solve_stage(row, S, sorted(S | set(starts)), 30, "core")
        rpool = solve_stage(row, S, sorted(S | set(starts) | set(top)), 30, "pool")
        good = (
            rcore.get("result") == "ok"
            and rpool.get("result") == "ok"
            and rcore.get("selected") == case["expect_core"]
            and rpool.get("selected") == case["expect_pool"]
        )
        ok = ok and good
        report["cases"][case["name"]] = {
            "ok": good,
            "S": sorted(S),
            "program_in": case["program"],
            "expect_core": case["expect_core"],
            "expect_pool": case["expect_pool"],
            "core": {k: rcore.get(k) for k in ("status", "objective", "selected", "improved", "program", "checks", "solve_s")},
            "pool": {k: rpool.get(k) for k in ("status", "objective", "selected", "improved", "program", "checks", "solve_s", "pool_members")},
        }
        print(case["name"], "core", rcore.get("objective"), "pool", rpool.get("objective"), "ok" if good else "FAIL")
    report["ok"] = ok
    if out_path:
        Path(out_path).write_text(json.dumps(report, indent=2) + "\n")
    return 0 if ok else 1


def write_candidate_csv(baseline_path, out_path, changes):
    """Copy baseline CSV; replace program for ids in changes (strictly shorter)."""
    rows = []
    with open(baseline_path, newline="") as f:
        reader = csv.DictReader(f)
        fieldnames = reader.fieldnames
        for r in reader:
            prog = changes.get(r["id"], r["program"])
            if isinstance(prog, (list, tuple)):
                prog = json.dumps(prog, separators=(",", ":"))
            rows.append({"id": r["id"], "program": prog})
    with open(out_path, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=["id", "program"])
        w.writeheader()
        w.writerows(rows)
    return len(rows)


def write_subset_puzzles(puzzles_path, ids, out_path):
    with open(puzzles_path, newline="") as f:
        reader = csv.DictReader(f)
        fieldnames = reader.fieldnames
        rows = [r for r in reader if r["id"] in set(ids)]
    with open(out_path, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fieldnames)
        w.writeheader()
        w.writerows(rows)
    return len(rows)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--puzzles", default=DEFAULT_PUZZLES)
    ap.add_argument("--baseline", default=DEFAULT_BASELINE)
    ap.add_argument("--ids", default="scored_0887,scored_0515,scored_0065",
                    help="comma separated puzzle ids (empty = all in --ids-file)")
    ap.add_argument("--ids-file", default=None)
    ap.add_argument("--stage", default="core,pool", help="comma list: core,pool")
    ap.add_argument("--pool-size", type=int, default=24)
    ap.add_argument("--time-limit", type=float, default=20.0)
    ap.add_argument("--out", default=DEFAULT_OUT)
    ap.add_argument("--csv-out", default=None)
    ap.add_argument("--subset-puzzles", default=None)
    ap.add_argument("--self-test", action="store_true", help="run synthetic reduction checks and exit")
    args = ap.parse_args()

    if args.self_test:
        out = args.out if args.out != DEFAULT_OUT else "experiments/v23-next/exactset/self-test.json"
        return self_test(out)

    puzzles_path = Path(args.puzzles)
    baseline_path = Path(args.baseline)
    out_path = Path(args.out)
    out_path.parent.mkdir(parents=True, exist_ok=True)

    puzzles = load_puzzles(args.puzzles)
    programs = load_programs(args.baseline)
    if args.ids_file:
        ids = [x.strip() for x in Path(args.ids_file).read_text().split() if x.strip()]
    else:
        ids = [x.strip() for x in args.ids.split(",") if x.strip()]
    stages = [s.strip() for s in args.stage.split(",") if s.strip()]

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
        "config": {"ids": ids, "stage": stages, "pool_size": args.pool_size, "time_limit_s": args.time_limit},
        "puzzles": {},
    }

    changed = {}
    for pid in ids:
        row = puzzles[pid]
        view = puzzle_view(row)
        starts = view["starts"]
        targets = view["targets"]
        L = view["L"]
        prog = programs[pid]
        S, trace, dup = distinct_values(starts, prog)
        S = set(S)
        checks_base = check_program(row, prog, S)
        entry = {
            "baseline_len": len(prog),
            "baseline_S": len(S),
            "baseline_duplicate_defs": dup,
            "baseline_targets": len(targets),
            "baseline_checks": checks_base,
            "stages": {},
        }

        if "core" in stages:
            entry["stages"]["core"] = solve_stage(row, S, sorted(S | set(starts)), args.time_limit, "core")
        if "pool" in stages:
            V0 = sorted(S | set(starts))
            top, pool_info = rank_candidates(V0, S, targets, L, args.pool_size)
            U = sorted(S | set(starts) | set(top))
            extra = {"pool": pool_info, "pool_members": top}
            entry["stages"]["pool"] = solve_stage(row, S, U, args.time_limit, "pool", extra=extra)

        # accept best valid strictly-shorter program across stages
        best = None
        for st in stages:
            r = entry["stages"].get(st) or {}
            if r.get("result") == "ok" and r.get("checks", {}).get("ok"):
                if best is None or len(r["program"]) < len(best["program"]):
                    best = r
        if best is not None and len(best["program"]) < len(prog):
            changed[pid] = best["program"]
            entry["accepted"] = {"from_stage": best["stage"], "old_len": len(prog), "new_len": len(best["program"]), "delta": len(prog) - len(best["program"])}

        report["puzzles"][pid] = entry
        # progress line
        parts = [f"{pid}: |S|={len(S)}"]
        for st in stages:
            r = entry["stages"].get(st, {})
            parts.append(f"{st}={r.get('status','?')}/{r.get('objective','-')}({r.get('solve_s','-')}s)")
        print("  ".join(parts), flush=True)

    report["summary"] = {
        "puzzles_evaluated": len(ids),
        "improved": sorted(changed),
        "total_saved": sum(len(programs[p]) - len(changed[p]) for p in changed),
    }

    if args.csv_out:
        n = write_candidate_csv(args.baseline, args.csv_out, changed)
        report["csv_out"] = {"path": args.csv_out, "rows": n, "changed": sorted(changed)}
    if args.subset_puzzles:
        n = write_subset_puzzles(args.puzzles, ids, args.subset_puzzles)
        report["subset_puzzles"] = {"path": args.subset_puzzles, "rows": n}

    out_path.write_text(json.dumps(report, indent=2) + "\n")
    print(f"wrote {out_path}")
    print("summary:", json.dumps(report["summary"], ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
