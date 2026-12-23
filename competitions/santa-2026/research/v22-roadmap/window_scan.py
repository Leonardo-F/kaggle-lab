#!/usr/bin/env python3
"""Scan dev puzzles' local windows with existing native tools (design probe)."""
from __future__ import annotations

import concurrent.futures
import csv
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "research/v22-roadmap"))
sys.path.insert(0, str(ROOT / "src"))

from window_rewrite import (load_rows, parse_programs, q_of, windows_for,  # noqa: E402
                            schedule, value_graph, replay)
from algorithms.staged_v19 import _invoke  # noqa: E402

TOOLS = [("refine", 84974, ("8", "16", "1", "0", "0.69", "31", "48"), False),
         ("walk", 334598, ("1260", "1700", "1", "6", "10", "8500", "129"), True),
         ("split", 871730, ("2", "10", "23", "0"), True),
         ("cascade", 41118, ("720", "155", "8", "3", "1", "10", "8000", "115"), True)]


def scan_one(args):
    pid, row, p = args
    q = q_of(row)
    g, order, wins = windows_for(p, q, (8, 6, 4))
    hits = []
    t0 = time.time()
    tests = 0
    for i, w in enumerate(wins):
        qmini = (sorted(w["B"]), sorted(w["O"]), q[2], min(48, q[3]))
        gw = {v: g[v] for v in w["W"]}
        orderw = {v: j for j, v in enumerate(sorted(w["W"], key=lambda x: (order[x], x)))}
        mp = schedule(qmini, gw, orderw)
        if mp is None:
            continue
        rowm = dict(id="mini", starting_values=json.dumps(list(qmini[0])),
                    targets=json.dumps(list(qmini[1])), value_limit=str(qmini[2]),
                    registers=str(qmini[3]))
        for tool, seed, params, reads in TOOLS:
            tests += 1
            try:
                r = _invoke(rowm, tool, seed, params, mp if reads else None, reads)
            except Exception:
                continue
            if r is not None and len(r) < len(mp):
                hits.append(dict(i=i, tool=tool, seed=seed, old=len(mp), new=len(r),
                                 W=len(w["W"]), O=len(w["O"]), B=len(w["B"])))
    return pid, len(wins), tests, hits, round(time.time() - t0, 1)


def main():
    rows = load_rows(str(ROOT / "data/puzzles.csv"))
    progs = parse_programs(str(ROOT / "experiments/merged-best-131535.csv"))
    cohort = json.loads((ROOT / "research/v22-roadmap/cohorts.json").read_text())
    ids = cohort["dev"]
    with concurrent.futures.ProcessPoolExecutor(max_workers=8) as ex:
        for pid, nw, nt, hits, secs in ex.map(
                scan_one, [(i, rows[i], progs[i]) for i in ids]):
            print(pid, "windows", nw, "tests", nt, "hits", len(hits), f"{secs}s", flush=True)
            for h in hits:
                print("  HIT", h)
    print("done")


if __name__ == "__main__":
    main()
