#!/usr/bin/env python3
"""v53 time-scaling probe: does v21.6 yield scale with per-puzzle time on the 131,155 candidate?

Pre-registered (see freeze.json written by --freeze):
  dev = 12 puzzles from L>200 + 12 puzzles from 150<L<=200, deterministic stride by length.
  arms (all --cpu --multi-temp --threads 1, same variants pool as v48/v49):
    A10   : t=10  seed S1
    A60   : t=60  seed S1
    A240a : t=240 seed S1
    A240b : t=240 seed S2
  A240best = per-puzzle min(A240a, A240b).
  Gate G1 (to justify a long targeted pass):  saved(A240best) >= 2*saved(A10)  AND  saved(A240best) >= 6.
Only strictly shorter, replay-legal programs count.
"""
from __future__ import annotations

import argparse
import csv
import json
import os
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))
from algorithms.cone_graph import replay  # noqa: E402

HERE = Path(__file__).resolve().parent
BINARY = ROOT / "experiments/v21-tools/v21_triwalk_pro"
PUZZLES = ROOT / "data/puzzles.csv"
VARIANTS = ROOT / "experiments/v48-variants/variants.jsonl"
INPUT = ROOT / "submissions/joint-best-per-puzzle-score-131155.csv"
ARMS = [("A10", 10, 20261260), ("A60", 60, 20261260), ("A240a", 240, 20261260), ("A240b", 240, 20261261)]


def read_sub(path):
    return {r["id"]: json.loads(r["program"]) for r in csv.DictReader(open(path, newline=""))}


def freeze():
    base = read_sub(INPUT)
    order = sorted(base, key=lambda p: (-len(base[p]), p))
    long200 = [p for p in order if len(base[p]) > 200]
    mid = [p for p in order if 150 < len(base[p]) <= 200]
    dev = long200[:: len(long200) // 12][:12] + mid[:: len(mid) // 12][:12]
    fz = dict(input=str(INPUT.relative_to(ROOT)), input_score=sum(len(v) for v in base.values()),
              rule="sort by (-L,id); L>200 stride floor(n/12) take 12; 150<L<=200 stride floor(n/12) take 12",
              pool_long200=len(long200), pool_mid=len(mid),
              dev=[dict(id=p, L=len(base[p])) for p in dev],
              arms=[dict(name=n, time=t, seed=s) for n, t, s in ARMS],
              gate="saved(A240best) >= 2*saved(A10) AND saved(A240best) >= 6",
              variants=str(VARIANTS.relative_to(ROOT)))
    (HERE / "freeze.json").write_text(json.dumps(fz, indent=2) + "\n")
    print(json.dumps(fz, indent=2))


def run():
    fz = json.load(open(HERE / "freeze.json"))
    base = read_sub(INPUT)
    rows = {r["id"]: r for r in csv.DictReader(open(PUZZLES, newline=""))}
    out = HERE / "runs"
    out.mkdir(exist_ok=True)
    env = dict(os.environ)
    env["DYLD_LIBRARY_PATH"] = str(BINARY.parent) + ":" + env.get("DYLD_LIBRARY_PATH", "")
    env["OMP_NUM_THREADS"] = "1"
    jobs = [(d["id"], n, t, s) for d in fz["dev"] for n, t, s in ARMS]
    t0 = time.time()

    def one(job):
        pid, name, t, s = job
        idsf, outf, logf = out / f"{pid}-{name}.ids", out / f"{pid}-{name}.csv", out / f"{pid}-{name}.log"
        idsf.write_text(pid + "\n")
        cmd = [str(BINARY), "--puzzles", str(PUZZLES), "--in-csv", str(INPUT), "--ids-file", str(idsf),
               "--out-csv", str(outf), "--time", str(t), "--seed", str(s), "--threads", "1",
               "--cpu", "--multi-temp", "--variants-jsonl", str(VARIANTS)]
        ts = time.time()
        with logf.open("w") as log:
            r = subprocess.run(cmd, env=env, stdout=log, stderr=subprocess.STDOUT, timeout=t * 4 + 300)
        return dict(id=pid, arm=name, time=t, seed=s, rc=r.returncode, wall=round(time.time() - ts, 1),
                    out=str(outf) if outf.exists() else None)

    with ThreadPoolExecutor(max_workers=10) as ex:
        res = list(ex.map(one, jobs))
    # collect
    got = {}
    for r in res:
        if r["rc"] or not r["out"]:
            continue
        for row in csv.DictReader(open(r["out"], newline="")):
            p = json.loads(row["program"])
            pid = row["id"]
            try:
                replay((json.loads(rows[pid]["starting_values"]), json.loads(rows[pid]["targets"]),
                        int(rows[pid]["value_limit"]), int(rows[pid]["registers"])), p)
            except Exception:
                continue
            if len(p) < len(got.get((pid, r["arm"]), base[pid])):
                got[(pid, r["arm"])] = p
    table = []
    tot = {n: 0 for n, _, _ in ARMS}
    tot["A240best"] = 0
    for d in fz["dev"]:
        pid, L = d["id"], d["L"]
        rec = dict(id=pid, L=L)
        best240 = L
        for n, _, _ in ARMS:
            l = len(got.get((pid, n), base[pid]))
            rec[n] = l
            tot[n] += L - l
            if n.startswith("A240"):
                best240 = min(best240, l)
        rec["A240best"] = best240
        tot["A240best"] += L - best240
        table.append(rec)
    g1 = tot["A240best"] >= 2 * tot["A10"] and tot["A240best"] >= 6
    summary = dict(input_score=fz["input_score"], dev_score=sum(d["L"] for d in fz["dev"]),
                   saved=tot, per_puzzle=dict((k, round(v / len(table), 3)) for k, v in tot.items()),
                   gate_G1_pass=bool(g1), jobs=len(jobs), job_failures=[r for r in res if r["rc"] or not r["out"]],
                   wall_seconds=round(time.time() - t0, 1), table=table)
    (HERE / "summary.json").write_text(json.dumps(summary, indent=2) + "\n")
    with open(HERE / "table.csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(table[0]))
        w.writeheader()
        w.writerows(table)
    print(json.dumps({k: v for k, v in summary.items() if k != "table"}, indent=2))


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--freeze", action="store_true")
    ap.add_argument("--run", action="store_true")
    a = ap.parse_args()
    if a.freeze:
        freeze()
    if a.run:
        run()
