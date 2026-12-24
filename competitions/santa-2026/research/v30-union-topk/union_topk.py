#!/usr/bin/env python3
"""v30 union-topK: widen the union-exact universe with several archived value sets.

v24 union-exact used one archived value set per puzzle (the closest Jaccard
variant).  Here we start from the baseline value set S, order archived value
sets by Jaccard similarity to S, and add them while the union stays <= 300
values.  The resulting universe U is fed to v24's exact minimum-closed-value-set
MILP (all derivations among U; strict_bound = |S|-1).

This is not a new-value search: every value is an already produced archived
value, and all derivations inside U are allowed.
"""
from __future__ import annotations

import json
from collections import defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]

_p = ROOT / "research" / "v24-union-exact" / "union_exact.py"
import importlib.util

_spec = importlib.util.spec_from_file_location("v24_union_exact", _p)
ue = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(ue)

MAX_UNION = 300
VARIANTS_PATH = ROOT / "experiments" / "v23-next" / "variants" / "variants.jsonl"


def load_valuesets(path=VARIANTS_PATH):
    d = defaultdict(list)
    for line in open(path):
        r = json.loads(line)
        d[r["id"]].append(set(r["values"]))
    return d


def choose(S, variants, starts, targets, max_union=MAX_UNION):
    """Order variants by Jaccard to S; add while union stays <= max_union."""
    U = set(S) | set(starts) | set(targets)
    jac = [len(v & S) / len(v | S) if (v | S) else 0.0 for v in variants]
    order = sorted(range(len(variants)), key=lambda k: (-jac[k], k))
    chosen = []
    for k in order:
        nxt = U | variants[k]
        if len(nxt) <= max_union:
            U = nxt
            chosen.append(k)
        # continue trying later (smaller) variants even if one is too big
    return U, chosen, [jac[k] for k in chosen]


def solve(row, S, U, time_limit):
    return ue.solve_stage(row, S, U, time_limit, "union",
                          strict_bound=len(S) - 1,
                          extra={"universe_kind": "v30 top-K union <= %d" % MAX_UNION})


def choose_single(S, variants, starts, targets):
    """The old v24 control: only the closest-Jaccard single archived value set."""
    if not variants:
        return set(S) | set(starts) | set(targets), None
    jac = [len(v & S) / len(v | S) if (v | S) else 0.0 for v in variants]
    k = max(range(len(variants)), key=lambda i: (jac[i], -i))
    return set(S) | set(starts) | set(targets) | variants[k], k
