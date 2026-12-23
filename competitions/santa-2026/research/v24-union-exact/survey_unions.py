#!/usr/bin/env python3
"""v24 union-exact / survey: enumerate candidate two-parent unions and their model scale.

For each requested puzzle id, the base value set S (from the baseline CSV) is
combined with archived value sets from `experiments/v23-next/variants/variants.jsonl`
(one or two at a time) and the reduced MILP size (nx / nz / rows) is measured.

This is a *planning* helper: it does not solve any MILP.  It writes a JSON
survey and can emit a plan file for `union_exact.py`.

Usage (from competitions/santa-2026/):
    python research/v24-union-exact/survey_unions.py \
        --ids scored_0729,scored_0610,scored_0771,scored_0257,scored_0979 \
        --pairs --max-union 450 \
        --out experiments/v24-union-exact/survey.json
"""
from __future__ import annotations

import argparse
import csv
import itertools
import json
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve()
sys.path.insert(0, str(HERE.parent))

import union_exact as ux  # noqa: E402

DEFAULT_BASELINE = "experiments/v23-next/merged-v23-best-131426.csv"
DEFAULT_VARIANTS = "experiments/v23-next/variants/variants.jsonl"
DEFAULT_FRONTIER = "/tmp/frontier/frontier_ledger.csv"


def load_frontier(path):
    p = Path(path)
    if not p.exists():
        return {}
    with open(p, newline="") as f:
        return {r["id"]: r for r in csv.DictReader(f)}


def model_scale(U, starts, targets, L, S):
    m = ux.build_model(sorted(U), starts, targets, L)
    return {
        "U": len(U),
        "nx": m["nx"],
        "nz": m["nz"],
        "rows": m["n_rows"],
        "free": len(m["free_deriv"]),
        "forced": len(m["forced"]),
        "added_over_S": len(U - (set(S) | set(starts) | set(targets))),
    }


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--puzzles", default="data/puzzles.csv")
    ap.add_argument("--baseline", default=DEFAULT_BASELINE)
    ap.add_argument("--variants", default=DEFAULT_VARIANTS)
    ap.add_argument("--ids", default="scored_0729,scored_0610,scored_0771")
    ap.add_argument("--frontier", default=DEFAULT_FRONTIER)
    ap.add_argument("--pairs", action="store_true", help="also measure all 2-variant unions")
    ap.add_argument("--max-union", type=int, default=450, help="skip unions larger than this")
    ap.add_argument("--out", default="experiments/v24-union-exact/survey.json")
    ap.add_argument("--plan-out", default=None, help="optional: write a suggested union plan")
    args = ap.parse_args()

    puzzles = ux.load_puzzles(args.puzzles)
    programs = ux.load_programs(args.baseline)
    variants = ux.load_variants(args.variants)
    frontier = load_frontier(args.frontier)

    ids = [x.strip() for x in args.ids.split(",") if x.strip()]
    report = {
        "created": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
        "baseline": args.baseline,
        "baseline_sha256": ux.sha256_path(Path(args.baseline)),
        "variants": args.variants,
        "variants_sha256": ux.sha256_path(Path(args.variants)),
        "max_union": args.max_union,
        "puzzles": {},
    }
    plan = {}

    for pid in ids:
        row = puzzles[pid]
        starts = json.loads(row["starting_values"])
        targets = json.loads(row["targets"])
        L = int(row["value_limit"])
        S, _trace, _dup = ux.distinct_values(starts, programs[pid])
        S = set(S)
        f = frontier.get(pid, {})
        entry = {
            "|S|": len(S),
            "len": len(programs[pid]),
            "frontier_steps": int(f["steps"]) if f else None,
            "gap": (len(programs[pid]) - int(f["steps"])) if f else None,
            "lower_bound": int(f["lower_bound"]) if f else None,
            "n_variants": len(variants.get(pid, [])),
            "core_scale": model_scale(set(S) | set(starts), starts, targets, L, S),
            "singles": [],
            "pairs": [],
        }
        vs = [set(r["values"]) for r in variants.get(pid, [])]
        for i, V in enumerate(vs):
            U = set(S) | set(starts) | set(targets) | V
            if len(U) > args.max_union:
                continue
            ms = model_scale(U, starts, targets, L, S)
            entry["singles"].append(
                {
                    "index": i,
                    "|V|": len(V),
                    "jaccard_S": round(len(V & S) / len(V | S), 4),
                    "values_sha256": ux.sha256_values(V),
                    **ms,
                }
            )
        if args.pairs and len(vs) >= 2:
            for i, j in itertools.combinations(range(len(vs)), 2):
                U = set(S) | set(starts) | set(targets) | vs[i] | vs[j]
                if len(U) > args.max_union:
                    continue
                ms = model_scale(U, starts, targets, L, S)
                entry["pairs"].append(
                    {"indices": [i, j], "|U|": len(U), **{k: ms[k] for k in ("nx", "nz", "rows", "added_over_S")}}
                )
        entry["pairs"].sort(key=lambda x: (x["|U|"], x["nz"]))
        entry["singles"].sort(key=lambda x: (x["U"], x["nz"]))
        report["puzzles"][pid] = entry

        # --- simple deterministic suggestions ---------------------------------
        # (a) closest single variant (highest jaccard)
        if entry["singles"]:
            a = max(entry["singles"], key=lambda x: (x["jaccard_S"], -x["U"]))
            plan.setdefault(pid, {})["suggest_single_closest"] = [a["index"]]
            # (b) single variant adding most values (largest U still <= max)
            b = max(entry["singles"], key=lambda x: (x["added_over_S"], -x["U"]))
            plan[pid]["suggest_single_most_new"] = [b["index"]]
        if entry["pairs"]:
            # (c) pair with most added values within cap
            p = max(entry["pairs"], key=lambda x: (x["added_over_S"], -x["|U|"]))
            plan[pid]["suggest_pair_most_new"] = p["indices"]
        print(
            f"{pid}: |S|={len(S)} gap={entry['gap']} variants={entry['n_variants']} "
            f"singles={len(entry['singles'])} pairs={len(entry['pairs'])}",
            flush=True,
        )

    report["plan_suggestions"] = plan
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(report, indent=2) + "\n")
    print("wrote", out)
    if args.plan_out:
        Path(args.plan_out).write_text(json.dumps(plan, indent=2) + "\n")
        print("wrote", args.plan_out)


if __name__ == "__main__":
    raise SystemExit(main())
