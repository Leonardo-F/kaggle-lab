#!/usr/bin/env python3
"""Verify the two final Santa 2026 V17 submissions.

Read-only by default.  Runs the Python verifier (``src/verify.py``) and the
BigInt replay (``research/joint-search/replay.cjs``) on both final CSVs, checks
their pinned hashes/scores, compares the two lines per puzzle, and prints a
machine-readable summary.

    python research/v17/verify_final.py            # print JSON summary
    python research/v17/verify_final.py --write    # also update docs/reports/v17-final/summary.json
    python research/v17/verify_final.py --check    # assert the stored summary is current
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DATA = Path("data/puzzles.csv")
SUMMARY = Path("docs/reports/v17-final/summary.json")

DATA_SHA256 = "b0c70d849eca078a0e1cf9a4f7b47fd40b7435663f6f84de6725f84724500428"

FINAL = {
    "fresh": {
        "path": "submissions/joint-fresh-score-133345.csv",
        "score": 133345,
        "max_steps": 294,
        "sha256": "41ead19ec01d2c4a410b2f22584f20d09084923853e112f8d5e04396bcf571e6",
        "baseline": {
            "path": "submissions/joint-fresh-score-137137.csv",
            "score": 137137,
            "sha256": "ba0423e2c16793c457d336df80a222c652a545bab141156902604dc56cfe97e6",
        },
    },
    "hybrid": {
        "path": "submissions/joint-hybrid-score-132487.csv",
        "score": 132487,
        "max_steps": 293,
        "sha256": "2b276c525df24f996375e3c2a8260ac0366bd3cb54634a9806ff7523e2426fc9",
        "baseline": {
            "path": "submissions/joint-hybrid-score-136460.csv",
            "score": 136460,
            "sha256": "15f49d5f20d40c35fe7f2e82d478b2837fa8fed93fcc9df75cf098d0028a041d",
        },
    },
}

REPRODUCE = [
    "python research/v17/verify_final.py --check",
    "python src/verify.py data/puzzles.csv submissions/joint-fresh-score-133345.csv",
    "node research/joint-search/replay.cjs data/puzzles.csv submissions/joint-fresh-score-133345.csv",
    "python src/verify.py data/puzzles.csv submissions/joint-hybrid-score-132487.csv",
    "node research/joint-search/replay.cjs data/puzzles.csv submissions/joint-hybrid-score-132487.csv",
]


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def lengths(path: Path) -> dict[str, int]:
    result = {}
    with path.open(newline="") as f:
        for row in csv.DictReader(f):
            result[row["id"]] = len(json.loads(row["program"]))
    return result


def run_json(argv: list[str]) -> dict:
    proc = subprocess.run(
        argv, cwd=ROOT, capture_output=True, text=True, check=False
    )
    if proc.returncode != 0:
        raise RuntimeError(
            f"command failed ({proc.returncode}): {' '.join(argv)}\n{proc.stderr[-2000:]}"
        )
    try:
        return json.loads(proc.stdout)
    except json.JSONDecodeError as exc:
        raise RuntimeError(
            f"non-JSON output from {' '.join(argv)}: {proc.stdout[:500]!r}"
        ) from exc


def validate(name: str, spec: dict) -> dict:
    path = ROOT / spec["path"]
    assert path.is_file(), path
    assert sha(path) == spec["sha256"], (name, "sha256", sha(path))

    py = run_json([sys.executable, "src/verify.py", str(DATA), str(path)])
    big = run_json(["node", "research/joint-search/replay.cjs", str(DATA), str(path)])

    assert py["validated"] == 1000 and big["validated"] == 1000
    assert py["score"] == spec["score"] == big["score"], name
    assert py["max_steps"] == spec["max_steps"] == big["max_steps"], name
    assert py["submission_sha256"] == big["submission_sha256"] == spec["sha256"], name
    assert py["puzzles_sha256"] == big["puzzles_sha256"] == DATA_SHA256, name
    for key in ("validated", "score", "max_steps", "submission_sha256", "puzzles_sha256"):
        assert py[key] == big[key], (name, key)

    baseline = spec["baseline"]
    assert sha(ROOT / baseline["path"]) == baseline["sha256"], (name, "baseline sha256")
    base_lengths = lengths(ROOT / baseline["path"])
    final_lengths = lengths(path)
    assert sum(base_lengths.values()) == baseline["score"], (name, "baseline score")
    assert sum(final_lengths.values()) == spec["score"], (name, "final score")

    return {
        "python": py,
        "bigint": big,
        "baseline": {
            "path": baseline["path"],
            "score": baseline["score"],
            "sha256": baseline["sha256"],
            "improved_puzzles": sum(
                final_lengths[k] < base_lengths[k] for k in base_lengths
            ),
        },
    }


def build_summary() -> dict:
    assert sha(ROOT / DATA) == DATA_SHA256
    fresh = validate("fresh", FINAL["fresh"])
    hybrid = validate("hybrid", FINAL["hybrid"])

    fresh_lengths = lengths(ROOT / FINAL["fresh"]["path"])
    hybrid_lengths = lengths(ROOT / FINAL["hybrid"]["path"])
    assert set(fresh_lengths) == set(hybrid_lengths) and len(fresh_lengths) == 1000
    h_short = sum(hybrid_lengths[k] < fresh_lengths[k] for k in fresh_lengths)
    f_short = sum(fresh_lengths[k] < hybrid_lengths[k] for k in fresh_lengths)
    ties = 1000 - h_short - f_short
    assert h_short == 400 and f_short == 0 and ties == 600

    return {
        "schema": "santa-v17-final-v1",
        "data": {"path": str(DATA), "puzzles": 1000, "sha256": DATA_SHA256},
        "objective": {
            "target_strict_below": 130000,
            "met": False,
            "fresh_gap": FINAL["fresh"]["score"] - 130000,
            "hybrid_gap": FINAL["hybrid"]["score"] - 130000,
        },
        "final": {name: FINAL[name] for name in ("fresh", "hybrid")},
        "validation": {"fresh": fresh, "hybrid": hybrid},
        "envelope": {
            "hybrid_le_fresh_all": f_short == 0,
            "hybrid_strictly_shorter": h_short,
            "ties": ties,
            "fresh_strictly_shorter": f_short,
            "min_sum": sum(
                min(fresh_lengths[k], hybrid_lengths[k]) for k in fresh_lengths
            ),
        },
        "reproduce": REPRODUCE,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--write", action="store_true", help="write summary JSON to disk")
    parser.add_argument("--check", action="store_true", help="compare with stored summary")
    args = parser.parse_args()

    summary = build_summary()
    text = json.dumps(summary, indent=2, sort_keys=True) + "\n"
    if args.write:
        out = ROOT / SUMMARY
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(text)
        print(f"wrote {out.relative_to(ROOT)}", file=sys.stderr)
    if args.check:
        stored = json.loads((ROOT / SUMMARY).read_text())
        if stored != summary:
            print("summary mismatch", file=sys.stderr)
            return 1
        print("summary matches docs/reports/v17-final/summary.json", file=sys.stderr)
    if not args.write and not args.check:
        print(text, end="")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
