#!/usr/bin/env python3
"""v25 / cone-surgery: end-to-end accept path + self-test.

This module turns a 2-step screen hit (see screen_twostep.py) into a *real*
candidate program:

  1. options chosen by min_union give, for every removed target t, a set O of
     new intermediate values (layer-1 R1 values and/or other removed targets);
  2. U0 keeps its baseline derivations, every R1 intermediate gets one baseline
     one-op derivation from U0, and every removed target gets a derivation from
     U0 union O (found by inverse lookup);
  3. the resulting value graph g' is topologically ordered, scheduled with
     `cone_graph.schedule` (several candidate orders; the scheduler itself tries
     its two priority modes), then replayed with `cone_graph.replay` and
     `algorithms.common.replay`;
  4. a strict hit (|S'| < |S|) is only accepted if the scheduled program passes
     all in-process checks.

`--self-test` builds a synthetic *coupled* example: a shared helper value is the
exclusive cone of a target pair; pair surgery rebuilds both targets directly
from U0 (saving 1 value), while either single-target surgery cannot improve.
The test writes a subset CSV and runs `src/verify.py` + `research/joint-search/
replay.cjs` on it.

Usage (from competitions/santa-2026/):
    python research/v25-cone-surgery/cone_surgery.py --self-test
"""
from __future__ import annotations

import argparse
import csv
import json
import subprocess
import sys
from collections import defaultdict
from pathlib import Path

HERE = Path(__file__).resolve()
ROOT = next(p for p in HERE.parents if (p / "src" / "algorithms" / "cone_graph.py").exists())
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(HERE.parent))

from algorithms import cone_graph as cg  # noqa: E402
import screen_twostep as tw  # noqa: E402

DEFAULT_PUZZLES = "data/puzzles.csv"
DEFAULT_BASELINE = "experiments/v23-next/merged-v23-best-131410.csv"


# --------------------------------------------------------------------------- #
# derivation helpers
# --------------------------------------------------------------------------- #
def op_results(a, b, L):
    """All (op,x,y,value) with op(x,y)=value from operands {a,b}."""
    out = []
    for op, x, y in (
        ("+", a, b),
        ("+", b, a),
        ("-", a, b),
        ("-", b, a),
        ("*", a, b),
        ("*", b, a),
        ("/", a, b),
        ("/", b, a),
    ):
        if op == "+":
            z = x + y
        elif op == "-":
            z = x - y
        elif op == "*":
            z = x * y
        else:
            if not y or x % y:
                continue
            z = x // y
        if 0 < z <= L:
            out.append((z, op, x, y))
    return out


def find_derivation(t, extra, U0, L, deriv0):
    """Find one (op,a,b) with a,b in U0 union extra producing t (extra small)."""
    allowed = set(U0) | set(extra)
    if not extra and t in deriv0:
        return deriv0[t][0]
    # one operand in allowed, the other found by inverse lookup
    for a in allowed:
        for b in tw.inverse_candidates(t, a, L):
            if b in allowed and b != t and a != t:
                for z, op, x, y in op_results(a, b, L):
                    if z == t:
                        return (op, x, y)
        # self-operand pair a op a
        for z, op, x, y in op_results(a, a, L):
            if z == t and a != t:
                return (op, x, y)
    return None


