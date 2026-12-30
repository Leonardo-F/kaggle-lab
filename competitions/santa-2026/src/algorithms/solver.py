"""Independent graph portfolios, with validated candidate selection."""
from .adaptive import search_adaptive
from .basis import search_basis
from .portfolio import search_graphs
from .postprocess import search_cone
from .structural_search import search_structural
from .common import replay
from .exchange import fresh_exchange
from .raw_v18 import search_v18
from .staged_v19 import search_v19

SOLVER_VERSION = "v12"
V11_VERSION = "v11"
EXPERIMENT_VERSION = "v13"
POSTPROCESS_VERSION = "v14"
ROUTES = {"r8": search_graphs, "basis": search_basis}
OPTIONAL_ROUTE = "adaptive"
RESEARCH_VERSION = "v16"
RAW_VERSION = "v18"
STAGED_VERSION = "v19"
VERSIONS = (V11_VERSION, SOLVER_VERSION, EXPERIMENT_VERSION, POSTPROCESS_VERSION,
            RESEARCH_VERSION, RAW_VERSION, STAGED_VERSION)


def routes_for(version):
    if version == V11_VERSION:
        return ROUTES
    if version == SOLVER_VERSION:
        return {**ROUTES, OPTIONAL_ROUTE: search_adaptive}
    if version == EXPERIMENT_VERSION:
        return {"structural": search_structural}
    if version == POSTPROCESS_VERSION:
        return {"cone": search_cone}
    if version == RESEARCH_VERSION:
        return {"exchange": fresh_exchange}
    if version == RAW_VERSION:
        return {"raw": search_v18}
    if version == STAGED_VERSION:
        return {"staged": search_v19}
    raise ValueError(f"unknown solver version: {version}")


def solve_group(group, row, version=SOLVER_VERSION, *, family=None):
    search = routes_for(version)[group]
    result = search(row, family) if version == POSTPROCESS_VERSION else search(row)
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


def solve(row, config=None, version=None, *, family=None):
    if config:
        raise ValueError("Only frozen search configurations are supported")
    version = SOLVER_VERSION if version is None else version
    results = {group: solve_group(group, row, version, family=family) for group in routes_for(version)}
    return choose(row, results, version)
