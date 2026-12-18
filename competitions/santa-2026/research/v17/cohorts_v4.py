#!/usr/bin/env python3
"""Create or verify the V17 R29 v4 dev/check cohorts (truly disjoint).

All ids used by E1-E3 (six cohorts) and by v2/v3 are excluded.
Same three puzzle-only strata as roadmap/README.md: max start > 40 (242),
remaining with a 12/15/18-digit band (211), rest (547). Within each stratum
the remaining ids sort by sha256("santa131-v4|" + id); dev takes 0-7 and
check takes 8-15, giving 8/8/8 per cohort.
Run from competitions/santa-2026: python research/v17/cohorts_v4.py
"""
from pathlib import Path
import csv
import hashlib
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "research" / "joint-search"))
from inputs import starts, has_band, PUZZLES  # noqa: E402

EXPECTED = {
    "dev": "c1c4bfc9d0bea0d961e9b7a96b64d1867f6e82698b46dcc5cc8e6ac51823573a",
    "check": "212af4c29c50d85b915ced39fff0540d4eabd3c43a38b611b18cdaa77a59b220",
}


def old_ids() -> set[str]:
    used = set()
    for split in ("dev", "check"):
        for pre in ("E1", "E2", "E3"):
            used |= set((ROOT / f"experiments/roadmap-cohorts-v1/{pre}-{split}.ids").read_text().split())
        used |= set((ROOT / f"experiments/roadmap-cohorts-v2/v2-{split}.ids").read_text().split())
        used |= set((ROOT / f"experiments/roadmap-cohorts-v3/v3-{split}.ids").read_text().split())
    return used


def main() -> None:
    puzzle_path = ROOT / "data/puzzles.csv"
    assert hashlib.sha256(puzzle_path.read_bytes()).hexdigest() == PUZZLES
    used = old_ids()
    groups = {"independent": [], "bands": [], "compact": []}
    with puzzle_path.open(newline="") as f:
        for r in csv.DictReader(f):
            if r["id"] in used:
                continue
            g = "independent" if starts(r) > 40 else "bands" if has_band(r) else "compact"
            groups[g].append(r)
    assert all(len(v) >= 16 for v in groups.values()), {k: len(v) for k, v in groups.items()}
    for g in groups:
        groups[g].sort(key=lambda r: hashlib.sha256(("santa131-v4|" + r["id"]).encode()).digest())
    out = ROOT / "experiments/roadmap-cohorts-v4"
    if out.exists():
        all_new = set()
        for split, expected in EXPECTED.items():
            ids = (out / f"v4-{split}.ids").read_text()
            assert hashlib.sha256(ids.encode()).hexdigest() == expected, split
            all_new |= set(ids.split())
        assert not (all_new & used), "v3 must be disjoint from E1-E3/v2"
        print(f"{out} already matches the v4 cohort hashes and is disjoint")
        return
    out.mkdir(parents=True)
    all_new = set()
    for split, k in (("dev", 0), ("check", 1)):
        sample = [r for g in ("independent", "bands", "compact") for r in groups[g][8 * k:8 * k + 8]]
        with (out / f"v4-{split}.csv").open("x", newline="") as f:
            w = csv.DictWriter(f, list(sample[0]))
            w.writeheader()
            w.writerows(sample)
        ids = "".join(r["id"] + "\n" for r in sample)
        (out / f"v4-{split}.ids").write_text(ids)
        assert hashlib.sha256(ids.encode()).hexdigest() == EXPECTED[split]
        all_new |= {r["id"] for r in sample}
        print(split, len(sample), EXPECTED[split])
    assert not (all_new & used)
    print("disjoint from", len(used), "previously used cohort ids")


if __name__ == "__main__":
    main()