# --------------------------------------------------------------------------- #
# materialise a screen hit
# --------------------------------------------------------------------------- #
def materialise(q, program, T, screen_result):
    """Turn a strict screen hit into g' + scheduled program.

    screen_result must have strict_hit=True and choice aligned with
    removed_targets.  Returns dict with ok / program / g / S.
    """
    starts, targets, L, R = q
    g, order = cg.graph(q, program)
    S = set(g)
    T = list(T)
    Tset = set(T)
    desc = tw.desc_targets(g, targets)
    C = {v for v in S if desc.get(v, frozenset()) <= Tset}
    U0 = (S - C) | set(starts)
    removed = [t for t in T if t in C]
    choice = screen_result["choice"]
    if choice is None:
        return {"ok": False, "error": "screen hit has no choice"}
    opt = {t: frozenset(o) for t, o in zip(removed, choice)}

    # dependency order among removed targets (option may name another removed t)
    rem_set = set(removed)
    pending = list(removed)
    done = []
    while pending:
        progress = False
        for t in list(pending):
            deps = opt[t] & rem_set
            if deps <= set(done):
                done.append(t)
                pending.remove(t)
                progress = True
        if not progress:
            return {"ok": False, "error": "cyclic option dependency"}
    removed = done

    # intermediates from options that are not removed targets -> must be in R1
    deriv0, R1 = tw.layer1(U0, L)
    N = set()
    for t in removed:
        for w in opt[t]:
            if w not in rem_set:
                if w not in R1:
                    return {"ok": False, "error": f"intermediate {w} not in R1"}
                N.add(w)

    g_new = {v: g[v] for v in U0 if v in g}
    for w in N:
        d = deriv0[w][0]
        g_new[w] = d
    for t in removed:
        d = find_derivation(t, set(opt[t]), U0, L, deriv0)
        if d is None:
            return {"ok": False, "error": f"no derivation found for {t} with {sorted(opt[t])}"}
        g_new[t] = d
    S_new = set(g_new)
    if S_new == S:
        return {"ok": False, "error": "value set unchanged"}

    # in-process structural checks before scheduling: closed + covers targets
    for v, (op, x, y) in g_new.items():
        for u in (x, y):
            if u not in S_new and u not in set(starts):
                return {"ok": False, "error": f"closedness broken: {v} depends on {u}"}
    produced = S_new | set(starts)
    missing = [t for t in targets if t not in produced]
    if missing:
        return {"ok": False, "error": f"targets missing after rebuild: {missing[:5]}"}

    # candidate scheduling orders
    topo = cg.reachable(q, g_new)
    if topo is None:
        return {"ok": False, "error": "reachable() returned None"}
    old_order = order
    orders = []
    od1 = {v: old_order.get(v, 10**6 + i) for i, v in enumerate(topo)}
    orders.append(("baseline-order+new", od1))
    orders.append(("topo", {v: i for i, v in enumerate(topo)}))
    orders.append(("reverse-topo", {v: len(topo) - i for i, v in enumerate(topo)}))
    # original order then appended new values in topo order
    new_only = [v for v in topo if v not in U0]
    od4 = {v: old_order.get(v, 10**6 + i) for i, v in enumerate(new_only)}
    orders.append(("baseline-order-appended", od4))

    prog = None
    used_order = None
    for name, od in orders:
        cand = cg.schedule(q, g_new, od, topo=topo)
        if cand is not None and len(cand) == len(S_new):
            prog = cand
            used_order = name
            break
    if prog is None:
        return {"ok": False, "error": "cone_graph.schedule returned None for all orders", "S_new": len(S_new)}

    checks = check_candidate(q, prog, S_new)
    if not checks["ok"]:
        return {"ok": False, "error": checks["error"], "checks": checks}
    return {
        "ok": True,
        "program": prog,
        "g": g_new,
        "S": S_new,
        "order_used": used_order,
        "checks": checks,
        "removed_values": sorted(C - S_new),
        "added_values": sorted(S_new - S),
        "removed_targets": removed,
        "cone_size": len(C),
        "new_size": len(S_new),
        "old_size": len(S),
        "delta": len(S) - len(S_new),
    }


