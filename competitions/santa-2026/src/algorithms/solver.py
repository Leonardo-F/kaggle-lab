"""Independent graph portfolios, with validated candidate selection."""
from .adaptive import search_adaptive
from .basis import search_basis
from .portfolio import search_graphs
from .common import replay

SOLVER_VERSION = "v11"
PREVIEW_VERSION = "v12"
ROUTES = {"r8": search_graphs, "basis": search_basis}
OPTIONAL_ROUTE = "adaptive"
VERSIONS = (SOLVER_VERSION, PREVIEW_VERSION)


def routes_for(version):
    if version == SOLVER_VERSION:
        return ROUTES
    if version == PREVIEW_VERSION:
        return {**ROUTES, OPTIONAL_ROUTE: search_adaptive}
    raise ValueError(f"unknown solver version: {version}")


def solve_group(group, row, version=SOLVER_VERSION):
    result = routes_for(version)[group](row)
    programs, scores = result["programs"], result["scores"]
    if ((not programs and group != OPTIONAL_ROUTE) or programs.keys() != scores.keys()
            or any(replay(row, p) != scores[k] for k, p in programs.items())):
        raise ValueError(f"invalid candidate group: {group}")
    return result


def choose(row, results, version=SOLVER_VERSION):
    candidates = {f"{group}/{name}": program for group in routes_for(version)
                  for name, program in results[group]["programs"].items()}
    scores = {name: replay(row, program) for name, program in candidates.items()}
    winner = min(scores, key=scores.get)
    return row["id"], candidates[winner], {"winner": winner, "scores": scores}


def solve(row, config=None, version=None):
    if config:
        raise ValueError("Only frozen search configurations are supported")
    version = SOLVER_VERSION if version is None else version
    return choose(row, {group: solve_group(group, row, version) for group in routes_for(version)}, version)
