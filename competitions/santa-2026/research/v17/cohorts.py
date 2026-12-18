#!/usr/bin/env python3
"""Create or verify the six roadmap dev/check cohorts (roadmap/README.md).

Run from competitions/santa-2026: python research/v17/cohorts.py
The cohorts are deterministic; an existing directory must match byte for byte.
"""
from pathlib import Path
import csv
import hashlib
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "research" / "joint-search"))
from inputs import starts, has_band, PUZZLES  # noqa: E402

EXPECTED = {
    "E1-dev": "146387c45744ea1d2495472b33ca6a8c06a27ae0a73f7039c1f1f4fe56c4efe2",
    "E1-check": "95971a274d91780ecb8ad91aa525b0c1063cc5e56754254a0c0d520e32380733",
    "E2-dev": "8bd1e7dd16054815f342b0d126e45c518c180fb18a86a11e333747f539552ed8",
    "E2-check": "b5a5bd668756e75addc7cc560c16fbd042ce98c50a738371bced354f66191955",
    "E3-dev": "d36d316bf8d0fad1de67f7641c9fc12445c2e4c02b3681ce852c5eeb4503ab74",
    "E3-check": "b5ccfabb7418bef33c5ad1b0466b88e08febe4dbf37ba503e10c72654fb9e014",
}


def main() -> None:
    puzzle_path = ROOT / "data/puzzles.csv"
    assert hashlib.sha256(puzzle_path.read_bytes()).hexdigest() == PUZZLES
    groups = [[], [], []]
    with puzzle_path.open(newline="") as f:
        for r in csv.DictReader(f):
            groups[0 if starts(r) > 40 else 1 if has_band(r) else 2].append(r)
    assert list(map(len, groups)) == [242, 211, 547]
    for g in groups:
        g.sort(key=lambda r: hashlib.sha256(("santa131-v1|" + r["id"]).encode()).digest())
    out = ROOT / "experiments/roadmap-cohorts-v1"
    if out.exists():
        for stem, expected in EXPECTED.items():
            ids = (out / (stem + ".ids")).read_text()
            assert hashlib.sha256(ids.encode()).hexdigest() == expected, stem
        print(f"{out} already matches all six cohort hashes")
        return
    out.mkdir(parents=True)
    for k in range(6):
        stem = f"E{k // 2 + 1}-{'dev' if k % 2 == 0 else 'check'}"
        sample = [r for g in groups for r in g[8 * k:8 * k + 8]]
        with (out / (stem + ".csv")).open("x", newline="") as f:
            w = csv.DictWriter(f, list(sample[0]))
            w.writeheader()
            w.writerows(sample)
        ids = "".join(r["id"] + "\n" for r in sample)
        (out / (stem + ".ids")).write_text(ids)
        digest = hashlib.sha256(ids.encode()).hexdigest()
        assert digest == EXPECTED[stem], (stem, digest)
        print(stem, len(sample), digest)


if __name__ == "__main__":
    main()
