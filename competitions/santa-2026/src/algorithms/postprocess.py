"""Refine fresh V13 programs using the frozen R09 short-greedy allocation."""

import hashlib

from .common import replay, unpack
from .cone_milp import search_fixed_order
from .cone_search import greedy, search_gain, search_two_level
from .structural_search import search_structural

FAMILIES = frozenset(("independent", "shared", "multiplicative", "mixed", "tiny"))
GREEDY_SEED = 140606
GREEDY_SECONDS = .07
GAIN_SECONDS = .16
RECURSIVE_SECONDS = .45
MILP_SECONDS = .12


def seed_for(identifier):
    suffix = identifier.rsplit("_", 1)[-1]
    if suffix.isascii() and suffix.isdecimal() and len(suffix) <= 10:
        return GREEDY_SEED + int(suffix)
    return GREEDY_SEED + int.from_bytes(hashlib.sha256(identifier.encode()).digest()[:8], "big")


def refine(row, base, family):
    """Retain the baseline and strictly shorter legal programs in stage order."""
    if family not in FAMILIES:
        raise ValueError("V14 requires a valid puzzle family")
    q = unpack(row)
    lower_bound = len(set(q[1]) - set(q[0]))
    scores = {"v13": replay(row, base)}
    programs = {"v13": base}
    best = base

    def retain(name, program):
        nonlocal best
        steps = replay(row, program)
        if steps > len(best):
            raise ValueError(f"R09 stage {name} returned a longer program")
        if steps < len(best):
            best = program
            programs[name] = program
            scores[name] = steps

    if family == "independent" and len(best) > lower_bound:
        retain("greedy", greedy(q, best, GREEDY_SECONDS, seed_for(row["id"])))
    for name, optimizer, budget in (
        ("gain", search_gain, GAIN_SECONDS),
        ("recursive", search_two_level, RECURSIVE_SECONDS),
        ("fixed_milp", search_fixed_order, MILP_SECONDS),
    ):
        if len(best) == lower_bound:
            break
        candidate, _, _ = optimizer(q, best, budget)
        retain(name, candidate)
    return {"id": row["id"], "programs": programs, "scores": scores}


def search_cone(row, family):
    initial = search_structural(row)
    winner = min(initial["scores"], key=initial["scores"].get)
    return refine(row, initial["programs"][winner], family)
