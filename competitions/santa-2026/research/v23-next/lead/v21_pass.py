#!/usr/bin/env python3
"""A plain v21.6 CPU-budgeted pass from the 131,503 research candidate.

8 single-thread shards, --cpu --multi-temp --threads 1, one fixed seed.
Only strictly shorter, replay-legal candidates replace the input.
"""
from __future__ import annotations

import argparse
import concurrent.futures
import csv
import json
import os
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "src"))
from algorithms.cone_graph import replay  # noqa: E402

BINARY = ROOT / "experiments/v21-tools/v21_triwalk_pro"
TOOLS = BINARY.parent


def read_sub(path):
    return {r["id"]: json.loads(r["program"])
            for r in csv.DictReader(open(path, newline=""))}


def write_sub(path, ids, progs):
    with open(path, "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["id", "program"])
        for pid in ids:
            w.writerow([pid, json.dumps(progs[pid], separators=(",", ":"))])


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--input", required=True)
    ap.add_argument("--outdir", required=True)
    ap.add_argument("--time", type=float, default=10.0)
    ap.add_argument("--seed", type=int, default=20261229)
    ap.add_argument("--jobs", type=int, default=8)
    ap.add_argument("--variants-jsonl", default=None)
    a = ap.parse_args()
    out = Path(a.outdir)
    out.mkdir(parents=True, exist_ok=True)
    pz = ROOT / "data/puzzles.csv"
    rows = {r["id"]: r for r in csv.DictReader(open(pz, newline=""))}
    base = read_sub(a.input)
    ids = list(base)
    chunk = 25
    shards = [ids[i:i + chunk] for i in range(0, len(ids), chunk)]
    env = dict(os.environ)
    env["DYLD_LIBRARY_PATH"] = str(TOOLS) + ":" + env.get("DYLD_LIBRARY_PATH", "")
    env["LD_LIBRARY_PATH"] = str(TOOLS) + ":" + env.get("LD_LIBRARY_PATH", "")
    env["OMP_NUM_THREADS"] = "1"
    t0 = time.time()

    def one(k, shard):
        idsf, outf, logf = out / f"ids-{k:02d}.txt", out / f"out-{k:02d}.csv", out / f"log-{k:02d}.txt"
        idsf.write_text("\n".join(shard) + "\n")
        cmd = [str(BINARY), "--puzzles", str(pz), "--in-csv", str(Path(a.input).resolve()),
               "--ids-file", str(idsf), "--out-csv", str(outf), "--time", str(a.time),
               "--seed", str(a.seed), "--threads", "1", "--cpu", "--multi-temp"]
        if a.variants_jsonl:
            cmd += ["--variants-jsonl", str(Path(a.variants_jsonl).resolve())]
        with logf.open("w") as log:
            r = subprocess.run(cmd, env=env, stdout=log, stderr=subprocess.STDOUT,
                               timeout=a.time * len(shard) * 3 + 300)
        if r.returncode:
            raise SystemExit(f"shard {k} rc {r.returncode}")
        return k

    with concurrent.futures.ThreadPoolExecutor(max_workers=a.jobs) as ex:
        list(ex.map(lambda kv: one(*kv), enumerate(shards)))
    got = {}
    seen = set()
    for k in range(len(shards)):
        for r in csv.DictReader(open(out / f"out-{k:02d}.csv", newline="")):
            pid = r["id"]; p = json.loads(r["program"]); seen.add(pid)
            try:
                replay((json.loads(rows[pid]["starting_values"]),
                        json.loads(rows[pid]["targets"]),
                        int(rows[pid]["value_limit"]), int(rows[pid]["registers"])), p)
            except Exception:
                continue
            if len(p) < len(got.get(pid, base[pid])):
                got[pid] = p
    merged = {pid: got.get(pid, base[pid]) for pid in ids}
    write_sub(out / "out.csv", ids, merged)
    summary = dict(input=str(a.input), seed=a.seed, time=a.time, jobs=a.jobs,
                   input_score=sum(len(v) for v in base.values()),
                   score=sum(len(v) for v in merged.values()),
                   improved=sum(1 for i in ids if len(merged[i]) < len(base[i])),
                   saved=sum(len(base[i]) - len(merged[i]) for i in ids),
                   seen=len(seen), missing=[i for i in ids if i not in seen],
                   wall_seconds=round(time.time() - t0, 1))
    (out / "summary.json").write_text(json.dumps(summary, indent=2) + "\n")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
