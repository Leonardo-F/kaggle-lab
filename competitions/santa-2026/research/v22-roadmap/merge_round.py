#!/usr/bin/env python3
"""Merge every v22 legal candidate into the 131,535 baseline by strict per-puzzle min.

Sources are explicit; ties keep the earlier source (baseline first).  Writes the
merged CSV, a per-puzzle provenance table and dual-replay receipts.
"""
from __future__ import annotations

import csv
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "experiments" / "v22-roadmap"
DOC = ROOT / "docs" / "reports" / "v22-roadmap"

SOURCES = (
    ("fromzero-after-A-dev", OUT / "fromzero/after-dev/after-A.csv"),
    ("fromzero-after-B-dev", OUT / "fromzero/after-dev/after-B.csv"),
    ("fromzero-after-A-holdout", OUT / "fromzero/after-holdout/after-A.csv"),
    ("fromzero-after-B-holdout", OUT / "fromzero/after-holdout/after-B.csv"),
    ("window-A-dev", OUT / "window/dev/A.csv"),
    ("window-B-dev", OUT / "window/dev/B.csv"),
    ("window-A-holdout", OUT / "window/holdout/A.csv"),
    ("window-B-holdout", OUT / "window/holdout/B.csv"),
    ("scheduling-A-dev", OUT / "scheduling/dev/A.csv"),
    ("scheduling-B-dev", OUT / "scheduling/dev/B.csv"),
    ("scheduling-A-holdout", OUT / "scheduling/holdout/A.csv"),
    ("scheduling-B-holdout", OUT / "scheduling/holdout/B.csv"),
)


def read(path):
    return {r["id"]: json.loads(r["program"]) for r in csv.DictReader(open(path, newline=""))}


def main():
    base_path = ROOT / "experiments" / "merged-best-131535.csv"
    base = read(base_path)
    order = list(csv.DictReader(open(ROOT / "data/puzzles.csv", newline="")))[0].keys()
    current = {i: list(p) for i, p in base.items()}
    origin = {i: "baseline-131535" for i in base}
    stats = {}
    for name, path in SOURCES:
        if not path.exists():
            stats[name] = dict(present=False)
            continue
        cand = read(path)
        wins = 0
        saved = 0
        for pid, prog in cand.items():
            if pid not in current:
                raise SystemExit(f"unknown id {pid} in {path}")
            if len(prog) < len(current[pid]):
                saved += len(current[pid]) - len(prog)
                current[pid] = prog
                origin[pid] = name
                wins += 1
        stats[name] = dict(present=True, ids=len(cand), wins=wins, saved=saved)
    out_csv = OUT / "merged-v22-best.csv"
    with open(out_csv, "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["id", "program"])
        for pid in base:
            w.writerow([pid, json.dumps(current[pid], separators=(",", ":"))])
    with open(DOC / "sources.csv", "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["id", "baseline", "merged", "saved", "source"])
        for pid in base:
            w.writerow([pid, len(base[pid]), len(current[pid]),
                        len(base[pid]) - len(current[pid]), origin[pid]])
    py = json.loads(subprocess.check_output(
        [sys.executable, str(ROOT / "src/verify.py"), str(ROOT / "data/puzzles.csv"),
         str(out_csv)], text=True))
    js = json.loads(subprocess.check_output(
        ["node", str(ROOT / "research/joint-search/replay.cjs"),
         str(ROOT / "data/puzzles.csv"), str(out_csv)], text=True))
    (DOC / "merged-v22-best.python.json").write_text(json.dumps(py, indent=2) + "\n")
    (DOC / "merged-v22-best.bigint.json").write_text(json.dumps(js, indent=2) + "\n")
    summary = dict(baseline=sum(len(p) for p in base.values()),
                   merged=sum(len(p) for p in current.values()),
                   wins=sum(1 for i in base if origin[i] != "baseline-131535"),
                   saved=sum(len(base[i]) - len(current[i]) for i in base),
                   sources=stats,
                   validation=dict(python=py, bigint=js,
                                   equal=all(js.get(k) == v for k, v in py.items())))
    (DOC / "merge-summary.json").write_text(json.dumps(summary, indent=2) + "\n")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
