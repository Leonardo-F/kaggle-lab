#!/usr/bin/env python3
"""v25 / cone-surgery: analyse exclusive cones of the baseline value graph.

Definitions (all relative to the *first-definition* value graph of one baseline
program, `cone_graph.graph(q, program)`):

  anc(t)      = values v (non-start or start) that t depends on (transitively)
  desc(v)     = set of targets t with v in anc(t)        (v is an ancestor of t)
  C(T)        = { v in S : desc(v) subseteq T }          the "exclusive cone" of T

Removing C(T) leaves a closed value set that still covers every target outside
T (if v not in C(T) then some target outside T uses v, so every ancestor of v is
also outside C(T)).  This script only *reports* cone sizes and one-step
recoverability; it never modifies a program.

Usage (from competitions/santa-2026/):
    python research/v25-cone-surgery/analyze_cones.py \
      --ids scored_0729,scored_0610,scored_0771,scored_0218,scored_0269 \
      --out experiments/v25-cone-surgery/cone-survey.json
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import sys
from collections import defaultdict
from itertools import combinations
from pathlib import Path

HERE = Path(__file__).resolve()
ROOT = next(p for p in HERE.parents if (p / "src" / "algorithms" / "cone_graph.py").exists())
sys.path.insert(0, str(ROOT / "src"))

from algorithms import cone_graph as cg  # noqa: E402

DEFAULT_PUZZLES = "data/puzzles.csv"
DEFAULT_BASELINE = "experiments/v23-next/merged-v23-best-131410.csv"


def sha256_path(path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def load_rows(path):
    with open(path, newline="") as f:
        return {r["id"]: r for r in csv.DictReader(f)}


def load_programs(path):
    with open(path, newline="") as f:
        return {r["id"]: json.loads(r["program"]) for r in csv.DictReader(f)}


def pair_results(a: int, b: int, L: int):
    """All one-op results of the unordered pair (a<=b), with operand order."""
    if a + b <= L:
        yield a + b, "+", a, b
    if a * b <= L:
        yield a * b, "*", a, b
    if b > a:
        yield b - a, "-", b, a
    if a and b % a == 0:
        yield b // a, "/", b, a


def enumerate_derivations(U, want, L):
    """All derivations v=op(a,b) with a<=b in U and v in `want`.

    Returns dict v -> list of (op,a,b), operand order canonicalised so that the
    pair is (a<=b) for +,* and (b,a) for - and /.
    """
    U = sorted(U)
    out = defaultdict(list)
    for i, a in enumerate(U):
        for b in U[i:]:
            for v, op, x, y in pair_results(a, b, L):
                if v in want and v != x and v != y:
                    out[v].append((op, x, y))
    return out


def desc_targets(g, targets):
    """v -> frozenset of targets that depend on v (all v in g)."""
    desc = defaultdict(set)
    for t in targets:
        seen = set()
        stack = [t]
        while stack:
            v = stack.pop()
            if v in seen:
                continue
            seen.add(v)
            if v in g:
                for u in g[v][1:]:
                    if u not in seen:
                        stack.append(u)
        for v in seen:
            if v in g:
                desc[v].add(t)
    return {v: frozenset(s) for v, s in desc.items()}


def analysis_for(row, program):
    starts = json.loads(row["starting_values"])
    targets = json.loads(row["targets"])
    L = int(row["value_limit"])
    R = int(row["registers"])
    q = (starts, targets, L, R)
    g, order = cg.graph(q, program)
    S = set(g)
    tset = set(targets)
    # sanity / structure stats
    reach = cg.reachable(q, g)
    dead = sorted(S - set(reach or []))
    # duplicate value definitions?
    vals = []
    regs = list(starts) + [None] * (R - len(starts))
    for op, a, b, d in program:
        x, y = regs[a], regs[b]
        z = {
            "+": lambda: x + y,
            "-": lambda: x - y,
            "*": lambda: x * y,
            "/": lambda: x // y,
        }[op]()
        vals.append(z)
        regs[d] = z
    dup = len(vals) - len(set(vals))
    desc = desc_targets(g, tset)
    # targets that are not nodes of g (e.g. start values) are excluded from T
    target_nodes = sorted(tset & S)
    target_desc = {t: desc.get(t, frozenset()) for t in target_nodes}

    # group values by their exact desc target set (only keys of size <= 3 can
    # contribute to cones of T with |T| <= 3)
    groups = defaultdict(int)
    for v in S:
        k = desc.get(v, frozenset())
        if len(k) <= 3:
            groups[k] += 1
    group_list = sorted(((tuple(sorted(k)), c) for k, c in groups.items()), key=lambda x: (-x[1], x[0]))
    desc_size_hist = defaultdict(int)
    for v in S:
        desc_size_hist[len(desc.get(v, ()))] += 1

    # all one-step derivations from the full available set U_full=S+starts for
    # values we might care about (targets and later intermediates): only
    # targets here, so the table is cheap to build once.
    deriv_targets = enumerate_derivations(S | set(starts), tset - set(starts), L)

    # candidate T enumeration: score = |C(T)|; tie-break by (number of targets
    # in T that are directly re-derivable from U0 = starts + S \ C(T)).
    def cone_size(T):
        T = set(T)
        tot = 0
        for K, c in groups.items():
            if K <= T:
                tot += c
        return tot

    cand = []
    for r in (1, 2, 3):
        for T in combinations(target_nodes, r):
            c = cone_size(T)
            if c > 0:
                cand.append((c, T))
    cand.sort(key=lambda x: (-x[0], x[1]))

    # direct recoverability for the top candidates: t in T is derivable in one
    # step from U0 = starts + (S \ C(T)) iff some derivation of t avoids C(T).
    # (Need U0 = starts + S \ C(T); derivations with a start operand are always
    # fine, with non-start operands must not be in C(T).)
    def direct_recoverable(T):
        T = set(T)
        C = {v for v in S if desc.get(v, frozenset()) <= T}
        U0 = (S - C) | set(starts)
        ok = []
        for t in T:
            ok.append(bool(any(a in U0 and b in U0 for _op, a, b in deriv_targets.get(t, []))))
        # any new value derivable from U0 (one step) that is a target in T is
        # covered by the same check; also count candidate fresh intermediates.
        return sum(ok), ok, C

    top = []
    for c, T in cand[:80]:
        dr, okmask, C = direct_recoverable(T)
        top.append({
            "T": list(T),
            "cone_size": c,
            "cone_values": sorted(C),
            "direct_recoverable": dr,
            "direct_ok": okmask,
            "targets_rebuilt_by_reuse": dr,
        })
    top.sort(key=lambda x: (-x["cone_size"], -x["direct_recoverable"], x["T"]))

    return {
        "id": row["id"],
        "n_targets": len(targets),
        "n_target_nodes": len(target_nodes),
        "n_values": len(S),
        "program_len": len(program),
        "duplicate_defs": dup,
        "dead_values": dead[:20],
        "n_dead": len(dead),
        "desc_size_hist": {str(k): v for k, v in sorted(desc_size_hist.items())},
        "group_list_top": [{"key": list(k), "count": c} for k, c in group_list[:30]],
        "n_groups": len(group_list),
        "n_candidates": len(cand),
        "max_cone_size": cand[0][0] if cand else 0,
        "top_candidates": top,
        "L": L,
    }


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--puzzles", default=DEFAULT_PUZZLES)
    ap.add_argument("--baseline", default=DEFAULT_BASELINE)
    ap.add_argument("--ids", default="scored_0729,scored_0610,scored_0771,scored_0218,scored_0269")
    ap.add_argument("--ids-file", default=None)
    ap.add_argument("--out", default="experiments/v25-cone-surgery/cone-survey.json")
    args = ap.parse_args()

    puzzles = load_rows(args.puzzles)
    programs = load_programs(args.baseline)
    ids = (
        [x.strip() for x in Path(args.ids_file).read_text().split() if x.strip()]
        if args.ids_file
        else [x.strip() for x in args.ids.split(",") if x.strip()]
    )
    report = {
        "inputs": {
            "puzzles": args.puzzles,
            "puzzles_sha256": sha256_path(args.puzzles),
            "baseline": args.baseline,
            "baseline_sha256": sha256_path(args.baseline),
        },
        "puzzles": {},
    }
    for pid in ids:
        e = analysis_for(puzzles[pid], programs[pid])
        report["puzzles"][pid] = e
        tc = e["top_candidates"][0] if e["top_candidates"] else None
        print(
            f"{pid}: |S|={e['n_values']} targets={e['n_targets']} (nodes {e['n_target_nodes']}) "
            f"dead={e['n_dead']} dup={e['duplicate_defs']} maxCone={e['max_cone_size']} "
            f"bestT={tc['T'] if tc else None} direct={tc['direct_recoverable'] if tc else '-'}",
            flush=True,
        )
    Path(args.out).parent.mkdir(parents=True, exist_ok=True)
    Path(args.out).write_text(json.dumps(report, indent=2) + "\n")
    print("wrote", args.out)


if __name__ == "__main__":
    raise SystemExit(main())
