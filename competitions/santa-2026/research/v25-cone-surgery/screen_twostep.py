#!/usr/bin/env python3
"""v25 / cone-surgery: 2-step rebuild screen for exclusive cones.

For a candidate T (1-3 targets):

  C  = { v in S : desc(v) subseteq T }              exclusive cone of T
  U0 = starts union (S \\ C)                        closed, covers targets outside T
  R1 = one-op results of U0 pairs, not in U0        layer-1 "new value" candidates

A target t of T that is removed (t in C) is re-added as a new value; therefore a
rebuild with intermediate set N costs |T_removed union N| new values and is a
strict improvement iff  |T_removed union N| < |C|.

The 2-step screen only allows each removed target's *last* derivation to use
operands from U0 union N where N is a set of layer-1 values R1 (or another
removed target).  Options:

  - t derivable from U0 alone:                option {} (cost 1: t itself)
  - t = op(u, w), u in U0, w in R1:           option {w}
  - t = op(w1, w2), w1,w2 in R1:              option {w1,w2} (or {w} if w1=w2)

We enumerate the options and find the minimum union over the (<=3) removed
targets by DFS.  A strict saving hit is then materialised as a real value
graph, scheduled with `cone_graph.schedule` (both orders) and replayed.

Usage (from competitions/santa-2026/):
    python research/v25-cone-surgery/screen_twostep.py \
      --ids scored_0729,scored_0610,scored_0771,scored_0218,scored_0269 \
      --stage singles --out experiments/v25-cone-surgery/twostep-singles.json
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import sys
import time
from collections import defaultdict
from itertools import combinations
from pathlib import Path

HERE = Path(__file__).resolve()
ROOT = next(p for p in HERE.parents if (p / "src" / "algorithms" / "cone_graph.py").exists())
sys.path.insert(0, str(ROOT / "src"))

from algorithms import cone_graph as cg  # noqa: E402

DEFAULT_PUZZLES = "data/puzzles.csv"
DEFAULT_BASELINE = "experiments/v23-next/merged-v23-best-131410.csv"


# --------------------------------------------------------------------------- #
# basic data helpers
# --------------------------------------------------------------------------- #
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


def desc_targets(g, targets):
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


def layer1(U0, L):
    """Return (deriv, R1): deriv[v] = list of (op,a,b) with a,b in U0, v not in U0."""
    U = sorted(U0)
    deriv = defaultdict(list)
    for i, a in enumerate(U):
        for b in U[i:]:
            for v, op, x, y in pair_results(a, b, L):
                if v not in U0:
                    deriv[v].append((op, x, y))
    return deriv, set(deriv)


# --------------------------------------------------------------------------- #
# inverse-op candidate helpers
# --------------------------------------------------------------------------- #
def inverse_candidates(t, u, L):
    """All w such that t = op(u, w) or t = op(w, u) for some op (u fixed, w new)."""
    out = set()
    # t = u + w  or  w + u
    if 0 < t - u:
        out.add(t - u)
    # t = u - w  -> w = u - t
    if 0 < u - t:
        out.add(u - t)
    # t = w - u  -> w = t + u
    if t + u <= L:
        out.add(t + u)
    # t = u * w
    if u and t % u == 0:
        out.add(t // u)
    # t = u / w  -> w = u / t
    if t and u % t == 0:
        out.add(u // t)
    # t = w / u  -> w = t * u
    if t * u <= L:
        out.add(t * u)
    out.discard(0)
    return out


def options_for_target(t, U0, deriv0, R1, removed, L):
    """Return option set: frozenset of new intermediates needed for t's last step.

    Every option contains only values from R1 union removed (nothing else).
    `deriv0` maps value -> derivations using U0 operands only.
    """
    opts = set()
    if t in U0:
        return {frozenset()}
    if t in deriv0:
        opts.add(frozenset())
    # one operand in U0, the other in R1 (or in removed)
    pool = set(R1) | set(removed)
    for u in U0:
        for w in inverse_candidates(t, u, L):
            if w in pool and w != t:
                opts.add(frozenset((w,)))
    # both operands in R1 (or removed)
    for w1 in pool:
        for w2 in inverse_candidates(t, w1, L):
            if w2 in pool and w2 != t and w1 != t:
                opts.add(frozenset((w1, w2)))
    return opts


def minimal_options(opts):
    """Drop options that are supersets of another option (subset-minimal)."""
    if not opts:
        return []
    if frozenset() in opts:
        return [frozenset()]
    singles = sorted((o for o in opts if len(o) == 1), key=lambda o: tuple(o))
    ss = set(singles)
    pairs = []
    seen = set()
    for o in opts:
        if len(o) != 2:
            continue
        a, b = tuple(o)
        if frozenset((a,)) in ss or frozenset((b,)) in ss:
            continue
        if o in seen:
            continue
        seen.add(o)
        pairs.append(o)
    out = [frozenset()] if frozenset() in opts else []
    out += singles + pairs
    return out


def _prepare(opts):
    return {
        "all": set(opts),
        "members": set().union(*opts) if opts else set(),
        "member_opt": {x: o for o in opts for x in o},
        "min_size": min(len(o) for o in opts) if opts else 0,
        "min_opt": min(opts, key=len) if opts else None,
    }


def _query(info, N):
    """Min extra values to add to N so that some option is contained; returns (extra, opt)."""
    allset = info["all"]
    if frozenset() in allset:
        return 0, frozenset()
    for x in N:
        o = frozenset((x,))
        if o in allset:
            return 0, o
    Nl = list(N)
    for i in range(len(Nl)):
        for j in range(i + 1, len(Nl)):
            o = frozenset((Nl[i], Nl[j]))
            if o in allset:
                return 0, o
    for x in N:
        if x in info["members"]:
            o = info["member_opt"][x]
            return len(o - N), o
    return info["min_size"], info["min_opt"]


def min_union(removed, opt_lists):
    """Minimum |removed union N| with one option from each opt_lists[i].

    Options have size <= 2, so the optimum is small; use pruned enumeration with
    an O(|N|^2) query for the last target.
    """
    R = frozenset(removed)
    lists = [minimal_options(o) for o in opt_lists]
    if any(len(l) == 0 for l in lists):
        return {"cost": None, "choice": None}
    order = sorted(range(len(lists)), key=lambda i: len(lists[i]))
    infos = [_prepare(lists[i]) for i in order]

    # greedy upper bound
    Ng = set(R)
    ch = [None] * len(lists)
    for pos, i in enumerate(order):
        extra, opt = _query(infos[pos], frozenset(Ng))
        Ng |= opt
        ch[i] = opt
    best = {"cost": len(Ng), "choice": list(ch)}

    if len(order) == 1:
        info = infos[0]
        for opt in lists[order[0]]:
            c = len(R | opt)
            if c < best["cost"]:
                best = {"cost": c, "choice": [opt]}
        return best

    def rec(level, N, chosen):
        if best["cost"] is not None and len(N) >= best["cost"]:
            return
        if level == len(order) - 1:
            extra, opt = _query(infos[level], N)
            c = len(N) + extra
            if c < best["cost"]:
                arr = [None] * len(removed)
                for i, o in chosen:
                    arr[i] = o
                arr[order[level]] = opt
                best["cost"] = c
                best["choice"] = arr
            return
        i = order[level]
        for opt in lists[i]:
            N2 = N | opt
            if best["cost"] is not None and len(N2) >= best["cost"]:
                continue
            chosen.append((i, opt))
            rec(level + 1, N2, chosen)
            chosen.pop()

    rec(0, R, [])
    return best


# --------------------------------------------------------------------------- #
# screen one candidate T
# --------------------------------------------------------------------------- #
def screen_T(q, program, g, desc, T):
    starts, targets, L, R = q
    S = set(g)
    T = list(T)
    Tset = set(T)
    C = {v for v in S if desc.get(v, frozenset()) <= Tset}
    U0 = (S - C) | set(starts)
    removed = [t for t in T if t in C]
    deriv0, R1 = layer1(U0, L)
    opt_lists = []
    for t in removed:
        opt_lists.append(options_for_target(t, U0, deriv0, R1, set(removed), L))
    best = min_union(removed, opt_lists)
    cost = best["cost"]
    return {
        "T": T,
        "cone_size": len(C),
        "removed_targets": removed,
        "n_U0": len(U0),
        "n_R1": len(R1),
        "two_step_cost": cost,
        "two_step_saving": (len(C) - cost) if cost is not None else None,
        "strict_hit": bool(cost is not None and cost < len(C)),
        "options_sizes": [len(o) for o in opt_lists],
        "choice": [sorted(o) for o in best["choice"]] if best["choice"] else None,
    }


def candidate_Ts(g, desc, targets, max_t=3, top_per_size=40):
    S = set(g)
    tnodes = sorted(set(targets) & S)
    by_size = defaultdict(list)
    for r in range(1, max_t + 1):
        for T in combinations(tnodes, r):
            Tset = set(T)
            c = sum(1 for v in S if desc.get(v, frozenset()) <= Tset)
            if c > 0:
                by_size[r].append((c, T))
    out = []
    for r in range(1, max_t + 1):
        arr = sorted(by_size[r], key=lambda x: (-x[0], x[1]))[:top_per_size]
        out.extend(T for _, T in arr)
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--puzzles", default=DEFAULT_PUZZLES)
    ap.add_argument("--baseline", default=DEFAULT_BASELINE)
    ap.add_argument("--ids", default="scored_0729,scored_0610,scored_0771,scored_0218,scored_0269")
    ap.add_argument("--ids-file", default=None)
    ap.add_argument("--stage", choices=("singles", "pairs", "triples", "all"), default="singles")
    ap.add_argument("--top-per-size", type=int, default=40)
    ap.add_argument("--out", default="experiments/v25-cone-surgery/twostep.json")
    args = ap.parse_args()

    puzzles = load_rows(args.puzzles)
    programs = load_programs(args.baseline)
    if args.ids_file:
        ids = [x.strip() for x in Path(args.ids_file).read_text().split() if x.strip()]
    else:
        ids = [x.strip() for x in args.ids.split(",") if x.strip()]
    sizes = {"singles": (1,), "pairs": (2,), "triples": (3,), "all": (1, 2, 3)}[args.stage]

    report = {
        "inputs": {
            "puzzles": args.puzzles,
            "puzzles_sha256": sha256_path(args.puzzles),
            "baseline": args.baseline,
            "baseline_sha256": sha256_path(args.baseline),
        },
        "config": {
            "ids": ids,
            "stage": args.stage,
            "sizes": sizes,
            "top_per_size": args.top_per_size,
        },
        "puzzles": {},
    }
    t0 = time.time()
    n_tested = 0
    hits = []
    for pid in ids:
        row = puzzles[pid]
        starts = json.loads(row["starting_values"])
        targets = json.loads(row["targets"])
        L = int(row["value_limit"])
        R = int(row["registers"])
        q = (starts, targets, L, R)
        program = programs[pid]
        g, order = cg.graph(q, program)
        desc = desc_targets(g, targets)
        Ts = candidate_Ts(g, desc, targets, max_t=max(sizes), top_per_size=args.top_per_size)
        Ts = [T for T in Ts if len(T) in sizes]
        # for pairs/triples only look at top_per_size of each size (candidate_Ts
        # already truncates each size); singles are all included.
        results = []
        for T in Ts:
            e = screen_T(q, program, g, desc, T)
            e["id"] = pid
            results.append(e)
            n_tested += 1
            if e["strict_hit"]:
                hits.append(e)
                print("STRICT HIT", pid, e["T"], "cone", e["cone_size"], "cost", e["two_step_cost"], flush=True)
        report["puzzles"][pid] = {
            "n_values": len(g),
            "n_candidates": len(results),
            "best": max((e["two_step_saving"] for e in results if e["two_step_saving"] is not None), default=None),
            "results": results,
        }
        print(
            f"{pid}: tested {len(results)} cones, strict_hits={sum(e['strict_hit'] for e in results)}, "
            f"elapsed={time.time() - t0:.1f}s",
            flush=True,
        )
    report["summary"] = {
        "puzzles_tested": len(ids),
        "cones_tested": n_tested,
        "strict_hits": len(hits),
        "hit_detail": [{k: e[k] for k in ("id", "T", "cone_size", "two_step_cost", "two_step_saving")} for e in hits],
        "elapsed_s": round(time.time() - t0, 2),
    }
    Path(args.out).parent.mkdir(parents=True, exist_ok=True)
    Path(args.out).write_text(json.dumps(report, indent=2) + "\n")
    print("summary:", json.dumps(report["summary"])[:1200])
    print("wrote", args.out)


if __name__ == "__main__":
    raise SystemExit(main())
