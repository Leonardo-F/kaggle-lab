"""Adaptive graph search, exact rational proposals, and two DAG repair passes."""

from dataclasses import dataclass
import resource
from statistics import mean
import time

from .common import replay, unpack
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


def _decode(row, text):
    lines = text.splitlines()
    if not lines:
        raise ValueError("missing graph header")
    graph = {int(v): (op, int(a), int(b)) for v, op, a, b in (line.split() for line in lines[1:])}
    if len(graph) != int(lines[0]) or len(graph) != len(lines) - 1:
        raise ValueError("invalid adaptive graph protocol")
    program, _ = compile_candidate(row, graph, local_search=True)
    replay(row, program)
    return Candidate(graph, program)


def search_adaptive(row):
    starts, targets, _, _ = unpack(row)
    missing = set(targets) - set(starts)
    results = {}
    if not missing:
        return dict(id=row["id"], programs={"covered": []}, scores={"covered": 0})
    # Frozen R25 routing threshold; only features of the current puzzle are used.
    mode = 5 if mean(value.bit_length() for value in missing) > 45.98645833333333 else 2

    def phase(label, name, budget, **kwargs):
        best = None
        records = run_kernel(row, name, budget, **kwargs)
        for text in records:
            try:
                candidate = _decode(row, text)
            except (ValueError, KeyError, RecursionError):
                continue
            if best is None or candidate.score < best.score:
                best = candidate
        if best is not None:
            results[label] = best
        return best

    initial = phase("initial_graph", "bloom", 60, mode=mode)
    if initial is None:
        return dict(id=row["id"], programs={}, scores={})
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

    return dict(id=row["id"], programs={key: value.program for key, value in results.items()},
                scores={key: value.score for key, value in results.items()})
