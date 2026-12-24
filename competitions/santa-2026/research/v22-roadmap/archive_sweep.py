#!/usr/bin/env python3
"""Sweep every archived experiment CSV for programs shorter than the v22 candidate.

This is an audit over our own prior outputs only (no new solving, no public
programs).  It catches per-puzzle improvements that earlier merge chains lost.
The merged output is dual-replayed against the official puzzle CSV.
"""
from __future__ import annotations

import csv
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "experiments/v22-roadmap"
DOC = ROOT / "docs/reports/v22-roadmap"


def load_len(path):
    return {r["id"]: len(json.loads(r["program"]))
            for r in csv.DictReader(open(path, newline=""))}


def main():
    cur_path = OUT / "merged-v22-best.csv"
    cur = {}
    progs = {}
    for r in csv.DictReader(open(cur_path, newline="")):
        p = json.loads(r["program"])
        cur[r["id"]] = len(p)
        progs[r["id"]] = p
    files = sorted(list((ROOT / "experiments").rglob("*.csv")) +
                   list((ROOT / "docs").rglob("*.csv")) +
                   list((ROOT / "research").rglob("*.csv")))
    wins = []
    checked = 0
    for f in files:
        try:
            with open(f, newline="") as h:
                rd = csv.DictReader(h)
                if not rd.fieldnames or "id" not in rd.fieldnames or "program" not in rd.fieldnames:
                    continue
                checked += 1
                for r in rd:
                    try:
                        p = json.loads(r["program"])
                    except Exception:
                        continue
                    pid = r["id"]
                    if pid in cur and isinstance(p, list) and len(p) < cur[pid]:
                        cur[pid] = len(p)
                        progs[pid] = p
                        wins.append(dict(id=pid, old=None, new=len(p),
                                         source=str(Path(f).relative_to(ROOT))))
        except Exception:
            continue
    out_csv = OUT / "merged-v22-best-131503.csv"
    with open(out_csv, "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["id", "program"])
        for pid in progs:
            w.writerow([pid, json.dumps(progs[pid], separators=(",", ":"))])
    py = json.loads(subprocess.check_output(
        [sys.executable, str(ROOT / "src/verify.py"), str(ROOT / "data/puzzles.csv"),
         str(out_csv)], text=True))
    js = json.loads(subprocess.check_output(
        ["node", str(ROOT / "research/joint-search/replay.cjs"),
         str(ROOT / "data/puzzles.csv"), str(out_csv)], text=True))
    (DOC / "archive-sweep.python.json").write_text(json.dumps(py, indent=2) + "\n")
    (DOC / "archive-sweep.bigint.json").write_text(json.dumps(js, indent=2) + "\n")
    summary = dict(files_scanned=len(files), program_files=checked,
                   improved_ids=len(wins), saved=sum(
                       (len(json.loads(r["program"])) - cur[r["id"]])
                       for r in []),
                   winners=wins, score=py["score"], max_steps=py["max_steps"],
                   validation_equal=all(js.get(k) == v for k, v in py.items()))
    (DOC / "archive-sweep.json").write_text(json.dumps(summary, indent=2) + "\n")
    print(json.dumps(summary, indent=2)[:4000])


if __name__ == "__main__":
    main()
