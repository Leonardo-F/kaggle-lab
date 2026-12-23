#!/usr/bin/env python3
"""Freeze the v22 roadmap dev / holdout cohorts.

Selection is by SHA-256 of a fixed prefix, stratified by the V18 layers.
Every puzzle used in a named earlier experiment (old six batches, P1,
equal-length, cone-count, joint-pair, mixed-bridge, shift-join, v21
reg-pressure, or an ID quoted as an example in the current docs) is excluded
so the 100-puzzle check cohort is not chosen for its outcome.
"""
from __future__ import annotations

import csv
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PUZZLES = ROOT / "data" / "puzzles.csv"
PUZZLES_SHA = "b0c70d849eca078a0e1cf9a4f7b47fd40b7435663f6f84de6725f84724500428"
PREFIX = "santa-v22-next-v1|"
STRATA = ("independent", "bands", "compact")


def stratum(row):
    starts = json.loads(row["starting_values"])
    if max(starts) > 40:
        return "independent"
    targets = json.loads(row["targets"])
    if any(sum(len(str(x)) == d for x in targets) >= 14 for d in (12, 15, 18)):
        return "bands"
    return "compact"


def ids_from_csv(path):
    try:
        with open(path, newline="") as f:
            r = csv.DictReader(f)
            if r.fieldnames and "id" in r.fieldnames:
                return [row["id"] for row in r]
    except OSError:
        return []
    return []


def collect_exclusions(rows):
    excluded = set()
    # old six 24-puzzle batches + V18 P1 (positions 0..63 in each stratum)
    for layer in STRATA:
        group = [r for r in rows if stratum(r) == layer]
        group.sort(key=lambda r: hashlib.sha256(("santa131-v1|" + r["id"]).encode()).digest())
        excluded |= {r["id"] for r in group[:64]}
    paths = [
        "docs/reports/v18-equal-length/dev/A-raw.csv",
        "docs/reports/v18-cone-count/ab/A-raw.csv",
    ]
    for p in paths:
        excluded |= set(ids_from_csv(ROOT / p))
    for p in ("docs/reports/shift-join/sol-check-rerun/paired.json",):
        d = json.loads((ROOT / p).read_text())
        excluded |= {x["id"] for x in d}
    for p in ("docs/reports/v21-regpressure/dev.json",):
        d = json.loads((ROOT / p).read_text())
        excluded |= set(d["ids"])
    for p in ("research/v18-cone-count/freeze.json",):
        d = json.loads((ROOT / p).read_text())
        excluded |= set(d["ids"])
    # any ID quoted in the current negative-result docs
    quoted = set()
    for p in ("docs/reports/v18-joint-pair/report.md", "docs/reports/mixed-bridge/report.md",
              "docs/reports/shift-join/report.md", "docs/reports/v21-regpressure/report.md",
              "docs/reports/v18-equal-length/report.md", "docs/reports/v18-cone-count/ab.md"):
        text = (ROOT / p).read_text() if (ROOT / p).exists() else ""
        import re
        quoted |= {"scored_" + x for x in re.findall(r"\b(\d{4})\b", text) if len(set(x)) > 1}
    excluded |= quoted
    # examples examined in this session / earlier acceptance checks
    excluded |= {f"scored_{i:04d}" for i in
                 (1, 2, 3, 6, 7, 12, 334, 823, 728, 75, 155, 279, 312, 681, 27, 975, 683,
                  705, 73, 420, 228, 741, 719, 249, 444, 690, 664, 780, 636, 682, 223, 870,
                  374, 265, 476, 263, 944, 528, 371, 512, 619, 309, 202, 32, 89)}
    return excluded


def main():
    rows = list(csv.DictReader(open(PUZZLES, newline="")))
    assert len(rows) == 1000
    assert hashlib.sha256(PUZZLES.read_bytes()).hexdigest() == PUZZLES_SHA
    excluded = collect_exclusions(rows)
    pool = [r for r in rows if r["id"] not in excluded]
    print("excluded", len(excluded), "pool", len(pool))
    groups = {s: sorted((r for r in pool if stratum(r) == s),
                        key=lambda r: hashlib.sha256((PREFIX + r["id"]).encode()).digest())
              for s in STRATA}
    print({k: len(v) for k, v in groups.items()})
    dev = [r for s in STRATA for r in groups[s][:8]]
    hold_counts = {"independent": 24, "bands": 21, "compact": 55}
    hold = []
    for s in STRATA:
        hold += groups[s][8:8 + hold_counts[s]]
    out = {
        "schema": 1,
        "purpose": "v22 roadmap dev (24) and check (100) cohorts; hash-sorted after exclusions",
        "puzzles_sha256": PUZZLES_SHA,
        "prefix": PREFIX,
        "excluded_n": len(excluded),
        "excluded_sha256": hashlib.sha256("\n".join(sorted(excluded)).encode()).hexdigest(),
        "dev": [r["id"] for r in dev],
        "holdout": [r["id"] for r in hold],
        "dev_sha256": hashlib.sha256("".join(x + "\n" for x in [r["id"] for r in dev]).encode()).hexdigest(),
        "holdout_sha256": hashlib.sha256("".join(x + "\n" for x in [r["id"] for r in hold]).encode()).hexdigest(),
        "holdout_strata": {"independent": hold_counts["independent"], "bands": hold_counts["bands"],
                           "compact": hold_counts["compact"]},
    }
    here = Path(__file__).resolve().parent
    (here / "cohorts.json").write_text(json.dumps(out, indent=2) + "\n")
    for name, ids in (("dev", out["dev"]), ("holdout", out["holdout"])):
        with open(here / f"{name}_puzzles.csv", "w", newline="") as f:
            w = csv.DictWriter(f, list(rows[0]))
            w.writeheader()
            w.writerows(r for r in rows if r["id"] in set(ids))
    print("dev", out["dev"])
    print("holdout", out["holdout"][:10], "...", len(out["holdout"]))
    print(out["dev_sha256"], out["holdout_sha256"])


if __name__ == "__main__":
    main()
