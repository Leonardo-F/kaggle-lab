#!/usr/bin/env python3
"""v25 / cone-surgery: local shortcut MILP on best single-target and pair cones.

`scan_local.py` covers the top candidates by |C(T)| (for the 5 high-gap puzzles
those are triples).  This script uses `screen-5-all.json` (all candidates from
`screen_cones.py`) and runs the same local MILP on the best 3 single-target and
best 3 pair cones of each puzzle (by |C(T)|), so all three T sizes are covered.

Usage (from competitions/santa-2026/):
    python research/v25-cone-surgery/scan_local_sizes.py \
      --screen experiments/v25-cone-surgery/screen-5-all.json \
      --out experiments/v25-cone-surgery/local-scan-sizes-5.json
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve()
sys.path.insert(0, str(HERE.parent))

import local_milp as lm  # noqa: E402
import scan_local as sl  # noqa: E402


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--screen", default="experiments/v25-cone-surgery/screen-5-all.json")
    ap.add_argument("--puzzles", default="data/puzzles.csv")
    ap.add_argument("--baseline", default="experiments/v23-next/merged-v23-best-131410.csv")
    ap.add_argument("--per-size", type=int, default=3)
    ap.add_argument("--time-limit", type=float, default=30.0)
    ap.add_argument("--out", default="experiments/v25-cone-surgery/local-scan-sizes-5.json")
    args = ap.parse_args()

    screen = json.loads(Path(args.screen).read_text())
    puzzles = lm.load_rows(args.puzzles)
    programs = lm.load_programs(args.baseline)
    report = {
        "inputs": {"screen": args.screen, "puzzles": args.puzzles, "baseline": args.baseline},
        "config": {"per_size": args.per_size, "time_limit": args.time_limit},
        "cases": {},
    }
    t0 = time.time()
    n = 0
    hits = []
    for pid, e in screen["puzzles"].items():
        cands = e["candidates"]
        picks = []
        for size in (1, 2, 3):
            arr = [c for c in cands if len(c["T"]) == size]
            arr.sort(key=lambda c: (-c["cone_size"], c["T"]))
            picks.extend((size, c) for c in arr[: args.per_size])
        cases = []
        for size, c in picks:
            r = sl.run_case(e, puzzles[pid], programs[pid], c["T"], args.time_limit)
            r["size"] = size
            cases.append(r)
            n += 1
            if r.get("improved"):
                hits.append({"id": pid, **r})
                print("STRICT HIT", pid, c["T"], r["objective"], flush=True)
            print(
                f"{pid} size={size} |C|={r['cone_size']} P={r['n_P']} nz={r['nz']} -> {r['status']} "
                f"obj={r.get('objective')} ({r['solve_s']}s)",
                flush=True,
            )
        report["cases"][pid] = cases
        print(f"  [{pid} done] elapsed={time.time() - t0:.0f}s", flush=True)
    report["summary"] = {
        "cases": n,
        "strict_hits": len(hits),
        "hit_detail": [{k: h.get(k) for k in ("id", "T", "objective", "cone_size")} for h in hits],
        "proved_no_strict_improvement": sum(1 for cs in report["cases"].values() for c in cs if c.get("proved_no_strict_improvement")),
        "elapsed_s": round(time.time() - t0, 1),
    }
    Path(args.out).parent.mkdir(parents=True, exist_ok=True)
    Path(args.out).write_text(json.dumps(report, indent=2) + "\n")
    print("summary:", json.dumps(report["summary"])[:800])
    print("wrote", args.out)


if __name__ == "__main__":
    raise SystemExit(main())
