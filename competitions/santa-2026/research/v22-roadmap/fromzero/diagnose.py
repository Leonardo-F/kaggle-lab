#!/usr/bin/env python3
"""Audit the existing InverseBeam price ranking against compiled node counts.

For every `solve` call of the V18 raw stage we read the candidate (size,
price) stream written by the shadow build (behaviour unchanged).  A call is an
"inversion" when some candidate has a strictly smaller node count while its
price (the existing scoring term) is no larger than the chosen winner's price.
"""
from __future__ import annotations

import csv
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path.insert(0, str(ROOT / "src"))

from algorithms.raw_v18 import RAW_CONFIG, stratum, child_seed  # noqa: E402
from algorithms.construct import synthesis_data  # noqa: E402

SCORE = ROOT / "experiments/v22-roadmap/fromzero/scorebuild"


def main():
    cohort = json.loads((HERE.parent / "cohorts.json").read_text())
    ids = cohort["dev"]
    rows = {r["id"]: r for r in csv.DictReader(open(ROOT / "data/puzzles.csv", newline=""))}
    events = []
    for pid in ids:
        row = rows[pid]
        cfg = RAW_CONFIG[stratum(row)]
        fd, dump = tempfile.mkstemp(prefix="score-", suffix=".txt")
        os.close(fd)
        env = dict(os.environ)
        env["SANTA_SCORE_DUMP"] = dump
        cmd = [str(SCORE / cfg["tool"]), str(child_seed(pid, cfg["seed"])),
               str(json.loads(row["registers"])), *cfg["params"]]
        proc = subprocess.run(cmd, input=synthesis_data(row, {}), text=True,
                              capture_output=True, env=env, timeout=1800)
        if proc.returncode:
            raise SystemExit(f"{pid}: {proc.stderr[-300:]}")
        calls = []
        cur = None
        for line in Path(dump).read_text().splitlines():
            t = line.split()
            if t[0] == "@begin":
                cur = dict(call=int(t[1]), cands=[])
                calls.append(cur)
            elif t[0] == "@cand" and cur is not None:
                cur["cands"].append((int(t[1]), float(t[2])))
            elif t[0] == "@end" and cur is not None:
                cur["wsize"] = int(t[2])
                cur["wprice"] = float(t[3])
        os.unlink(dump)
        for c in calls:
            if "wsize" not in c:
                continue
            best = min((s for s, p in c["cands"] if p <= c["wprice"] + 1e-9),
                       default=c["wsize"])
            events.append(dict(id=pid, call=c["call"], winner=c["wsize"],
                               best_smaller=best, winner_price=c["wprice"],
                               candidates=len(c["cands"]),
                               inversion=best < c["wsize"]))
    inversions = [e for e in events if e["inversion"]]
    out = dict(ids=ids, solve_calls=len(events), inversions=len(inversions),
               saved_if_switched=sum(e["winner"] - e["best_smaller"] for e in inversions),
               examples=inversions[:20], events=events)
    (HERE / "diagnose-dev.json").write_text(json.dumps(out, indent=2) + "\n")
    print(json.dumps({k: out[k] for k in ("solve_calls", "inversions", "saved_if_switched")},
                     indent=2))
    for e in inversions[:10]:
        print(e)


if __name__ == "__main__":
    main()
