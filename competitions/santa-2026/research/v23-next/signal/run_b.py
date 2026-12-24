#!/usr/bin/env python3
"""Run arm B (compile-length two-stage constructor choice) from zero on the v23 cohort.

Arm B is exactly ``research/v22-roadmap/fromzero/chain.py::search_v19_compilechoice``
from v22 (unchanged); this driver is a resumable 8-process wrapper that loads the
frozen v23 cohort instead of the v22 cohorts.  Every completed puzzle is appended
to ``<out>.partial.jsonl`` with its program, so a re-run resumes.

Usage:
  python3 research/v23-next/signal/run_b.py --jobs 8 \
      --out experiments/v23-next/signal/B-zero.json \
      --csv experiments/v23-next/signal/B-zero.csv
"""
from __future__ import annotations

import argparse
import concurrent.futures
import csv
import hashlib
import json
import os
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "research" / "v22-roadmap" / "fromzero"))

import chain  # noqa: E402
from algorithms.common import replay as replay_row  # noqa: E402

COHORT = HERE / "cohort.json"
SUBSET = HERE / "subset_puzzles.csv"
CHAIN = ROOT / "research" / "v22-roadmap" / "fromzero" / "chain.py"


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def work(row):
    t = time.perf_counter()
    try:
        p = chain.search_v19_compilechoice(row)
        replay_row(row, p)  # cheap final legality check before serialising
        return row["id"], len(p), p, None, time.perf_counter() - t
    except Exception as exc:  # keep the failure visible, never silently drop
        return row["id"], None, None, repr(exc), time.perf_counter() - t


def read_sub(path):
    return {r["id"]: json.loads(r["program"]) for r in csv.DictReader(open(path, newline=""))}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True, help="experiments/.../B-zero.json")
    ap.add_argument("--csv", required=True, help="experiments/.../B-zero.csv")
    ap.add_argument("--jobs", type=int, default=8)
    a = ap.parse_args()
    out = Path(a.out)
    out.parent.mkdir(parents=True, exist_ok=True)

    cohort = json.loads(COHORT.read_text())
    ids = cohort["ids"]
    assert len(ids) == 100
    assert sha256_file(SUBSET) == cohort["subset_puzzles_sha256"], "subset_puzzles.csv changed"
    rows = {r["id"]: r for r in csv.DictReader(open(SUBSET, newline=""))}
    assert list(rows) == ids and set(rows) == set(ids), "subset_puzzles.csv row set/order mismatch"
    chain_sha = sha256_file(CHAIN)

    partial = Path(str(out) + ".partial.jsonl")
    done = {}
    if partial.exists():
        for line in partial.read_text().splitlines():
            if not line.strip():
                continue
            rec = json.loads(line)
            if rec.get("program") is None or rec.get("error"):
                continue  # a failed record is retried on resume
            done[rec["id"]] = rec
        print("resume: usable done", len(done), flush=True)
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
    if any(programs[i] is None for i in ids):
        raise SystemExit("missing programs: " + repr([i for i in ids if programs[i] is None][:10]))

    payload = dict(
        cohort="v23-signal", n=len(ids), ids=ids, jobs=a.jobs,
        run_utc=datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        chain_path="research/v22-roadmap/fromzero/chain.py",
        chain_function="search_v19_compilechoice",
        chain_sha256=chain_sha,
        subset_puzzles_sha256=sha256_file(SUBSET),
        wall_seconds=round(time.time() - t0, 1),
        result=result,
    )
    out.write_text(json.dumps(payload, indent=2) + "\n")
    with open(a.csv, "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["id", "program"])
        for pid in ids:
            w.writerow([pid, json.dumps(programs[pid], separators=(",", ":"))])

    v19 = {r["id"]: len(json.loads(r["program"])) for r in csv.DictReader(
        open(ROOT / "experiments/v19-full/v19.csv", newline=""))}
    a_sum = sum(v19[i] for i in ids)
    b_sum = sum(result[i]["steps"] for i in ids)
    print("DONE", "B_zero", b_sum, "A_zero", a_sum,
          "bare_A_minus_B", a_sum - b_sum,
          "wins", sum(v19[i] > result[i]["steps"] for i in ids),
          "losses", sum(v19[i] < result[i]["steps"] for i in ids),
          "ties", sum(v19[i] == result[i]["steps"] for i in ids),
          "wall", round(time.time() - t0, 1), flush=True)


if __name__ == "__main__":
    main()
