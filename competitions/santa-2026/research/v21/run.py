"""Sharded verified runner for the v21.6 value-set annealer.

Only our own input programs are used.  Each shard runs the external optimizer
single-threaded; results are merged by strict per-puzzle improvement and
replayed before the combined CSV is written.
"""

from __future__ import annotations

import argparse
import csv
import json
import os
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
SANTA = HERE.parents[1]
sys.path.insert(0, str(SANTA / "src"))
from algorithms.common import replay  # noqa: E402

TOOLS = SANTA / "experiments" / "v21-tools"
BINARY = TOOLS / "v21_triwalk_pro"


def read_rows(path):
    with open(path, newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def read_programs(path):
    with open(path, newline="", encoding="utf-8") as f:
        return {row["id"]: json.loads(row["program"]) for row in csv.DictReader(f)}


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("puzzles")
    ap.add_argument("input")
    ap.add_argument("output")
    ap.add_argument("--time", type=float, default=10.0, help="seconds per puzzle")
    ap.add_argument("--seed", type=int, default=20261220)
    ap.add_argument("--shards", type=int, default=8)
    ap.add_argument("--jobs", type=int, default=None)
    ap.add_argument("--temp-mode", choices=("multi", "multi6", "none"), default="multi")
    ap.add_argument("--variants-jsonl", default=None)
    ap.add_argument("--report", default=None)
    args = ap.parse_args()
    if not BINARY.is_file():
        raise SystemExit(f"missing {BINARY}; run python research/v21/build.py")

    puzzles_path = Path(args.puzzles).resolve()
    input_path = Path(args.input).resolve()
    output_path = Path(args.output).resolve()
    if output_path.exists():
        raise SystemExit(f"output exists: {output_path}")
    rows = read_rows(puzzles_path)
    base = read_programs(input_path)
    ids = [row["id"] for row in rows]
    if set(ids) != set(base):
        raise SystemExit("puzzle/input id sets differ")
    by_id = {row["id"]: row for row in rows}

    work = output_path.parent / (output_path.stem + ".v21")
    work.mkdir(parents=True, exist_ok=True)
    shards = max(1, min(args.shards, len(ids)))
    shard_ids = [[] for _ in range(shards)]
    for i, pid in enumerate(ids):
        shard_ids[i % shards].append(pid)
    jobs = args.jobs or shards
    env = os.environ.copy()
    env["DYLD_LIBRARY_PATH"] = str(TOOLS) + ":" + env.get("DYLD_LIBRARY_PATH", "")
    env["LD_LIBRARY_PATH"] = str(TOOLS) + ":" + env.get("LD_LIBRARY_PATH", "")
    env["OMP_NUM_THREADS"] = "1"

    def run_shard(index):
        ids_file = work / f"ids-{index:02d}.txt"
        out_file = work / f"out-{index:02d}.csv"
        log_file = work / f"log-{index:02d}.txt"
        ids_file.write_text("\n".join(shard_ids[index]) + "\n")
        cmd = [str(BINARY), "--puzzles", str(puzzles_path), "--in-csv", str(input_path),
               "--ids-file", str(ids_file), "--out-csv", str(out_file),
               "--time", str(args.time), "--seed", str(args.seed), "--threads", "1"]
        if args.temp_mode == "multi":
            cmd.append("--multi-temp")
        elif args.temp_mode == "multi6":
            cmd.append("--multi-temp-6")
        if args.variants_jsonl:
            cmd += ["--variants-jsonl", str(Path(args.variants_jsonl).resolve())]
        with log_file.open("w") as log:
            proc = subprocess.run(cmd, env=env, stdout=log, stderr=subprocess.STDOUT)
        if proc.returncode:
            raise RuntimeError(f"shard {index} failed rc={proc.returncode}: {log_file}")
        return index, out_file, log_file

    with ThreadPoolExecutor(max_workers=jobs) as pool:
        results = list(pool.map(run_shard, range(shards)))

    merged = {pid: base[pid] for pid in ids}
    changed = []
    invalid = []
    covered = set()
    for _index, out_file, log_file in results:
        for row in read_rows(out_file):
            pid = row["id"]
            if pid not in merged:
                raise RuntimeError(f"unexpected id {pid} in {out_file}")
            program = json.loads(row["program"])
            try:
                replay(by_id[pid], program)
            except Exception as exc:  # noqa: BLE001 - keep the verified incumbent
                invalid.append({"id": pid, "error": repr(exc)})
                continue
            covered.add(pid)
            if len(program) < len(merged[pid]):
                merged[pid] = program
                changed.append(pid)
    missing = set(ids) - covered
    with output_path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(("id", "program"))
        for pid in ids:
            writer.writerow((pid, json.dumps(merged[pid], separators=(",", ":"))))

    report = {
        "puzzles": len(ids), "shards": shards, "time": args.time, "seed": args.seed,
        "temp_mode": args.temp_mode, "input": str(input_path),
        "input_score": sum(map(len, base.values())), "score": sum(map(len, merged.values())),
        "improved": len(changed), "saved": sum(len(base[p]) - len(merged[p]) for p in changed),
        "invalid_candidates": invalid, "missing_from_shards": sorted(missing)[:20],
        "output": str(output_path), "log_dir": str(work),
    }
    if args.report:
        Path(args.report).write_text(json.dumps(report, indent=2, sort_keys=True) + "\n")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
