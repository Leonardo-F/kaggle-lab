#!/usr/bin/env python3
"""Apply the same v21.6 budget to V19 (arm A) and to the compile-length V19 (arm B)."""
from __future__ import annotations

import csv
import json
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path.insert(0, str(ROOT / "research/v22-roadmap"))
sys.path.insert(0, str(ROOT / "research/v22-roadmap/fromzero"))

from window_ab import run_v21_arm, dual_validate  # noqa: E402


def read_programs(path):
    return {r["id"]: json.loads(r["program"]) for r in csv.DictReader(open(path, newline=""))}


def write_csv(path, ids, progs):
    with open(path, "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["id", "program"])
        for pid in ids:
            w.writerow([pid, json.dumps(progs[pid], separators=(",", ":"))])


def main():
    stage = sys.argv[1]
    outdir = Path(sys.argv[2])
    budget = float(sys.argv[3]) if len(sys.argv) > 3 else 10.0
    outdir.mkdir(parents=True, exist_ok=True)
    cohort = json.loads((HERE.parent / "cohorts.json").read_text())
    ids = cohort[stage]
    pz = HERE.parent / f"{stage}_puzzles.csv"
    v19 = read_programs(ROOT / "experiments/v19-full/v19.csv")
    b = read_programs(ROOT / f"experiments/v22-roadmap/fromzero/B-{stage}.csv")
    res = {}
    for arm, base in (("A", v19), ("B", b)):
        inp = outdir / f"input-{arm}.csv"
        write_csv(inp, ids, {i: base[i] for i in ids})
        out, info = run_v21_arm(ids, pz, inp, outdir / f"work-{arm}", budget=budget)
        write_csv(outdir / f"after-{arm}.csv", ids, out)
        py, js, ok = dual_validate(pz, outdir / f"after-{arm}.csv", outdir / f"after-{arm}")
        res[arm] = dict(score=sum(len(out[i]) for i in ids), cpu=info["cpu_seconds"],
                        validation=ok)
    per = []
    for i in ids:
        a = json.loads(next(r["program"] for r in csv.DictReader(open(outdir / "after-A.csv")) if r["id"] == i))
        b2 = json.loads(next(r["program"] for r in csv.DictReader(open(outdir / "after-B.csv")) if r["id"] == i))
        per.append(dict(id=i, after_A=len(a), after_B=len(b2), A_minus_B=len(a) - len(b2)))
    summary = dict(stage=stage, budget=budget, result=res,
                   sum_A_minus_B=sum(x["A_minus_B"] for x in per),
                   wins=sum(x["A_minus_B"] > 0 for x in per),
                   losses=sum(x["A_minus_B"] < 0 for x in per),
                   ties=sum(x["A_minus_B"] == 0 for x in per), per=per)
    (outdir / "summary.json").write_text(json.dumps(summary, indent=2) + "\n")
    print(json.dumps({k: v for k, v in summary.items() if k != "per"}, indent=2))


if __name__ == "__main__":
    main()
