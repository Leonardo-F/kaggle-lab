#!/usr/bin/env python3
"""Verify the currently maintained Santa 2026 best submission (V17, 132,487).

Read-only.  Runs the Python verifier (``src/verify.py``) and the BigInt replay
(``research/joint-search/replay.cjs``) on
``submissions/joint-best-per-puzzle-score-132487.csv``, checks the pinned
hashes/score, and cross-checks the machine-readable V17 report and the
2026-12-20 per-puzzle comparison record.

    python research/v17/verify_final.py           # print JSON summary
    python research/v17/verify_final.py --check   # assert stored reports match
"""
from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DATA = Path("data/puzzles.csv")
BEST = Path("submissions/joint-best-per-puzzle-score-132487.csv")
REPORT = Path("docs/reports/v17.json")
COMPARISON = Path("docs/reports/submissions-best-2026-12-20.json")

DATA_SHA256 = "b0c70d849eca078a0e1cf9a4f7b47fd40b7435663f6f84de6725f84724500428"
BEST_SHA256 = "2b276c525df24f996375e3c2a8260ac0366bd3cb54634a9806ff7523e2426fc9"
SCORE = 132487
MAX_STEPS = 293


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def run_json(argv: list[str]) -> dict:
    proc = subprocess.run(argv, cwd=ROOT, capture_output=True, text=True, check=False)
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


def build_summary() -> dict:
    assert sha(ROOT / DATA) == DATA_SHA256
    assert sha(ROOT / BEST) == BEST_SHA256

    py = run_json([sys.executable, "src/verify.py", str(DATA), str(BEST)])
    big = run_json(["node", "research/joint-search/replay.cjs", str(DATA), str(BEST)])
    for report in (py, big):
        assert report["validated"] == 1000, report
        assert report["score"] == SCORE, report
        assert report["max_steps"] == MAX_STEPS, report
        assert report["submission_sha256"] == BEST_SHA256, report
        assert report["puzzles_sha256"] == DATA_SHA256, report
    for key in ("validated", "score", "max_steps", "submission_sha256", "puzzles_sha256"):
        assert py[key] == big[key], key

    report = json.loads((ROOT / REPORT).read_text(encoding="utf-8"))
    assert report["version"] == "v17"
    assert report["score"] == SCORE and report["validated"] == 1000
    assert report["max_steps"] == MAX_STEPS
    assert report["submission_sha256"] == BEST_SHA256
    assert report["puzzles_sha256"] == DATA_SHA256
    assert report["local_filename"] == BEST.name
    assert report["validation"]["python"] == py
    assert report["validation"]["bigint"] == big

    comparison = json.loads((ROOT / COMPARISON).read_text(encoding="utf-8"))
    assert comparison["score"] == SCORE and comparison["max_steps"] == MAX_STEPS
    assert comparison["output"]["sha256"] == BEST_SHA256
    assert comparison["puzzles_sha256"] == DATA_SHA256
    assert len(comparison["inputs"]) == 10
    assert comparison["winner_counts"][
        "submissions/joint-hybrid-score-132487.csv"
    ] == 1000
    assert all(item["score"] >= SCORE for item in comparison["inputs"])

    return {
        "schema": "santa-v17-maintained-best-v1",
        "path": str(BEST),
        "score": SCORE,
        "max_steps": MAX_STEPS,
        "sha256": BEST_SHA256,
        "puzzles_sha256": DATA_SHA256,
        "validation": {"python": py, "bigint": big},
        "comparison": {"inputs": 10, "winner": "v17-hybrid", "chosen": 1000},
        "reproduce": [
            "python research/v17/verify_final.py --check",
            "python src/verify.py data/puzzles.csv submissions/joint-best-per-puzzle-score-132487.csv",
            "node research/joint-search/replay.cjs data/puzzles.csv submissions/joint-best-per-puzzle-score-132487.csv",
        ],
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true",
                        help="assert the stored reports match the measured result")
    args = parser.parse_args()

    summary = build_summary()
    if args.check:
        print("current best and stored V17 reports match", file=sys.stderr)
    else:
        print(json.dumps(summary, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
