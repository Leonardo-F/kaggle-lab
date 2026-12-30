#!/usr/bin/env python3
"""v25 / cone-surgery: batch-run the local shortcut MILP over candidate cones.

Reads the top candidates of `analyze_cones.py --out .../cone-survey.json`
(per puzzle, ranked by |C(T)|), and for each runs the local_milp model:

    U = U0  union  C(T)  union  P
    P = R1 values occurring in <=2-step derivations of any c in C(T)

The MILP objective is the number of new values selected from C(T) union P; U0 is
free.  `optimal == |C(T)|` means no strict improvement inside this universe
(and its sibling equal-length value sets are reported); `optimal < |C(T)|` is a
strict-improvement candidate that still has to be scheduled and replayed.

Usage (from competitions/santa-2026/):
    python research/v25-cone-surgery/scan_local.py \
      --survey experiments/v25-cone-surgery/cone-survey.json \
      --top 8 --time-limit 30 \
      --out experiments/v25-cone-surgery/local-scan-5.json
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

import numpy as np
from scipy.optimize import milp

HERE = Path(__file__).resolve()
sys.path.insert(0, str(HERE.parent))

import local_milp as lm  # noqa: E402
from algorithms import cone_graph as cg  # noqa: E402


def run_case(survey_entry, row, program, T, time_limit):
    starts = json.loads(row["starting_values"])
    targets = json.loads(row["targets"])
    L = int(row["value_limit"])
    R = int(row["registers"])
    q = (starts, targets, L, R)
    g, order = cg.graph(q, program)
    desc = lm.desc_targets(g, targets)
    S = set(g)
    Tset = set(T)
    C = {v for v in S if desc.get(v, frozenset()) <= Tset}
    U0 = (S - C) | set(starts)
    t0 = time.time()
    deriv0 = lm.layer1(U0, L)
    R1 = set(deriv0)
    P, direct, per_c = lm.find_shortcut_pool(C, U0, R1, L)
    pool_s = time.time() - t0
    t1 = time.time()
    model = lm.build_model(q, C, P, U0, L)
    build_s = time.time() - t1
    t2 = time.time()
    res = milp(
        model["c"],
        integrality=model["integrality"],
        bounds=model["bounds"],
        constraints=model["constraints"],
        options={"time_limit": float(time_limit), "mip_rel_gap": 0.0, "disp": False, "presolve": True},
    )
    solve_s = time.time() - t2
    out = {
        "T": T,
        "cone_size": len(C),
        "n_U0": len(U0),
        "n_R1": len(R1),
        "n_P": len(P),
        "nx": model["nx"],
        "nz": model["nz"],
        "nvar": model["nvar"],
        "rows": model["rows"],
        "pool_s": round(pool_s, 2),
        "build_s": round(build_s, 2),
        "solve_s": round(solve_s, 2),
        "status_code": int(res.status),
        "status": {0: "optimal", 1: "time_limit", 2: "infeasible", 3: "unbounded", 4: "other"}.get(int(res.status), str(res.status)),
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
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--survey", default="experiments/v25-cone-surgery/cone-survey.json")
    ap.add_argument("--puzzles", default="data/puzzles.csv")
    ap.add_argument("--baseline", default="experiments/v23-next/merged-v23-best-131410.csv")
    ap.add_argument("--top", type=int, default=8, help="top candidates per puzzle (by cone size)")
    ap.add_argument("--time-limit", type=float, default=30.0)
    ap.add_argument("--out", default="experiments/v25-cone-surgery/local-scan-5.json")
    args = ap.parse_args()

    survey = json.loads(Path(args.survey).read_text())
    puzzles = lm.load_rows(args.puzzles)
    programs = lm.load_programs(args.baseline)
    report = {
        "inputs": {
            "survey": args.survey,
            "puzzles": args.puzzles,
            "baseline": args.baseline,
            "puzzles_sha256": lm.sha256_path(args.puzzles),
            "baseline_sha256": lm.sha256_path(args.baseline),
        },
        "config": {"top": args.top, "time_limit": args.time_limit},
        "cases": {},
    }
    t0 = time.time()
    hits = []
    n = 0
    for pid, e in survey["puzzles"].items():
        cands = e["top_candidates"][: args.top]
        cases = []
        for c in cands:
            T = c["T"]
            if c["cone_size"] != len([v for v in c["cone_values"]]):
                pass
            r = run_case(e, puzzles[pid], programs[pid], T, args.time_limit)
            r["T"] = T
            cases.append(r)
            n += 1
            if r.get("improved"):
                hits.append({"id": pid, **r})
                print("STRICT HIT", pid, T, r["objective"], flush=True)
            print(
                f"{pid} |C|={r['cone_size']} T={len(T)} P={r['n_P']} nz={r['nz']} "
                f"-> {r['status']} obj={r.get('objective')} ({r['solve_s']}s)",
                flush=True,
            )
        report["cases"][pid] = cases
        print(f"  [{pid} done] elapsed={time.time() - t0:.0f}s", flush=True)
    report["summary"] = {
        "puzzles": len(report["cases"]),
        "cases": n,
        "strict_hits": len(hits),
        "hit_detail": [{k: h.get(k) for k in ("id", "T", "objective", "cone_size")} for h in hits],
        "proved_no_strict_improvement": sum(1 for cs in report["cases"].values() for c in cs if c.get("proved_no_strict_improvement")),
        "elapsed_s": round(time.time() - t0, 1),
    }
    Path(args.out).parent.mkdir(parents=True, exist_ok=True)
    Path(args.out).write_text(json.dumps(report, indent=2) + "\n")
    print("summary:", json.dumps(report["summary"])[:1000])
    print("wrote", args.out)


if __name__ == "__main__":
    raise SystemExit(main())
