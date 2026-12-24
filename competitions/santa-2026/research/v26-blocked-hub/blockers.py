#!/usr/bin/env python3
"""Count external references that block old-node deletion before the v26 A/B.

For the frozen dev cohort only, for both input graphs H (131393 candidate) and
O (V19 137031 from-scratch):
  * out-degree blocker counts in H: values with >=2 consumers and the sum of
    extra references (deg-1) that keep a value alive after one consumer changes;
  * for every shared value v whose donor recipe differs, do the direct graft
    (O[v] plus recursively its missing O ancestors), test whole-graph
    reachability, and count retained old ancestors plus their external direct
    consumers (a consumer in the post-graft graph outside H's old ancestor
    closure of v).
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import importlib.util
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT / "src"))
from algorithms import cone_graph as cg  # noqa: E402
from algorithms.common import unpack  # noqa: E402


def load_module(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


hub = load_module("v26_hub_blockers", HERE / "hub.py")


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--phase", choices=("dev", "check"), default="dev")
    ap.add_argument("--out", default=None)
    args = ap.parse_args()
    freeze = json.loads((HERE / "freeze.json").read_text())
    ids = freeze[args.phase]
    rows = {r["id"]: r for r in csv.DictReader(open(ROOT / "data/puzzles.csv", newline=""))}
    H = {r["id"]: json.loads(r["program"]) for r in csv.DictReader(open(ROOT / freeze["baseline"]["path"], newline=""))}
    O = {r["id"]: json.loads(r["program"]) for r in csv.DictReader(open(ROOT / freeze["donor"]["path"], newline=""))}
    detail = {}
    for i in ids:
        q = unpack(rows[i])
        g, _ = hub.prepare(q, H[i])
        o, _ = cg.graph(q, O[i])
        detail[i] = hub.blocker_stats(q, g, o)
    keys = ("values", "consumers_multi", "blocked_extra_refs", "max_consumers",
            "graft_candidates", "graft_cycles", "graft_smaller", "graft_net_positive",
            "graft_blocked_nodes", "graft_external_refs")
    summary = {k: sum(d[k] for d in detail.values()) for k in keys}
    out = {"phase": args.phase, "ids": ids, "summary": summary, "puzzles": detail,
           "definitions": {
               "blocked_extra_refs": "sum_v max(0, outdegree_H(v)-1): extra direct references keeping v alive after one consumer is rewritten",
               "graft": "v in H and v in O with different recipes: replace H[v] by O[v], recursively add missing O ancestors",
               "graft_cycles": "graft whose whole-graph reachable result has a cycle or missing value",
               "graft_blocked_nodes": "old H ancestors of graft target v (excluding v) that the grafted graph still needs",
               "graft_external_refs": "direct consumers in the grafted graph of those retained ancestors outside H's ancestor closure of v",
           }}
    path = Path(args.out) if args.out else ROOT / "experiments" / "v26-blocked-hub" / args.phase / "blockers.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(out, indent=2) + "\n")
    print(json.dumps(", ".join(f"{k}={summary[k]}" for k in keys)))
    print(json.dumps(out["definitions"], indent=2))
    print("wrote", path)


if __name__ == "__main__":
    main()
