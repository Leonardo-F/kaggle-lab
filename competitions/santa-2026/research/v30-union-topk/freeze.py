#!/usr/bin/env python3
"""Freeze the v30 union-topK dev/check sample (gap-ordered remaining unused pool).

The pool is the 304 puzzles left after all previously recorded structural
cohorts (v22 exclusions/dev/holdout, v23 signal/gap200, testcut, v26 dev/check,
v29 dev/check).  We order the pool by public-frontier gap (frontier steps are
only a sorting reference, never an input program):
    gap = len(current baseline program) - public frontier steps
tie-break by SHA-256("santa-v30-union-topk-v1|" + id).  Top 12 = dev, next 12 = check.
"""
from __future__ import annotations

import csv
import hashlib
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT / "research" / "v22-roadmap"))
import cohorts as v22_cohorts  # noqa: E402

PUZZLES = ROOT / "data" / "puzzles.csv"
BASELINE = ROOT / "experiments" / "v28-v21-pass" / "out.csv"
FRONTIER = Path("/tmp/frontier/frontier_ledger.csv")
PUZZLES_SHA = "b0c70d849eca078a0e1cf9a4f7b47fd40b7435663f6f84de6725f84724500428"
BASELINE_SHA = "b6087bf0672edf32c46d0480d9348dd8f6fd77bd09d316cb2a30efcdf8758221"
PREFIX = "santa-v30-union-topk-v1|"
TESTCUT_DEV = ["scored_0064", "scored_0025", "scored_0175", "scored_0079", "scored_0329",
    "scored_0510", "scored_0406", "scored_0429", "scored_0694", "scored_0546", "scored_0493",
    "scored_0264", "scored_0110", "scored_0148", "scored_0030", "scored_0513", "scored_0001",
    "scored_0628", "scored_0763", "scored_0013", "scored_0398", "scored_0273", "scored_0745", "scored_0703"]
TESTCUT_PRIOR = ["scored_0731", "scored_0950", "scored_0534", "scored_0994", "scored_0715",
    "scored_0862", "scored_0052", "scored_0496", "scored_0164", "scored_0467", "scored_0978", "scored_0524"]

GATE = {
    "budget_wall_seconds_per_puzzle_per_arm": 30.0,
    "hard_cpu_seconds_per_puzzle_per_arm": 36.0,
    "controls": ["k1-union"],
    "min_net_saved_vs_control": 4,
    "min_strict_win_puzzles_vs_control": 2,
    "after_removing_largest_win_min": 1,
    "dual_replay_all_valid": True,
}


def sha(p): return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def main():
    rows = list(csv.DictReader(open(PUZZLES, newline="")))
    assert len(rows) == 1000 and sha(PUZZLES) == PUZZLES_SHA and sha(BASELINE) == BASELINE_SHA
    assert FRONTIER.exists(), FRONTIER
    v22 = json.loads((ROOT / "research/v22-roadmap/cohorts.json").read_text())
    v26 = json.loads((ROOT / "research/v26-blocked-hub/freeze.json").read_text())
    v29 = json.loads((ROOT / "research/v29-two-value/freeze.json").read_text())
    used = (v22_cohorts.collect_exclusions(rows) | set(v22["dev"]) | set(v22["holdout"]) |
            set(json.loads((ROOT / "research/v23-next/signal/cohort.json").read_text())["ids"]) |
            set(r["id"] for r in csv.DictReader(open(ROOT / "research/v23-next/gap200/puzzles-gap200.csv", newline=""))) |
            set(TESTCUT_DEV) | set(TESTCUT_PRIOR) | set(v26["dev"]) | set(v26["check"]) |
            set(v29["dev"]) | set(v29["check"]))
    ids_all = {r["id"] for r in rows}
    pool = [r for r in rows if r["id"] not in used]
    assert len(pool) == 304, len(pool)
    H = {r["id"]: json.loads(r["program"]) for r in csv.DictReader(open(BASELINE, newline=""))}
    fr = {r["id"]: int(r["steps"]) for r in csv.DictReader(open(FRONTIER, newline=""))}
    ordered = sorted(pool, key=lambda r: (-(len(H[r["id"]]) - fr[r["id"]]),
                        hashlib.sha256((PREFIX + r["id"]).encode()).digest()))
    dev = [r["id"] for r in ordered[:12]]
    check = [r["id"] for r in ordered[12:24]]
    by_id = {r["id"]: r for r in rows}
    names = list(rows[0].keys())
    for name, ids in (("dev", dev), ("check", check)):
        with open(HERE / f"{name}_puzzles.csv", "w", newline="") as f:
            w = csv.DictWriter(f, names, lineterminator="\n"); w.writeheader()
            w.writerows(by_id[i] for i in ids)
    out = {
        "schema": 1, "purpose": "v30 wider multi-parent union-exact (top-K archived value sets)",
        "created_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "puzzles": {"path": "data/puzzles.csv", "sha256": PUZZLES_SHA},
        "baseline": {"path": "experiments/v28-v21-pass/out.csv", "sha256": BASELINE_SHA, "score": 131362},
        "pool": {"n": len(pool), "ids_sha256": hashlib.sha256("\n".join(sorted(r["id"] for r in pool)).encode()).hexdigest()},
        "selection_rule": "pool ordered by (current len - public frontier steps) desc, tie SHA-256(prefix+id); top 12 dev, next 12 check",
        "prefix": PREFIX,
        "dev": dev, "check": check,
        "dev_gaps": {i: len(H[i]) - fr[i] for i in dev},
        "check_gaps": {i: len(H[i]) - fr[i] for i in check},
        "dev_sha256": hashlib.sha256("".join(i + "\n" for i in dev).encode()).hexdigest(),
        "check_sha256": hashlib.sha256("".join(i + "\n" for i in check).encode()).hexdigest(),
        "dev_puzzles_sha256": sha(HERE / "dev_puzzles.csv"),
        "check_puzzles_sha256": sha(HERE / "check_puzzles.csv"),
        "gate": GATE,
        "notes": {"frontier_use": "public frontier steps only order the pool; no public program is read or used as input",
                  "unused_definition": "not in any recorded structural cohort: v22 exclusions/dev/holdout, v23 signal/gap200, testcut, v26 and v29 dev/check; all 1000 participated in earlier v21 passes"},
    }
    (HERE / "freeze.json").write_text(json.dumps(out, indent=2) + "\n")
    print(json.dumps({k: out[k] for k in ("pool", "dev", "check", "dev_gaps", "check_gaps",
                                          "dev_sha256", "check_sha256")}, indent=2))


if __name__ == "__main__":
    main()
