#!/usr/bin/env python3
"""Measure per-puzzle CPU of arm A (production V19) and arm B (compile-choice V19)."""
from __future__ import annotations

import csv
import json
import resource
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(HERE))

from algorithms.staged_v19 import search_v19 as v19_search  # noqa: E402
import chain  # noqa: E402


def cpu():
    r = resource.getrusage(resource.RUSAGE_CHILDREN)
    return r.ru_utime + r.ru_stime


def main():
    ids = sys.argv[1:] or []
    rows = {r["id"]: r for r in csv.DictReader(open(ROOT / "data/puzzles.csv", newline=""))}
    out = []
    for pid in ids:
        row = rows[pid]
        for arm in ("A", "B"):
            c0, p0 = cpu(), time.process_time()
            if arm == "A":
                r = v19_search(row)
                n = len(r["programs"]["staged"])
            else:
                n = len(chain.search_v19_compilechoice(row))
            out.append(dict(id=pid, arm=arm, steps=n,
                            cpu_seconds=round(cpu() - c0 + time.process_time() - p0, 3)))
            print(out[-1], flush=True)
    (HERE / "cpu-measure.json").write_text(json.dumps(out, indent=2) + "\n")


if __name__ == "__main__":
    main()
