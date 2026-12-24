#!/usr/bin/env python3
"""Write the V18 P1 pre-registration/freeze record.

Run from ``competitions/santa-2026`` before the dev run::

    python research/v18-p1/freeze.py \
      --cohorts experiments/v18-p1/cohorts \
      --tools experiments/v18-p1/tools \
      --out research/v18-p1/frozen.json

The record binds cohort hashes, constructor seeds/params, the shared-hub
candidate rule, CPU caps, tool/binary and source hashes.  It must not be
regenerated after the dev outcome is known.
"""

from __future__ import annotations

import argparse
import datetime
import hashlib
import json
import os
import platform
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(ROOT / "src"))
from run_batch import ARM_CONFIG, BLOOM_ARGS  # noqa: E402
import shared_hub  # noqa: E402

SOURCE_FILES = (
    "research/v18-p1/cohorts.py",
    "research/v18-p1/shared_hub.py",
    "research/v18-p1/run_batch.py",
    "research/v18-p1/freeze.py",
    "research/joint-search/run.py",
    "research/joint-search/replay.cjs",
    "src/verify.py",
    "src/algorithms/common.py",
    "src/algorithms/cone_graph.py",
    "src/algorithms/construct.py",
    "src/algorithms/optimizer_inputs.py",
    "src/algorithms/schedule.py",
    "src/algorithms/schedule_local.py",
    "src/algorithms/graph.py",
    "src/algorithms/native/build.py",
    "src/algorithms/native/fractional_graph.cpp",
)

BUDGETS = {
    "puzzle_cpu_cap_seconds": 20.0,
    "batch_cpu_cap_seconds_per_arm": 180.0,
    "constructor_call_wall_timeout_seconds": 25.0,
    "bloom_proposal_wall_timeout_seconds": 20.0,
    "single_process_alternating": True,
    "order": "24-row cohort order; 1st row A then B, 2nd B then A, alternating",
}
CANDIDATE_RULE = {
    "proposer": "frozen native bloom global_basis candidate ranking from stderr",
    "bloom_args": BLOOM_ARGS,
    "candidate_filters": [
        "0 < h <= value_limit",
        "h not in starting_values",
        "h not in targets",
        "deduplicate",
        "covered target group size is 2 or 3 under the frozen common-dependency cost",
    ],
    "candidate_cap": 2,
    "B_configs": ["top1 hub", "top1 + top2 hubs"],
    "selection": "shortest legal program; ties keep the earlier config (top1 only)",
    "fallback": "no usable shared-hub candidate: run the same raw constructor without extra targets",
    "extra_outputs": "hub values are appended to a copy of the puzzle target list; verification is against the original targets",
}


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cohorts", type=Path, required=True)
    parser.add_argument("--tools", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()

    meta = json.loads((args.cohorts / "meta.json").read_text())
    frozen = {
        "schema": "v18-p1-freeze-1",
        "experiment": "V18 P1 shared cross-target decomposition",
        "created_utc": datetime.datetime.now(datetime.timezone.utc).isoformat(),
        "route": "R: from-puzzle construction only; no inner/outer walk or polish; no history CSV; no V14/Astra",
        "data": {
            "puzzles_path": "data/puzzles.csv",
            "puzzles_sha256": sha(ROOT / "data/puzzles.csv"),
            "n": 1000,
        },
        "cohorts": {
            "dev": meta["V18-P1-dev"],
            "check": meta["V18-P1-check"],
            "selection": (
                "same santa131-v1 hash sort and 8/8/8 strata; positions 48..55 per stratum "
                "for dev and 56..63 for check. Original six small-batch cohorts use 0..47; "
                "V17 R03 already observed positions 0..7 per stratum, so V18 P1 uses fresh "
                "non-overlapping positions. This is not an unseen official test set."
            ),
        },
        "raw_config": ARM_CONFIG,
        "shared_hub_config": CANDIDATE_RULE,
        "budgets": BUDGETS,
        "environment": {
            "platform": platform.platform(),
            "python": platform.python_version(),
            "machine": platform.machine(),
            "cpu_count": os.cpu_count(),
        },
        "tools": {
            cfg["tool"]: {
                "path": f"experiments/v18-p1/tools/{cfg['tool']}",
                "sha256": sha(args.tools / cfg["tool"]),
                "manifest": json.loads((args.tools / (cfg["tool"] + ".json")).read_text()),
            }
            for cfg in ARM_CONFIG.values()
        },
        "bloom": {
            "path": "experiments/native-current/bloom",
            "sha256": sha(shared_hub.BLOOM_BINARY),
            "args": BLOOM_ARGS,
        },
        "source_sha256": {name: sha(ROOT / name) for name in SOURCE_FILES},
    }
    freeze_path = args.out
    freeze_path.write_text(json.dumps(frozen, ensure_ascii=False, indent=2, sort_keys=True) + "\n")
    print(json.dumps({"out": str(freeze_path), "sha256": sha(freeze_path), "created": frozen["created_utc"]}, indent=2))


if __name__ == "__main__":
    main()
