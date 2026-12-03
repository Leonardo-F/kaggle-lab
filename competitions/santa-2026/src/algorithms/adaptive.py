"""Adaptive graph search, exact rational proposals, and two DAG repair passes."""

from dataclasses import dataclass
import resource
from statistics import mean
import time

from .common import replay, unpack
from .construct import parse_graph
from .construction_budget import run_kernel
from .repair import repair_prefix, shared_prefix
from .schedule import compile_candidate


@dataclass
class Candidate:
    graph: dict
    program: list

    @property
    def score(self):
        return len(self.program)


def _cpu():
    usage = resource.getrusage(resource.RUSAGE_CHILDREN)
    return time.process_time() + usage.ru_utime + usage.ru_stime


def compile_adaptive_graph(row, graph):
    program, _ = compile_candidate(row, graph, local_search=True)
    replay(row, program)
    return Candidate(graph, program)


def best_native_candidate(row, name, budget, **kwargs):
    """Keep the shortest legal program across the kernel's recovered DAGs."""
    best = None
    for snapshot in run_kernel(row, name, budget, **kwargs):
        try:
            candidate = compile_adaptive_graph(row, parse_graph(snapshot))
        except (ValueError, KeyError, RecursionError):
            continue
        if best is None or candidate.score < best.score:
            best = candidate
    return best


def adaptive_candidates(row):
    starts, targets, _, _ = unpack(row)
    missing = set(targets) - set(starts)
    results = {}
    if not missing:
        return {"covered": Candidate({}, [])}
    # Frozen R25 routing threshold; only features of the current puzzle are used.
    mode = 5 if mean(value.bit_length() for value in missing) > 45.98645833333333 else 2

    def phase(label, name, budget, **kwargs):
        best = best_native_candidate(row, name, budget, **kwargs)
        if best is not None:
            results[label] = best
        return best

    initial = phase("initial_graph", "bloom", 60, mode=mode)
    if initial is None:
        return {}
    phase("initial_synth", "snapshot_synthesis", 12, graphs=[initial.graph])
    phase("factor", "factor", 1.6)
    if max(targets).bit_length() >= 50:
        rational = phase("rational", "rational", 6, mode=mode)
        if rational is not None:
            union = phase("union", "hyper", 1, graphs=[initial.graph, rational.graph])
            if union is not None:
                phase("union_synth", "snapshot_synthesis", 1.8, graphs=[union.graph])

    previous = set()
    repairs = ((repair_prefix, .175, 89123, 7 - mode), (shared_prefix, .22, 121127, mode))
    for index, (select_prefix, fraction, seed, repair_mode) in enumerate(repairs):
        started = _cpu()
        best = min(results.values(), key=lambda candidate: candidate.score)
        prefix, removed, _ = select_prefix(row, best.graph, best.program, fraction, previous)
        previous.update(removed)
        candidate = phase(f"repair{index}_graph", "bloom", 2.3 - (_cpu() - started),
                          prefix=prefix, mode=repair_mode, seed=seed)
        if candidate is not None:
            phase(f"repair{index}_synth", "snapshot_synthesis", 2.3 - (_cpu() - started),
                  graphs=[candidate.graph])

    return results


def search_adaptive(row):
    candidates = adaptive_candidates(row)
    return dict(id=row["id"], programs={key: value.program for key, value in candidates.items()},
                scores={key: value.score for key, value in candidates.items()})
