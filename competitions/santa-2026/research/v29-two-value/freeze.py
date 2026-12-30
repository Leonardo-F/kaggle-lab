#!/usr/bin/env python3
"""Freeze the v29 two-new-value dev / check cohorts from the remaining unused pool."""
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
DONOR = ROOT / "experiments" / "v19-full" / "v19.csv"
PUZZLES_SHA = "b0c70d849eca078a0e1cf9a4f7b47fd40b7435663f6f84de6725f84724500428"
BASELINE_SHA = "b6087bf0672edf32c46d0480d9348dd8f6fd77bd09d316cb2a30efcdf8758221"
DONOR_SHA = "4bd4c2cec21b7a03b276fe757d383d88cd73efa8925c663eb0fc4c87d52b0621"
PREFIX = "santa-v29-two-value-v1|"
STRATA = ("independent", "bands", "compact")
QUOTA = {"independent": 4, "bands": 4, "compact": 8}
TESTCUT_DEV = [
    "scored_0064", "scored_0025", "scored_0175", "scored_0079", "scored_0329",
    "scored_0510", "scored_0406", "scored_0429", "scored_0694", "scored_0546",
    "scored_0493", "scored_0264", "scored_0110", "scored_0148", "scored_0030",
    "scored_0513", "scored_0001", "scored_0628", "scored_0763", "scored_0013",
    "scored_0398", "scored_0273", "scored_0745", "scored_0703",
]
TESTCUT_PRIOR = [
    "scored_0731", "scored_0950", "scored_0534", "scored_0994", "scored_0715",
    "scored_0862", "scored_0052", "scored_0496", "scored_0164", "scored_0467",
    "scored_0978", "scored_0524",
]
GATE = {
    "budget_cpu_seconds_per_puzzle_per_arm": 20.0,
    "hard_cpu_seconds_per_puzzle_per_arm": 24.0,
    "controls": ["single-new"],
    "min_net_saved_vs_control": 4,
    "min_strict_win_puzzles_vs_control": 2,
    "after_removing_largest_win_min": 1,
    "dual_replay_all_valid": True,
    "must_not_worsen_baseline": True,
}


def sha(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def ids_hash(ids) -> str:
    return hashlib.sha256("".join(x + "\n" for x in ids).encode()).hexdigest()


def main():
    rows = list(csv.DictReader(open(PUZZLES, newline="")))
    assert len(rows) == 1000 and len({r["id"] for r in rows}) == 1000
    assert sha(PUZZLES) == PUZZLES_SHA and sha(BASELINE) == BASELINE_SHA and sha(DONOR) == DONOR_SHA

    v22 = json.loads((ROOT / "research/v22-roadmap/cohorts.json").read_text())
    v26 = json.loads((ROOT / "research/v26-blocked-hub/freeze.json").read_text())
    excluded = v22_cohorts.collect_exclusions(rows)
    used = (excluded | set(v22["dev"]) | set(v22["holdout"]) |
            set(json.loads((ROOT / "research/v23-next/signal/cohort.json").read_text())["ids"]) |
            set(r["id"] for r in csv.DictReader(open(ROOT / "research/v23-next/gap200/puzzles-gap200.csv", newline=""))) |
            set(TESTCUT_DEV) | set(TESTCUT_PRIOR) | set(v26["dev"]) | set(v26["check"]))
    ids_all = {r["id"] for r in rows}
    used_in = used & ids_all
    pool = [r for r in rows if r["id"] not in used_in]
    groups = {s: sorted((r for r in pool if v22_cohorts.stratum(r) == s),
                        key=lambda r: hashlib.sha256((PREFIX + r["id"]).encode()).digest())
              for s in STRATA}
    dev, check = [], []
    for s in STRATA:
        qt = QUOTA[s]
        dev += [r["id"] for r in groups[s][:qt]]
        check += [r["id"] for r in groups[s][qt:2 * qt]]
    assert len(dev) == len(check) == 16 and not (set(dev) & set(check))
    assert not ((set(dev) | set(check)) & used_in)
    by_id = {r["id"]: r for r in rows}
    names = list(rows[0].keys())
    for name, ids in (("dev", dev), ("check", check)):
        with open(HERE / f"{name}_puzzles.csv", "w", newline="") as f:
            w = csv.DictWriter(f, names, lineterminator="\n")
            w.writeheader(); w.writerows(by_id[i] for i in ids)
    out = {
        "schema": 1,
        "purpose": "v29 two-new-value hypothesis: frozen dev/check (16 each) from remaining unused pool",
        "created_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "puzzles": {"path": "data/puzzles.csv", "sha256": PUZZLES_SHA, "n": 1000},
        "baseline": {"path": "experiments/v28-v21-pass/out.csv", "sha256": BASELINE_SHA, "score": 131362},
        "donor": {"path": "experiments/v19-full/v19.csv", "sha256": DONOR_SHA, "score": 137031},
        "excluded": {"used_in_puzzles": len(used_in),
                     "v22_and_v23_and_testcut": len((excluded | set(v22["dev"]) | set(v22["holdout"]) |
                         set(json.loads((ROOT / "research/v23-next/signal/cohort.json").read_text())["ids"]) | set(TESTCUT_DEV) | set(TESTCUT_PRIOR)) & ids_all),
                     "v26_dev_check": 48,
                     "ids_sha256": ids_hash(sorted(used_in))},
        "pool": {"n": len(pool),
                 "available_by_stratum": {s: len(groups[s]) for s in STRATA},
                 "ids_sha256": ids_hash(sorted(r["id"] for r in pool))},
        "selection_rule": "within V18 stratum sort unused pool by SHA-256(prefix + id); take quota for dev then next quota for check",
        "prefix": PREFIX, "quota": QUOTA,
        "dev": dev, "check": check,
        "dev_sha256": ids_hash(dev), "check_sha256": ids_hash(check),
        "dev_puzzles_sha256": sha(HERE / "dev_puzzles.csv"), "check_puzzles_sha256": sha(HERE / "check_puzzles.csv"),
        "gate": GATE,
        "notes": {"unused_definition": "not in v22 exclusions/dev/holdout, v23 signal/gap200, testcut, v26 dev/check; all 1000 participated in v21 passes",
                  "check_is_sealed": "check is not run unless every dev gate passes"},
    }
    (HERE / "freeze.json").write_text(json.dumps(out, indent=2) + "\n")
    print(json.dumps({k: out[k] for k in ("pool", "dev", "check", "dev_sha256", "check_sha256")}, indent=2))
    print("wrote", HERE / "freeze.json")


if __name__ == "__main__":
    main()
