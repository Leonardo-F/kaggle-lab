#!/usr/bin/env python3
"""Apply the same v21.6 ``--cpu --multi-temp --threads 1 --time 3`` pass to both arms.

Arm A input  = the frozen V19 program for each cohort id
               (subset of experiments/v19-full/v19.csv).
Arm B input  = the from-zero compile-length choice output for the same ids
               (experiments/v23-next/signal/B-zero.csv).

The v21.6 binary is called through the unchanged
``research/v22-roadmap/window_ab.py::run_v21_arm`` helper, but with the
pre-registered NEW seed 20261232 (v22 used 20261228) and 8 shards.  No v22
file is modified.

Usage:
  python3 research/v23-next/signal/run_after.py [--jobs 8]
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
EXP = ROOT / "experiments" / "v23-next" / "signal"
sys.path.insert(0, str(ROOT / "research" / "v22-roadmap"))
sys.path.insert(0, str(ROOT / "src"))

from window_ab import run_v21_arm  # noqa: E402

SEED = 20261232          # v23 fixed seed (v22 used 20261228)
BUDGET = 3.0             # CPU seconds per puzzle, per arm
JOBS = 8
BINARY = ROOT / "experiments" / "v21-tools" / "v21_triwalk_pro"
V19 = ROOT / "experiments" / "v19-full" / "v19.csv"


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def read_sub(path: Path):
    return {r["id"]: json.loads(r["program"])
            for r in csv.DictReader(open(path, newline=""))}


def write_sub(path: Path, ids, progs):
    with open(path, "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["id", "program"])
        for pid in ids:
            w.writerow([pid, json.dumps(progs[pid], separators=(",", ":"))])


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--jobs", type=int, default=JOBS)
    ap.add_argument("--skip-a", action="store_true", help="only run B (resume helper)")
    ap.add_argument("--skip-b", action="store_true", help="only run A (resume helper)")
    a = ap.parse_args()
    EXP.mkdir(parents=True, exist_ok=True)

    cohort = json.loads((HERE / "cohort.json").read_text())
    ids = cohort["ids"]
    subset = HERE / "subset_puzzles.csv"
    assert sha256_file(subset) == cohort["subset_puzzles_sha256"]

    v19 = read_sub(V19)
    bzero = read_sub(EXP / "B-zero.csv")
    assert set(bzero) == set(ids), "B-zero.csv ids differ from cohort"
    assert set(ids) <= set(v19), "v19.csv missing cohort ids"

    # input CSVs are written in cohort order and hashed into the run manifest
    write_sub(EXP / "input-A.csv", ids, {i: v19[i] for i in ids})
    write_sub(EXP / "input-B.csv", ids, {i: bzero[i] for i in ids})

    runs = {}
    for arm in ("A", "B"):
        if (arm == "A" and a.skip_a) or (arm == "B" and a.skip_b):
            continue
        inp = EXP / f"input-{arm}.csv"
        work = EXP / f"work-{arm}"
        t0 = time.time()
        out, info = run_v21_arm(ids, subset, inp, work, seed=SEED, budget=BUDGET,
                                jobs=a.jobs)
        wall = round(time.time() - t0, 1)
        write_sub(EXP / f"after-{arm}.csv", ids, out)
        runs[arm] = dict(
            input=str(inp.relative_to(ROOT)),
            input_sha256=sha256_file(inp),
            output=str((EXP / f"after-{arm}.csv").relative_to(ROOT)),
            output_sha256=sha256_file(EXP / f"after-{arm}.csv"),
            cpu_seconds=info["cpu_seconds"],
            wall_seconds=info["wall_seconds"],
            helper_wall_seconds=wall,
            seen=info["seen"],
            shard_outputs=info["shard_outputs"],
        )
        print(arm, "after_score", sum(len(out[i]) for i in ids),
              "cpu", info["cpu_seconds"], "wall", info["wall_seconds"], flush=True)

    manifest = dict(
        purpose="v23 signal after-optimizer A/B",
        run_utc=datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        seed=SEED, budget_cpu_seconds=BUDGET, jobs=a.jobs,
        binary=str(BINARY.relative_to(ROOT)),
        binary_sha256=sha256_file(BINARY),
        flags=["--cpu", "--multi-temp", "--threads", "1", "--time", str(BUDGET),
               "--seed", str(SEED)],
        cohort_ids_sha256=cohort["ids_sha256"],
        subset_puzzles_sha256=sha256_file(subset),
        runs=runs,
    )
    (EXP / "after_run.json").write_text(json.dumps(manifest, indent=2) + "\n")
    print(json.dumps(manifest, indent=2), flush=True)


if __name__ == "__main__":
    main()
