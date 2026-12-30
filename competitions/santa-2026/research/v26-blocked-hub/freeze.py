#!/usr/bin/env python3
"""Freeze v26 blocked-hub dev / check cohorts from the previously unused pool.

The pool is all 1,000 official puzzles minus every cohort / exclusion that
this repository records for prior structural experiments:

  * v22 roadmap exclusions (``research/v22-roadmap/cohorts.py``), dev + holdout
  * v23 signal 100-puzzle cohort (``research/v23-next/signal/cohort.json``)
  * v23 gap200 inputs (``research/v23-next/gap200/puzzles-gap200.csv``)
  * the 24 testcut dev and 12 prior ids recorded in the supplied zip
    (``testcut/evidence/freeze.json``)

Every remaining puzzle is stratified with the same V18 layer rule used by the
v22/v23 cohorts.  Within a stratum, sort by SHA-256(prefix + id) and take the
fixed quotas.  Nothing here reads an outcome or a frontier score.

Run from competitions/santa-2026:
    python research/v26-blocked-hub/freeze.py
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
BASELINE = ROOT / "experiments" / "v23-next" / "merged-v23-best-131390.csv"
DONOR = ROOT / "experiments" / "v19-full" / "v19.csv"
PUZZLES_SHA = "b0c70d849eca078a0e1cf9a4f7b47fd40b7435663f6f84de6725f84724500428"
BASELINE_SHA = "2851f5b13be6791d4fb7d7e05db1b6205c87842e1177d7ce8abb60b01d790968"
DONOR_SHA = "4bd4c2cec21b7a03b276fe757d383d88cd73efa8925c663eb0fc4c87d52b0621"
PREFIX = "santa-v26-blocked-hub-v1|"
STRATA = ("independent", "bands", "compact")
QUOTA = {"independent": 8, "bands": 8, "compact": 8}
TESTS = ("dev", "check")
TESTCUT_DEV = [
    "scored_0064", "scored_0025", "scored_0175", "scored_0079",
    "scored_0329", "scored_0510", "scored_0406", "scored_0429",
    "scored_0694", "scored_0546", "scored_0493", "scored_0264",
    "scored_0110", "scored_0148", "scored_0030", "scored_0513",
    "scored_0001", "scored_0628", "scored_0763", "scored_0013",
    "scored_0398", "scored_0273", "scored_0745", "scored_0703",
]
TESTCUT_PRIOR = [
    "scored_0731", "scored_0950", "scored_0534", "scored_0994",
    "scored_0715", "scored_0862", "scored_0052", "scored_0496",
    "scored_0164", "scored_0467", "scored_0978", "scored_0524",
]

GATE = {
    "per_control": ["v21", "joint", "disabled"],
    "budget_cpu_seconds_per_puzzle_per_arm": 10.0,
    "hard_cpu_seconds_per_puzzle_per_arm": 12.0,
    "min_net_saved_each_control": 4,
    "min_strict_win_puzzles_each_control": 2,
    "after_removing_largest_win_each_control_min": 1,
    "min_strict_win_puzzles_beating_all_three_controls": 2,
    "must_not_worsen_baseline": True,
    "dual_replay_all_valid": True,
    "config": {
        "v21": {"time": 10.0, "seed": 20261225, "threads": 1, "cpu": True, "multi_temp": True},
        "joint": {"modes": ["single", "joint"], "eval_budget": 750,
                  "note": "old joint-grafts; both old modes are kept, best per puzzle is the arm output"},
        "prototype": {"phases": ["blocked-hub", "single-value-new-h"],
                      "allow_new_arm": "full", "allow_new_control_arm": "disabled"},
    },
}


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def ids_hash(ids) -> str:
    return hashlib.sha256("".join(x + "\n" for x in ids).encode()).hexdigest()


def main() -> None:
    rows = list(csv.DictReader(open(PUZZLES, newline="")))
    assert len(rows) == 1000 and len({r["id"] for r in rows}) == 1000
    assert sha256_file(PUZZLES) == PUZZLES_SHA
    assert sha256_file(BASELINE) == BASELINE_SHA, sha256_file(BASELINE)
    assert sha256_file(DONOR) == DONOR_SHA, sha256_file(DONOR)

    v22 = json.loads((ROOT / "research/v22-roadmap/cohorts.json").read_text())
    excluded = v22_cohorts.collect_exclusions(rows)
    v22_used = set(v22["dev"]) | set(v22["holdout"])
    signal = set(json.loads((ROOT / "research/v23-next/signal/cohort.json").read_text())["ids"])
    gap200 = set(
        r["id"]
        for r in csv.DictReader(open(ROOT / "research/v23-next/gap200/puzzles-gap200.csv", newline=""))
    )
    testcut = set(TESTCUT_DEV) | set(TESTCUT_PRIOR)

    used = excluded | v22_used | signal | gap200 | testcut
    ids_all = {r["id"] for r in rows}
    used_in_puz = used & ids_all
    pool = [r for r in rows if r["id"] not in used_in_puz]
    by_stratum = {s: [r for r in pool if v22_cohorts.stratum(r) == s] for s in STRATA}
    avail = {s: len(by_stratum[s]) for s in STRATA}

    groups = {
        s: sorted(
            (r for r in pool if v22_cohorts.stratum(r) == s),
            key=lambda r: hashlib.sha256((PREFIX + r["id"]).encode()).digest(),
        )
        for s in STRATA
    }
    dev, check = [], []
    for s in STRATA:
        qt = QUOTA[s]
        dev.extend(r["id"] for r in groups[s][:qt])
        check.extend(r["id"] for r in groups[s][qt : 2 * qt])
    assert len(dev) == len(check) == 24 and not (set(dev) & set(check))
    assert set(dev) | set(check) <= ids_all
    assert not ((set(dev) | set(check)) & used_in_puz)

    row_by_id = {r["id"]: r for r in rows}
    fieldnames = list(rows[0].keys())
    for name, ids in (("dev", dev), ("check", check)):
        path = HERE / f"{name}_puzzles.csv"
        with open(path, "w", newline="") as f:
            w = csv.DictWriter(f, fieldnames, lineterminator="\n")
            w.writeheader()
            w.writerows(row_by_id[i] for i in ids)

    strata = {s: sum(1 for i in dev if v22_cohorts.stratum(row_by_id[i]) == s) for s in STRATA}
    strata_check = {s: sum(1 for i in check if v22_cohorts.stratum(row_by_id[i]) == s) for s in STRATA}
    out = {
        "schema": 1,
        "purpose": "v26 blocked external-reference + new intermediate hypothesis: frozen dev/check cohorts",
        "created_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "puzzles": {"path": "data/puzzles.csv", "sha256": PUZZLES_SHA, "n": 1000},
        "baseline": {"path": "experiments/v23-next/merged-v23-best-131390.csv",
                     "sha256": BASELINE_SHA, "score": 131393},
        "donor": {"path": "experiments/v19-full/v19.csv",
                  "sha256": DONOR_SHA, "score": 137031, "note": "V19 from-scratch independent archive; distinct value/recipe graph on 24/24 frozen ids"},
        "excluded": {
            "v22_exclusions_reported": len(excluded),
            "v22_exclusions_in_puzzles": len(excluded & ids_all),
            "v22_dev_holdout": len(v22_used),
            "v23_signal": len(signal),
            "v23_gap200": len(gap200),
            "testcut_dev_prior": len(testcut),
            "used_in_puzzles": len(used_in_puz),
            "ids_sha256": ids_hash(sorted(used_in_puz)),
        },
        "pool": {"n": len(pool), "available_by_stratum": avail,
                 "ids_sha256": ids_hash(sorted(r["id"] for r in pool))},
        "selection_rule": (
            "within each V18 layer sort the unused pool by SHA-256(prefix + id); "
            "take QUOTA ids for dev then the next QUOTA ids for check; quotas fixed "
            "24 total (8 independent, 8 bands, 8 compact) before any v26 outcome"
        ),
        "prefix": PREFIX,
        "quota": QUOTA,
        "dev": dev,
        "check": check,
        "dev_strata": strata,
        "check_strata": strata_check,
        "dev_sha256": ids_hash(dev),
        "check_sha256": ids_hash(check),
        "dev_puzzles_sha256": sha256_file(HERE / "dev_puzzles.csv"),
        "check_puzzles_sha256": sha256_file(HERE / "check_puzzles.csv"),
        "gate": GATE,
        "notes": {
            "unused_definition": (
                "not in any recorded prior structural cohort/exclusion list; all 1000 puzzles "
                "have participated in earlier v21 full passes, so this is not a globally unseen dataset"
            ),
            "check_is_sealed": "check is not run unless every dev gate passes",
        },
    }
    (HERE / "freeze.json").write_text(json.dumps(out, indent=2) + "\n")
    print(json.dumps({k: out[k] for k in ("pool", "dev_strata", "check_strata", "dev", "check",
                                           "dev_sha256", "check_sha256")}, indent=2))
    print("wrote", HERE / "freeze.json")


if __name__ == "__main__":
    main()
