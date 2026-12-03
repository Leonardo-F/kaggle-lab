"""Independent R08 search on graphs generated for the current puzzle."""

from pathlib import Path
import subprocess
import tempfile

from . import structural, structural_recipes
from .adaptive import adaptive_candidates, best_native_candidate, compile_adaptive_graph
from .common import arithmetic, replay, unpack
from .construct import parse_graph, synthesis_data
from .native.build import BUILD_DIR

WALK_BUDGET = 1.2
WALK_SEED = 49171
WALK_TRIALS = 3000
UNION_BUDGET = 1.2

# The archive resolves ties in this order, independently of execution order.
CANDIDATE_ORDER = ("r25", "r03", "cluster", "fit", "joint", "new_union", "old_union", "repeat")


def _program_graph(row, program):
    """Keep first-occurrence expressions reachable from the targets."""
    replay(row, program)
    starts, targets, _, count = unpack(row)
    initial = set(starts)
    registers = starts + [None] * (count - len(starts))
    graph = {}
    for op, a, b, destination in program:
        x, y = registers[a], registers[b]
        value = arithmetic(op, x, y)
        if value not in initial:
            graph.setdefault(value, (op, x, y))
        registers[destination] = value
    return structural.ordered_subgraph(graph, targets, initial)


def _walk(row, graph):
    """Run the frozen single-value search and compile its three witnesses."""
    with tempfile.TemporaryDirectory() as folder:
        subprocess.run(
            [str(BUILD_DIR / "set_walk"), "0", str(WALK_SEED), str(WALK_BUDGET),
             folder, str(WALK_TRIALS)],
            input=synthesis_data(row, graph), capture_output=True, text=True, check=True, timeout=25,
        )
        snapshots = sorted(Path(folder).glob("*.dag"))
        if len(snapshots) != 3:
            raise ValueError("expected three set-walk DAG witnesses")
        return tuple(compile_adaptive_graph(row, parse_graph(path.read_text())) for path in snapshots)


def _record_walk(candidates, route, witnesses):
    for index, witness in enumerate(witnesses):
        candidates[f"{route}/walk_{index}"] = witness


def _search_union(row, candidates, route, parents):
    graphs = [_program_graph(row, parent.program) for parent in parents]
    union = best_native_candidate(row, "hyper", UNION_BUDGET, graphs=graphs)
    if union is None:
        parent = min(parents, key=lambda candidate: candidate.score)
    else:
        candidates[f"{route}/union"] = union
        parent = union
    _record_walk(candidates, route, _walk(row, _program_graph(row, parent.program)))


def search_structural(row):
    """Retain the legal R25, R03, construction and union candidates."""
    initial = adaptive_candidates(row)
    if not initial:
        raise ValueError("R08 could not construct an initial R25 program")
    candidates = {f"r25/{name}": candidate for name, candidate in initial.items()}

    seed = min(initial.values(), key=lambda candidate: candidate.score)
    if not seed.program:
        return dict(id=row["id"], programs={"r25/covered": []}, scores={"r25/covered": 0})
    witnesses = _walk(row, seed.graph)
    _record_walk(candidates, "r03", witnesses)
    incumbent = min((seed, *witnesses), key=lambda candidate: candidate.score)

    models = structural.scan(row)
    model = next((item for item in models if item[0] >= 30 and len(item[2]) >= 6), None)
    if model is not None:
        candidates["fit"] = compile_adaptive_graph(row, structural.fit_prefix(row, model))
    for route, allow_clusters in (("joint", False), ("cluster", True)):
        options, _ = structural_recipes.menus(row, models, clusters=allow_clusters)
        if len(options) >= 3 and (allow_clusters or model is not None):
            plan = structural_recipes.choose(row, options)
            graph = structural_recipes.construct(row, plan)
            candidates[route] = compile_adaptive_graph(row, graph)

    # The frozen run feeds graphs in R03, fit, cluster, joint order.
    old_parents = [incumbent]
    if "fit" in candidates:
        old_parents.append(candidates["fit"])
    new_parents = [candidates[route] for route in ("cluster", "joint") if route in candidates]
    if len(old_parents) > 1 or new_parents:
        parents = old_parents + new_parents
        _search_union(row, candidates, "old_union", old_parents)
        _search_union(row, candidates, "new_union", parents)
        best = min(parents, key=lambda candidate: candidate.score)
        _record_walk(candidates, "repeat", _walk(row, _program_graph(row, best.program)))

    ordered = sorted(candidates.items(),
                     key=lambda item: CANDIDATE_ORDER.index(item[0].partition("/")[0]))
    return dict(id=row["id"], programs={name: candidate.program for name, candidate in ordered},
                scores={name: candidate.score for name, candidate in ordered})
