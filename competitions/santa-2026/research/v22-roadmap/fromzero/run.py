#!/usr/bin/env python3
"""Run arm B (compiled-length two-stage constructor choice) on a frozen cohort.

Resumable: every completed puzzle is appended (program included) to
``<out>.partial.jsonl``; pass the same --out again to continue.
"""
from __future__ import annotations

import argparse
import concurrent.futures
import csv
import json
import os
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(ROOT / "src"))

import chain  # noqa: E402


def work(row):
    t = time.time()
    try:
        p = chain.search_v19_compilechoice(row)
        return row["id"], len(p), p, None, time.time() - t
    except Exception as exc:  # keep the failure visible
        return row["id"], None, None, repr(exc), time.time() - t


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--cohort", choices=("dev", "holdout"), required=True)
    ap.add_argument("--jobs", type=int, default=8)
    ap.add_argument("--out", required=True)
    ap.add_argument("--csv", required=True)
    a = ap.parse_args()
    cohort = json.loads((HERE.parent / "cohorts.json").read_text())
    ids = cohort[a.cohort]
    rows = {r["id"]: r for r in csv.DictReader(
        open(HERE.parent / f"{a.cohort}_puzzles.csv", newline=""))}
    partial = Path(a.out + ".partial.jsonl")
    done = {}
    if partial.exists():
        for line in partial.read_text().splitlines():
            if line.strip():
                rec = json.loads(line)
                done[rec["id"]] = rec
        print("resume: done", len(done), flush=True)
    todo = [i for i in ids if i not in done]
    t0 = time.time()
    if todo:
        with concurrent.futures.ProcessPoolExecutor(max_workers=a.jobs) as ex:
            futs = [ex.submit(work, rows[i]) for i in todo]
            for fut in concurrent.futures.as_completed(futs):
                pid, steps, prog, err, secs = fut.result()
                rec = dict(id=pid, steps=steps, error=err, seconds=round(secs, 2))
                if prog is not None:
                    rec["program"] = prog
                done[pid] = rec
                with open(partial, "a") as f:
                    f.write(json.dumps(rec) + "\n")
                    f.flush()
                    os.fsync(f.fileno())
                print(pid, steps, f"{secs:.1f}s", err or "", flush=True)
    result = {i: dict(steps=done[i]["steps"], error=done[i].get("error"),
                      seconds=done[i].get("seconds")) for i in ids}
    programs = {i: done[i].get("program") for i in ids}
    Path(a.out).write_text(json.dumps(dict(cohort=a.cohort, ids=ids, result=result,
                                            wall_seconds=round(time.time() - t0, 1)),
                                       indent=2) + "\n")
    if any(programs[i] is None for i in ids):
        raise SystemExit("missing programs: " + repr([i for i in ids if programs[i] is None][:10]))
    with open(a.csv, "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["id", "program"])
        for pid in ids:
            w.writerow([pid, json.dumps(programs[pid], separators=(",", ":"))])
    v19 = {r["id"]: len(json.loads(r["program"])) for r in csv.DictReader(
        open(ROOT / "experiments/v19-full/v19.csv", newline=""))}
    print("DONE", "B", sum(result[i]["steps"] for i in ids),
          "A", sum(v19[i] for i in ids),
          "delta_A_minus_B", sum(v19[i] - result[i]["steps"] for i in ids),
          "wall", round(time.time() - t0, 1))


if __name__ == "__main__":
    main()
