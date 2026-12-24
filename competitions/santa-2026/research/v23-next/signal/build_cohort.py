#!/usr/bin/env python3
"""Freeze the fresh v23 signal cohort (100 puzzles) from the unused v22 pool.

Pool = all 1000 official puzzles minus
  * the v22 exclusion list (``research/v22-roadmap/cohorts.py::collect_exclusions``,
    345 reported ids, 315 of which are actual puzzle ids), and
  * the v22 dev (24) + holdout (100) ids.

Selection is deterministic and outcome-independent: within each V18 layer
(``cohorts.stratum``) sort by SHA-256 of ``"santa-v23-signal-v1|" + id`` and take
the first ``24 / 21 / 55`` (independent / bands / compact, the v22 holdout
strata proportions).  If a stratum had fewer available puzzles, all available
would be taken and the shortfall recorded; here all three quotas fit.

This script writes ``cohort.json``, ``subset_puzzles.csv`` and
``subset_ids.txt`` and is run *before* any arm is evaluated.  Nothing in the
v22 roadmap directory is modified.
"""
from __future__ import annotations

import csv
import hashlib
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
assert (ROOT / "data" / "puzzles.csv").exists(), ROOT

sys.path.insert(0, str(ROOT / "research" / "v22-roadmap"))
import cohorts as v22_cohorts  # noqa: E402

PUZZLES = ROOT / "data" / "puzzles.csv"
PUZZLES_SHA = "b0c70d849eca078a0e1cf9a4f7b47fd40b7435663f6f84de6725f84724500428"
PREFIX = "santa-v23-signal-v1|"
STRATA = ("independent", "bands", "compact")
QUOTA = {"independent": 24, "bands": 21, "compact": 55}


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def ids_sha(ids) -> str:
    return hashlib.sha256("".join(x + "\n" for x in ids).encode()).hexdigest()


def main():
    rows = list(csv.DictReader(open(PUZZLES, newline="")))
    assert len(rows) == 1000, len(rows)
    assert sha256_file(PUZZLES) == PUZZLES_SHA, "puzzles.csv hash changed"
    ids_all = {r["id"] for r in rows}

    v22_cohorts_path = ROOT / "research/v22-roadmap/cohorts.json"
    v22 = json.loads(v22_cohorts_path.read_text())
    excluded = v22_cohorts.collect_exclusions(rows)
    excluded_in_puzzles = excluded & ids_all
    excluded_missing = excluded - ids_all
    used = set(v22["dev"]) | set(v22["holdout"])
    assert len(used) == 124
    assert not (used & excluded_in_puzzles), "v22 dev/holdout overlap exclusions"
    assert used <= ids_all
    # sanity: reproduce v22 exclusion hash and counts
    assert len(excluded) == 345, len(excluded)
    assert hashlib.sha256("\n".join(sorted(excluded)).encode()).hexdigest() == v22["excluded_sha256"]

    pool = [r for r in rows if r["id"] not in excluded_in_puzzles and r["id"] not in used]
    pool_ids = [r["id"] for r in pool]
    by_stratum = {s: [r for r in pool if v22_cohorts.stratum(r) == s] for s in STRATA}
    avail = {s: len(by_stratum[s]) for s in STRATA}
    assert len(pool) == 561, len(pool)

    selected = []
    for s in STRATA:
        group = sorted(by_stratum[s],
                       key=lambda r: hashlib.sha256((PREFIX + r["id"]).encode()).digest())
        take = min(QUOTA[s], len(group))
        selected.extend(r["id"] for r in group[:take])
    assert len(selected) == 100, len(selected)
    assert len(set(selected)) == 100
    assert not (set(selected) & used)
    assert not (set(selected) & excluded_in_puzzles)
    assert set(selected) <= ids_all

    row_by_id = {r["id"]: r for r in rows}
    sel_strata = {s: sum(1 for i in selected if v22_cohorts.stratum(row_by_id[i]) == s)
                  for s in STRATA}
    assert sel_strata == QUOTA, sel_strata

    # --- write subset puzzles in cohort order, official column order ---
    fieldnames = list(rows[0].keys())
    with open(HERE / "subset_puzzles.csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames)
        w.writeheader()
        w.writerows(row_by_id[i] for i in selected)
    (HERE / "subset_ids.txt").write_text("\n".join(selected) + "\n")

    out = {
        "schema": 1,
        "purpose": "v23 signal replication: fresh 100-puzzle cohort drawn from the pool unused by v22",
        "created_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "puzzles_path": "data/puzzles.csv",
        "puzzles_sha256": PUZZLES_SHA,
        "prefix": PREFIX,
        "selection_rule": ("within each V18 layer sort the unused pool by SHA-256(prefix + id) "
                           "and take the first QUOTA[layer] ids; quotas fixed to the v22 holdout "
                           "proportions (independent 24, bands 21, compact 55) before any v23 "
                           "outcome was observed"),
        "quota": QUOTA,
        "v22": {
            "cohorts_path": "research/v22-roadmap/cohorts.json",
            "cohorts_sha256": sha256_file(v22_cohorts_path),
            "excluded_reported": len(excluded),
            "excluded_in_puzzles": len(excluded_in_puzzles),
            "excluded_not_in_puzzles": len(excluded_missing),
            "excluded_sha256_reported": v22["excluded_sha256"],
            "excluded_in_puzzles_sha256": ids_sha(sorted(excluded_in_puzzles)),
            "dev_n": len(v22["dev"]),
            "holdout_n": len(v22["holdout"]),
            "used_n": len(used),
            "used_sha256": ids_sha(sorted(used)),
            "dev_sha256": v22["dev_sha256"],
            "holdout_sha256": v22["holdout_sha256"],
        },
        "pool": {
            "n": len(pool),
            "available_by_stratum": avail,
            "ids_sha256": ids_sha(sorted(pool_ids)),
        },
        "selected_n": len(selected),
        "selected_by_stratum": sel_strata,
        "shortfall_by_stratum": {s: max(0, QUOTA[s] - avail[s]) for s in STRATA},
        "ids": selected,
        "ids_sha256": ids_sha(selected),
        "subset_puzzles_sha256": sha256_file(HERE / "subset_puzzles.csv"),
    }
    (HERE / "cohort.json").write_text(json.dumps(out, indent=2) + "\n")
    print(json.dumps({k: v for k, v in out.items() if k != "ids"}, indent=2))
    print("selected per stratum", sel_strata)
    print("ids first 5", selected[:5], "last 3", selected[-3:])


if __name__ == "__main__":
    main()
