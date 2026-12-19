#!/usr/bin/env python3
"""Freeze and verify the V18 P1 24-puzzle development / check cohorts.

The original six 24-puzzle roadmap cohorts occupy positions 0..47 in each
stratum after the documented ``santa131-v1|<id>`` hash sort.  V17 R03 already
observed E1-dev (positions 0..7 per stratum), so V18 P1 uses the next
non-overlapping positions 48..55 (dev) and 56..63 (check) of the same sort.
Both are still official puzzle rows, not an unseen test set.

Run from ``competitions/santa-2026``::

    python research/v18-p1/cohorts.py --copy experiments/v18-p1/cohorts
    python research/v18-p1/cohorts.py --check experiments/v18-p1/cohorts
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PUZZLES = ROOT / "data" / "puzzles.csv"
PUZZLES_SHA256 = "b0c70d849eca078a0e1cf9a4f7b47fd40b7435663f6f84de6725f84724500428"
SORT_PREFIX = "santa131-v1|"
NAMES = {"dev": "V18-P1-dev", "check": "V18-P1-check"}
OFFSETS = {"dev": 48, "check": 56}
STRATA = ("independent", "bands", "compact")


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def starts(row: dict) -> int:
    return max(json.loads(row["starting_values"]))


def has_band(row: dict) -> bool:
    targets = json.loads(row["targets"])
    return any(sum(len(str(x)) == d for x in targets) >= 14 for d in (12, 15, 18))


def strata(rows: list[dict]) -> list[list[dict]]:
    groups: list[list[dict]] = [[], [], []]
    for row in rows:
        groups[0 if starts(row) > 40 else 1 if has_band(row) else 2].append(row)
    for group in groups:
        group.sort(key=lambda r: hashlib.sha256((SORT_PREFIX + r["id"]).encode()).digest())
    assert list(map(len, groups)) == [242, 211, 547]
    return groups


def build(rows: list[dict]) -> dict[str, list[dict]]:
    groups = strata(rows)
    out = {}
    for split, name in NAMES.items():
        offset = OFFSETS[split]
        sample = [r for g in groups for r in g[offset:offset + 8]]
        assert len(sample) == 24
        out[name] = sample
    # The new cohorts must not overlap any of the six original small-batch cohorts.
    old = [set(r["id"] for g in groups for r in g[8 * k:8 * k + 8]) for k in range(6)]
    for sample in out.values():
        ids = {r["id"] for r in sample}
        assert not any(ids & cohort for cohort in old)
    assert not ({r["id"] for r in out[NAMES["dev"]]} & {r["id"] for r in out[NAMES["check"]]})
    return out


def metadata(sample: list[dict]) -> dict:
    ids = "".join(r["id"] + "\n" for r in sample)
    csv_bytes = build_csv(sample)
    fields = list(sample[0])
    return {
        "n": len(sample),
        "ids": [r["id"] for r in sample],
        "ids_sha256": hashlib.sha256(ids.encode()).hexdigest(),
        "csv_sha256": hashlib.sha256(csv_bytes).hexdigest(),
        "strata": {
            STRATA[i]: [r["id"] for r in sample[8 * i:8 * i + 8]] for i in range(3)
        },
        "fields": fields,
    }


def build_csv(sample: list[dict]) -> bytes:
    from io import StringIO

    stream = StringIO(newline="")
    writer = csv.DictWriter(stream, list(sample[0]))
    writer.writeheader()
    writer.writerows(sample)
    return stream.getvalue().encode()


def load_rows() -> list[dict]:
    if sha(PUZZLES) != PUZZLES_SHA256:
        raise ValueError("unexpected data/puzzles.csv SHA-256")
    with PUZZLES.open(newline="") as f:
        rows = list(csv.DictReader(f))
    if len(rows) != 1000:
        raise ValueError("expected 1000 official puzzle rows")
    return rows


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--copy", type=Path, help="write the two cohort CSVs + meta here")
    parser.add_argument("--check", type=Path, help="verify existing cohort CSVs + meta")
    args = parser.parse_args()
    if bool(args.copy) == bool(args.check):
        parser.error("pass exactly one of --copy or --check")
    sample_sets = build(load_rows())
    meta = {name: metadata(sample) for name, sample in sample_sets.items()}
    if args.copy:
        args.copy.mkdir(parents=True, exist_ok=False)
        for name, sample in sample_sets.items():
            (args.copy / (name + ".csv")).write_bytes(build_csv(sample))
            (args.copy / (name + ".ids")).write_text("".join(r["id"] + "\n" for r in sample))
        (args.copy / "meta.json").write_text(json.dumps(meta, indent=2, sort_keys=True) + "\n")
    else:
        frozen = json.loads((args.check / "meta.json").read_text())
        for name, sample in sample_sets.items():
            path = args.check / (name + ".csv")
            if sha(path) != frozen[name]["csv_sha256"]:
                raise ValueError(f"cohort CSV mismatch: {path}")
            if sha(args.check / (name + ".ids")) != frozen[name]["ids_sha256"]:
                raise ValueError(f"cohort IDs mismatch: {name}")
        print(json.dumps(meta, indent=2, sort_keys=True))
        return
    print(json.dumps(meta, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
