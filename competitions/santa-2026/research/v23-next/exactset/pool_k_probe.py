#!/usr/bin/env python3
"""Appendix probe for v23-next/exactset: how does the pool size K scale?

Same model/extraction as exact_proto.py, but sweeps several K (top-K one-step
candidates) on one puzzle and saves the per-K MILP status / objective / bound /
time / model size to JSON.  This is the evidence behind the report's "larger K"
paragraph; the main table is produced by exact_proto.py.

Usage (from competitions/santa-2026/):
    python research/v23-next/exactset/pool_k_probe.py --id scored_0515 \
        --ks 16,24,32 --time-limit 120 \
        --out experiments/v23-next/exactset/pool-k-probe-0515.json
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve()
sys.path.insert(0, str(HERE.parent))
sys.path.insert(0, str(HERE.parents[3] / "src"))

import exact_proto as ep  # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--puzzles", default=ep.DEFAULT_PUZZLES)
    ap.add_argument("--baseline", default=ep.DEFAULT_BASELINE)
    ap.add_argument("--id", required=True)
    ap.add_argument("--ks", default="16,24,32")
    ap.add_argument("--time-limit", type=float, default=120.0)
    ap.add_argument("--out", required=True)
    args = ap.parse_args()

    puzzles = ep.load_puzzles(args.puzzles)
    progs = ep.load_programs(args.baseline)
    row = puzzles[args.id]
    view = ep.puzzle_view(row)
    starts, targets, L = view["starts"], view["targets"], view["L"]
    S, trace, dup = ep.distinct_values(starts, progs[args.id])
    S = set(S)
    V0 = sorted(S | set(starts))

    report = {
        "created": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
        "id": args.id,
        "baseline_len": len(progs[args.id]),
        "S": len(S),
        "duplicate_defs": dup,
        "solver": ep.SOLVER_NAME,
        "time_limit_s": args.time_limit,
        "ks": [int(k) for k in args.ks.split(",") if k.strip()],
        "results": {},
    }
    for K in report["ks"]:
        t0 = time.time()
        top, info = ep.rank_candidates(V0, S, targets, L, K)
        U = sorted(S | set(starts) | set(top))
        r = ep.solve_stage(row, S, U, args.time_limit, "pool", extra={"K": K, "pool": info, "pool_members": top})
        r.pop("program", None)
        r.pop("removed_values", None)
        r.pop("added_values", None)
        r["wall_s"] = round(time.time() - t0, 3)
        report["results"][str(K)] = r
        print(f"{args.id} K={K} status={r.get('status')} objective={r.get('objective')} "
              f"bound={r.get('bound')} nodes={r.get('nodes')} solve_s={r.get('solve_s')} "
              f"wall_s={r['wall_s']} selected={r.get('selected')} improved={r.get('improved')} "
              f"nx={r.get('n_x')} nz={r.get('n_z')}", flush=True)

    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(report, indent=2) + "\n")
    print(f"wrote {out}")


if __name__ == "__main__":
    main()
