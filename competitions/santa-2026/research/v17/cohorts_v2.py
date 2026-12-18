#!/usr/bin/env python3
"""Create or verify the v2 cohorts used by V17 R11/R13.

NOTE (audit): these were generated before checking disjointness and overlap the
E1-E3 cohorts by 12 ids (4 in dev, 8 in check).  They are therefore NOT a
clean fresh cohort; keep them only as provenance for R11/R13.  Use
research/v17/cohorts_v3.py for a screening cohort that excludes every earlier
cohort id.

Same three puzzle-only strata as roadmap/README.md: max start > 40 (242),
remaining with a 12/15/18-digit band (211), rest (547). Hash prefix
"santa131-v2|" sorts each stratum; dev takes positions 0-7 and check 8-15.
Run from competitions/santa-2026: python research/v17/cohorts_v2.py
"""
from pathlib import Path
import csv
import hashlib
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "research" / "joint-search"))
from inputs import starts, has_band, PUZZLES  # noqa: E402

EXPECTED = {
    "dev": "a565469297200e37e22c29a449dfba3dfa9671fd8b68b9e66ad97ce6e2047031",
    "check": "e493c5084a352792c23fe6d00378cae543a7ea2d80c143b68247fad05aed6bb2",
}


def overlap() -> tuple[list[str], list[str]]:
    old = set()
    for split in ("dev", "check"):
        for pre in ("E1", "E2", "E3"):
            old |= set((ROOT / f"experiments/roadmap-cohorts-v1/{pre}-{split}.ids").read_text().split())
    out = ROOT / "experiments/roadmap-cohorts-v2"
    dev = set((out / "v2-dev.ids").read_text().split())
    check = set((out / "v2-check.ids").read_text().split())
    return sorted(old & dev), sorted(old & check)


def main() -> None:
    puzzle_path = ROOT / "data/puzzles.csv"
    assert hashlib.sha256(puzzle_path.read_bytes()).hexdigest() == PUZZLES
    groups = [[], [], []]
    with puzzle_path.open(newline="") as f:
        for r in csv.DictReader(f):
            groups[0 if starts(r) > 40 else 1 if has_band(r) else 2].append(r)
    assert list(map(len, groups)) == [242, 211, 547]
    for g in groups:
        g.sort(key=lambda r: hashlib.sha256(("santa131-v2|" + r["id"]).encode()).digest())
    out = ROOT / "experiments/roadmap-cohorts-v2"
    if out.exists():
        for split, expected in EXPECTED.items():
            ids = (out / f"v2-{split}.ids").read_text()
            assert hashlib.sha256(ids.encode()).hexdigest() == expected, split
        dev_ov, check_ov = overlap()
        print(f"{out} already matches the v2 cohort hashes")
        print(f"WARNING: overlaps E1-E3 by {len(dev_ov)} dev ids {dev_ov} and "
              f"{len(check_ov)} check ids {check_ov}; not a disjoint cohort")
        return
    out.mkdir(parents=True)
    for split, k in (("dev", 0), ("check", 1)):
        sample = [r for g in groups for r in g[8 * k:8 * k + 8]]
        with (out / f"v2-{split}.csv").open("x", newline="") as f:
            w = csv.DictWriter(f, list(sample[0]))
            w.writeheader()
            w.writerows(sample)
        ids = "".join(r["id"] + "\n" for r in sample)
        (out / f"v2-{split}.ids").write_text(ids)
        assert hashlib.sha256(ids.encode()).hexdigest() == EXPECTED[split]
        print(split, len(sample), EXPECTED[split])
    dev_ov, check_ov = overlap()
    print(f"WARNING: overlaps E1-E3 by {len(dev_ov)} dev ids and {len(check_ov)} check ids")


if __name__ == "__main__":
    main()
