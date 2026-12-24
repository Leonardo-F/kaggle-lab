#!/usr/bin/env python3
"""v29 two-new-value: allow a neutral first new value, then a second new value.

The single-new-value blocked-hub search (v26) produced no strict win on its
dev cohort.  It did produce 349 acyclic *equal-size* frontier graphs over 24
puzzles (349 unique value graphs among 1.19M candidates).  This prototype
keeps those equal-size states and re-runs the same one-new-value search from
each of them.  Both new values are counted by the graph size; the first
stage's equal-length graph is not a saving, and the second stage must produce
a strictly shorter closed graph, pass the stock scheduler and replay.

Only the v26 `hub.py` primitives are imported.  All first-stage enumeration,
equal-sized frontier bookkeeping, second-stage enumeration, scheduling and
in-process replay are inside the caller's process_time deadline.
"""
from __future__ import annotations

import importlib.util
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]

_spec = importlib.util.spec_from_file_location("v26_hub_for_v29", ROOT / "research" / "v26-blocked-hub" / "hub.py")
hub = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(hub)

from algorithms import cone_graph as cg  # noqa: E402


class Capture(hub.Search):
    """v26 search plus a record of acyclic equal-size frontier graphs."""

    def __init__(self, *a, **kw):
        super().__init__(*a, **kw)
        self.frontier = {}  # sorted value-recipe tuple -> (gg, topo, h, kind)

    def consider(self, gg, change, h, kind):
        if self.stop:
            return False
        topo = cg.reachable(self.q, gg)
        if topo is not None and len(topo) == self.n:
            self.evaluated += 1
            key = tuple(sorted((v, gg[v]) for v in topo))
            if key not in self.frontier:
                self.frontier[key] = (dict(gg), list(topo), h, kind)
            return False
        if topo is not None and len(topo) < self.n:
            # reuse the base acceptance path (counts one evaluation itself)
            return hub.Search.consider(self, gg, change, h, kind)
        self.evaluated += 1
        return False


def new_values_not_in(q, graph, donor_graph, baseline_graph):
    """Values present in graph but in neither baseline H nor donor O value sets."""
    union = set(baseline_graph) | set(donor_graph) | set(q[0])
    return sorted(set(graph) - union)


def two_value_search(q, program, donor_program, budget_seconds=20.0):
    """Return the single-new control and the two-new full result for one puzzle."""
    t0 = time.process_time()
    deadline = t0 + budget_seconds
    base_graph, _ = hub.prepare(q, program)
    donor_graph = cg.graph(q, donor_program)[0]
    union = set(base_graph) | set(donor_graph) | set(q[0])

    cap = Capture(q, program, donor_program, True, deadline)
    cap.run()
    first_cpu = time.process_time() - t0
    first_best = cap.best
    first_len = len(first_best)
    control = {
        "length": first_len,
        "saved_vs_baseline": cap.n - first_len,
        "evaluated": cap.evaluated,
        "size_wins": cap.size_wins,
        "schedule_fails": cap.schedule_fails,
        "replay_fails": cap.replay_fails,
        "accepted": len(cap.rewrites),
        "frontier_states": len(cap.frontier),
        "cpu_seconds": round(first_cpu, 6),
        "rewrites": cap.rewrites,
        "best_program": first_best,
    }

    states = list(cap.frontier.values())
    tested = scheduled = 0
    second_eval = 0
    second_wins = 0
    win_detail = []
    best = first_best
    # Deterministic order: by smallest frontier value key (sorted by h).
    states.sort(key=lambda s: (s[2] is None, s[2] if s[2] is not None else -1, tuple(sorted(s[0].items()))))
    for si, (gg, topo, h, kind) in enumerate(states):
        now = time.process_time()
        if now >= deadline:
            break
        prog = hub.make_program(q, gg, cap.order, topo)
        if prog is None or len(prog) != cap.n:
            continue
        scheduled += 1
        left = len(states) - si
        remaining = deadline - now
        slice_s = min(remaining, max(0.05, remaining / left))
        st = hub.Search(q, prog, donor_program, True, now + slice_s)
        out = st.run()
        tested += 1
        second_eval += out["evaluated"]
        if out["new_length"] < len(prog):
            second_wins += 1
            win_detail.append({
                "frontier_index": si, "frontier_h": h, "frontier_kind": kind,
                "first_length": len(prog), "second_length": out["new_length"],
                "second_evaluated": out["evaluated"], "second_cpu": out["cpu_seconds"],
                "rewrites": out["rewrites"],
            })
            if len(out["best"]) < len(best):
                best = out["best"]
    total_cpu = time.process_time() - t0
    final_graph = cg.graph(q, best)[0]
    nv = new_values_not_in(q, final_graph, donor_graph, base_graph)
    full = {
        "length": len(best),
        "saved_vs_baseline": cap.n - len(best),
        "evaluated": cap.evaluated + second_eval,
        "second_states_tested": tested,
        "frontier_states": len(states),
        "frontier_states_schedulable": scheduled,
        "second_wins": second_wins,
        "win_detail": win_detail,
        "new_values_outside_union": nv,
        "cpu_seconds": round(total_cpu, 6),
        "best_program": best,
    }
    return {"control": control, "full": full, "first_cpu_seconds": round(first_cpu, 6)}


if __name__ == "__main__":
    print("library module; see run.py")
