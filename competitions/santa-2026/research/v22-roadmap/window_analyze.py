#!/usr/bin/env python3
"""Probe the 131,535 baseline for local-window rewrite candidates."""
import csv, json, sys, collections
from pathlib import Path
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))
from algorithms.cone_graph import graph as value_graph, schedule
from algorithms.common import replay

def load_programs(path):
    out = {}
    for row in csv.DictReader(open(path, newline="")):
        out[row["id"]] = json.loads(row["program"])
    return out

def main():
    puzzles = {r["id"]: r for r in csv.DictReader(open(ROOT/"data/puzzles.csv", newline=""))}
    progs = load_programs(ROOT/"experiments/merged-best-131535.csv")
    stats = collections.Counter()
    examples = []
    for pid, p in progs.items():
        q = (json.loads(puzzles[pid]["starting_values"]), json.loads(puzzles[pid]["targets"]),
             int(puzzles[pid]["value_limit"]), int(puzzles[pid]["registers"]))
        g, order = value_graph(q, p)
        targets = set(q[1])
        consumers = collections.Counter()
        for v,(op,a,b) in g.items():
            consumers[a] += 1; consumers[b] += 1
        # per target cone size (number of ancestors, excluding starts)
        by_order = sorted(g, key=lambda v: order[v])
        target_nodes = [v for v in by_order if v in targets]
        # adjacent targets in program order: count nodes with order between
        for i in range(len(target_nodes)-1):
            a, b = target_nodes[i], target_nodes[i+1]
            gap = order[b] - order[a]
            stats["gaps"] += 1
            if gap <= 20: stats["gap<=20"] += 1
            if gap <= 8: stats["gap<=8"] += 1
        # window: last 8 node-orders ending at each target node
        for t in target_nodes:
            hi = order[t]
            W = {v for v in by_order if hi-7 <= order[v] <= hi}
            O = {v for v in W if v in targets}
            # consumers outside W
            out = set()
            for v in W:
                if v in targets: out.add(v)
            for v,(op,a,b) in g.items():
                if v not in W and (a in W or b in W): out.add(a if a in W else b)
            B = set()
            for v in W:
                op,a,b = g[v]
                for x in (a,b):
                    if x not in W: B.add(x)
            stats["windows"] += 1
            if len(out) <= 4: stats["out<=4"] += 1
            if len(W) >= len(out)+1 and len(B) <= 48: stats["useful"] += 1
            if len(W) >= len(out)+1 and len(B) <= 48 and len(examples) < 20:
                examples.append((pid, len(W), len(out), len(B), hi, len(g)))
    print(stats)
    for e in examples: print(e)

if __name__ == "__main__":
    main()