def check_candidate(q, program, S_new):
    """cone_graph.replay + common.replay + value-set/target checks."""
    from algorithms.common import replay as common_replay

    starts, targets, L, R = q
    try:
        cg.replay(q, program)
    except Exception as exc:  # noqa: BLE001
        return {"ok": False, "error": f"cone_graph.replay: {exc}"}
    row = {
        "starting_values": json.dumps(list(starts)),
        "targets": json.dumps(list(targets)),
        "value_limit": str(L),
        "registers": str(R),
    }
    try:
        n = common_replay(row, program)
    except Exception as exc:  # noqa: BLE001
        return {"ok": False, "error": f"common.replay: {exc}"}
    if n != len(program):
        return {"ok": False, "error": "common.replay length mismatch"}
    # replay ourselves to compare the produced value set
    regs = list(starts) + [None] * (R - len(starts))
    seen = set()
    for op, a, b, d in program:
        x, y = regs[a], regs[b]
        z = {"+": x + y, "-": x - y, "*": x * y, "/": x // y}[op]
        seen.add(z)
        regs[d] = z
    produced = seen - set(starts)
    if produced != set(S_new):
        return {"ok": False, "error": "produced value set differs from S_new"}
    if not set(targets) <= seen | set(starts):
        return {"ok": False, "error": "missing targets"}
    return {"ok": True, "n": len(program), "n_values": len(produced)}


# --------------------------------------------------------------------------- #
# synthetic self-test: coupled pair surgery (single-target cannot improve)
# --------------------------------------------------------------------------- #
SELF_TEST = {
    "id": "syn_coupled_pair",
    "starting_values": [2, 3],
    "targets": [4, 9, 36, 12],
    "value_limit": 1000,
    "registers": 48,
    # 4=2+2, 9=3*3, 6=2*3, 36=6*6, 12=6+6  (5 values)
    "program": [["+", 0, 0, 4], ["*", 1, 1, 5], ["*", 0, 1, 6], ["*", 6, 6, 7], ["+", 6, 6, 8]],
    # T = {36, 12}: C = {6, 36, 12}; U0 = {2,3,4,9}; rebuild 36=4*9, 12=4*3 -> 2 new < 3
    "T": [36, 12],
    "expect_strict": True,
    "expect_new_size": 4,
    # single-target T = {36} or {12}: C = {36} / {12}; U0 still contains 6 ->
    # 36=6*6 / 12=6+6, cost 1 == |C| (no strict).  Only the coupled pair saves 1.
    "single_T": [36, 12],
}


def _row_from_case(case):
    return {
        "id": case["id"],
        "starting_values": json.dumps(case["starting_values"]),
        "targets": json.dumps(case["targets"]),
        "value_limit": str(case["value_limit"]),
        "registers": str(case["registers"]),
    }


def self_test(outdir="experiments/v25-cone-surgery/self-test"):
    outdir = Path(outdir)
    outdir.mkdir(parents=True, exist_ok=True)
    case = SELF_TEST
    row = _row_from_case(case)
    program = [list(x) for x in case["program"]]
    starts = case["starting_values"]
    targets = case["targets"]
    L = case["value_limit"]
    R = case["registers"]
    q = (starts, targets, L, R)
    cg.replay(q, program)
    from algorithms.common import replay as common_replay
    assert common_replay(row, program) == len(program)
    g, order = cg.graph(q, program)
    desc = tw.desc_targets(g, targets)
    report = {"test": "v25 cone-surgery synthetic coupled-pair example", "baseline": {"n": len(program), "values": sorted(g)}}

    # --- screens: pair is a strict hit, singles are not ----------------------- #
    def screen(T):
        S = set(g)
        Tset = set(T)
        C = {v for v in S if desc.get(v, frozenset()) <= Tset}
        U0 = (S - C) | set(starts)
        deriv0, R1 = tw.layer1(U0, L)
        removed = [t for t in T if t in C]
        opt_lists = [tw.options_for_target(t, U0, deriv0, R1, set(removed), L) for t in removed]
        best = tw.min_union(removed, opt_lists)
        return {
            "T": list(T),
            "cone": sorted(C),
            "cone_size": len(C),
            "removed": removed,
            "two_step_cost": best["cost"],
            "two_step_saving": (len(C) - best["cost"]) if best["cost"] is not None else None,
            "strict_hit": bool(best["cost"] is not None and best["cost"] < len(C)),
            "choice": [sorted(o) for o in best["choice"]] if best["choice"] else None,
            "best": best,
        }

    pair = screen(case["T"])
    singles = [screen([t]) for t in case["single_T"]]
    report["screens"] = {
        "pair": {k: pair[k] for k in ("T", "cone", "cone_size", "two_step_cost", "two_step_saving", "strict_hit", "choice")},
        "singles": [
            {k: s[k] for k in ("T", "cone", "cone_size", "two_step_cost", "two_step_saving", "strict_hit")} for s in singles
        ],
    }
    ok = pair["strict_hit"] and all(not s["strict_hit"] for s in singles)
    report["coupling_ok"] = ok

    # --- materialise + schedule + replay --------------------------------------
    mat = materialise(q, program, case["T"], pair)
    report["materialise_ok"] = mat["ok"]
    if mat["ok"]:
        report["candidate"] = {
            "program": mat["program"],
            "n": len(mat["program"]),
            "old_size": mat["old_size"],
            "new_size": mat["new_size"],
            "delta": mat["delta"],
            "removed_values": mat["removed_values"],
            "added_values": mat["added_values"],
            "order_used": mat["order_used"],
            "checks": mat["checks"],
            "g": {str(k): list(v) for k, v in mat["g"].items()},
        }
        assert mat["new_size"] == case["expect_new_size"]
        assert mat["delta"] == 1
        ok = ok and mat["new_size"] < mat["old_size"] and mat["checks"]["ok"]

    # --- write subset CSVs and run official verifier + bigint replay ---------- #
    puzzles_csv = outdir / "coupled-puzzles.csv"
    baseline_csv = outdir / "coupled-baseline.csv"
    improved_csv = outdir / "coupled-improved.csv"
    with open(puzzles_csv, "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["id", "starting_values", "targets", "value_limit", "registers"])
        w.writerow([row["id"], row["starting_values"], row["targets"], row["value_limit"], row["registers"]])
    with open(baseline_csv, "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["id", "program"])
        w.writerow([row["id"], json.dumps(program, separators=(",", ":"))])
    if mat["ok"]:
        with open(improved_csv, "w", newline="") as f:
            w = csv.writer(f)
            w.writerow(["id", "program"])
            w.writerow([row["id"], json.dumps(mat["program"], separators=(",", ":"))])

    report["validation"] = {}
    if mat["ok"]:
        v = subprocess.run(
            [sys.executable, "src/verify.py", str(puzzles_csv), str(improved_csv)],
            capture_output=True,
            text=True,
            cwd=str(ROOT),
        )
        report["validation"]["verify_improved_rc"] = v.returncode
        report["validation"]["verify_improved_stdout"] = v.stdout.strip()
        (outdir / "verify-improved.python.json").write_text(v.stdout)
        v0 = subprocess.run(
            [sys.executable, "src/verify.py", str(puzzles_csv), str(baseline_csv)],
            capture_output=True,
            text=True,
            cwd=str(ROOT),
        )
        report["validation"]["verify_baseline_stdout"] = v0.stdout.strip()
        (outdir / "verify-baseline.python.json").write_text(v0.stdout)
        r = subprocess.run(
            ["node", "research/joint-search/replay.cjs", str(puzzles_csv), str(improved_csv)],
            capture_output=True,
            text=True,
            cwd=str(ROOT),
        )
        report["validation"]["replay_improved_rc"] = r.returncode
        report["validation"]["replay_improved_stdout"] = r.stdout.strip()
        report["validation"]["replay_improved_stderr"] = r.stderr.strip()
        (outdir / "replay-improved.bigint.json").write_text(r.stdout)
        r0 = subprocess.run(
            ["node", "research/joint-search/replay.cjs", str(puzzles_csv), str(baseline_csv)],
            capture_output=True,
            text=True,
            cwd=str(ROOT),
        )
        report["validation"]["replay_baseline_stdout"] = r0.stdout.strip()
        (outdir / "replay-baseline.bigint.json").write_text(r0.stdout)
        try:
            vi = json.loads(v.stdout)
            ri = json.loads(r.stdout)
            same = (
                vi["validated"] == 1 and vi["score"] == mat["new_size"]
                and ri["validated"] == 1 and ri["score"] == mat["new_size"]
                and vi["submission_sha256"] == ri["submission_sha256"]
            )
            report["validation"]["cross_checked_ok"] = bool(same)
            ok = ok and same
        except Exception as exc:  # noqa: BLE001
            report["validation"]["parse_error"] = repr(exc)
            ok = False

    report["ok"] = bool(ok)
    (outdir / "self-test.json").write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps(report, indent=2)[:4000])
    print("self-test ok:", report["ok"])
    return 0 if report["ok"] else 1


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--self-test", action="store_true")
    ap.add_argument("--outdir", default="experiments/v25-cone-surgery/self-test")
    args = ap.parse_args()
    if args.self_test:
        return self_test(args.outdir)
    ap.print_help()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
