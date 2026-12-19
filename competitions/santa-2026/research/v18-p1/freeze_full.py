#!/usr/bin/env python3
"""Freeze the V18 P1 1,000-puzzle expansion before running it.

The A/B construction code and shared-hub rule are unchanged from the
pre-registered 24-puzzle experiment.  The only scaled number is the per-arm
CPU cap: 180 CPU seconds per 24-puzzle batch -> 7,500 CPU seconds for 1,000
puzzles; the per-puzzle cap remains 20 seconds.
"""

from __future__ import annotations

import argparse
import datetime
import hashlib
import json
import platform
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(ROOT / "src"))
from run_batch import ARM_CONFIG, BLOOM_ARGS  # noqa: E402

EXTRA_SOURCES = (
    "research/v18-p1/run_full.py",
    "research/v18-p1/freeze_full.py",
)


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=ROOT / "research/v18-p1/frozen-full.json")
    args = parser.parse_args()
    small = json.loads((ROOT / "research/v18-p1/frozen.json").read_text())
    payload = {
        "schema": "v18-p1-full-freeze-1",
        "experiment": "V18 P1 full 1,000-puzzle expansion",
        "created_utc": datetime.datetime.now(datetime.timezone.utc).isoformat(),
        "authorization": "user message: 先扩大到1000题测试吧，然后去探索新的方案或优化",
        "parent_frozen": {
            "path": "research/v18-p1/frozen.json",
            "sha256": sha(ROOT / "research/v18-p1/frozen.json"),
        },
        "data": {
            "path": "data/puzzles.csv",
            "n": 1000,
            "sha256": sha(ROOT / "data/puzzles.csv"),
        },
        "raw_config": ARM_CONFIG,
        "shared_hub_config": small["shared_hub_config"],
        "budgets": {
            "puzzle_cpu_cap_seconds": 20.0,
            "batch_cpu_cap_seconds_per_arm": 7500.0,
            "batch_cap_note": "180 CPU seconds per 24-puzzle batch x 1000/24 = 7500; per-puzzle cap unchanged",
            "constructor_call_wall_timeout_seconds": 25.0,
            "bloom_proposal_wall_timeout_seconds": 20.0,
            "single_process_alternating": True,
            "order": "official 1000-row order; 1st row A then B, 2nd B then A, alternating",
        },
        "environment": {
            "platform": platform.platform(),
            "python": platform.python_version(),
            "machine": platform.machine(),
        },
        "tools": small["tools"],
        "bloom": small["bloom"],
        "source_sha256": {
            **small["source_sha256"],
            **{name: sha(ROOT / name) for name in EXTRA_SOURCES},
        },
        "outputs": {
            "dir": "experiments/v18-p1/full",
            "records": "records.jsonl",
            "verification": "full-A.csv / full-B.csv",
        },
    }
    args.out.write_text(json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True) + "\n")
    args.out.with_suffix(".sha256").write_text(sha(args.out) + "\n")
    print(json.dumps({"frozen_full": str(args.out), "sha256": sha(args.out)}, indent=2))


if __name__ == "__main__":
    main()
