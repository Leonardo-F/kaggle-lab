"""V16 graph proposals. Use the common replay, allocator and native protocol."""

from .common import replay, unpack
from .construct import native, puzzle_data, synthesis_data
from .cone_graph import graph
from .schedule import compile_candidate


# (graph slack, extra helper samples per vertex, tolerated live-range excess,
#  optional joint deletion pass)
EXCHANGE = {
    "exchange-flat": (0, 0, 1),
    "exchange": (1, 0, 1),
    "exchange-wide": (1, 2, 1),
    "exchange-beam": (1, 2, 4),
    "exchange-weave": (1, 2, 5),
    "exchange-pair": (1, 2, 4, 1),
}


def propose_exchange(row, program, config):
    q = unpack(row)
    if (not config.trials or not config.pair_budget or
            len(program) + len(q[0]) > 1024 or q[2] > 10**18 or q[3] > 1024):
        return None, {}
    original, _ = graph(q, program)
    args = [config.trials, config.pair_budget, config.seed & 0xffffffff,
            q[3], *EXCHANGE[config.strategy]]
    candidate, info = native("exchange", args, synthesis_data(row, original))
    counters = ("accepted", "neutral", "uphill", "downhill")
    if config.strategy == "exchange-pair":
        counters += ("linked",)
    return candidate, dict(zip(counters, map(int, info.split()), strict=True))


def beam_priorities(q, g, topo, width=12):
    """Adapt R03's beam to value IDs. Return priorities, never a physical tape.

    Given the set of completed operations, the boundary is determined by
    outstanding uses. Deduplicate by that set, retaining minimum total live
    area. Each write needs a register even for a target with no consumers.
    """
    values = list(dict.fromkeys(q[0])) + list(topo)
    bits = {v: 1 << i for i, v in enumerate(values)}
    todo = sum(bits[v] for v in topo)
    users = dict.fromkeys(values, 0)
    operands = {v: set(g[v][1:]) for v in topo}
    deps = {v: sum(bits[x] for x in operands[v]) for v in topo}
    for v in topo:
        for x in operands[v]:
            users[x] |= bits[v]
    initial = sum(bits[v] for v in set(q[0]) if users[v])
    beam = [(todo, initial, 0, ())]
    for _ in topo:
        next_layer = {}
        for left, live, area, order in beam:
            options = []
            for j, v in enumerate(topo):
                if not bits[v] & left or deps[v] & left:
                    continue
                rest = left ^ bits[v]
                boundary = live
                for x in operands[v]:
                    if not users[x] & rest:
                        boundary &= ~bits[x]
                if boundary.bit_count() >= q[3]:
                    continue
                if users[v] & rest:
                    boundary |= bits[v]
                options.append((boundary.bit_count(), j, rest, boundary))
            for count, j, rest, boundary in options[:2] + sorted(options)[:4]:
                entry = (rest, boundary, area + count, order + (j,))
                if rest not in next_layer or entry[2:] < next_layer[rest][2:]:
                    next_layer[rest] = entry
        if not next_layer:
            return None
        beam = sorted(next_layer.values(), key=lambda e: (e[1].bit_count(), e[2], e[3]))[:width]
    return {topo[j]: i for i, j in enumerate(beam[0][3])}


def fresh_exchange(row):
    """One reproducible cold start for ablations, without any seed CSV."""
    from .answer_optimizer import SearchConfig, search_answers
    starts, targets, _, _ = unpack(row)
    if set(targets) <= set(starts):
        initial = []
    else:
        g, _ = native("bloom", [4, 3, 2, 1909], puzzle_data(row))
        initial, _ = compile_candidate(row, g, local_search=True)
    config = SearchConfig(strategy="exchange-wide", trials=64, pair_budget=1300)
    best, _ = search_answers(row, [initial], config)
    programs = {"bloom": initial, "wide": best}
    return {"id": row["id"], "programs": programs,
            "scores": {key: replay(row, p) for key, p in programs.items()}}


RESIDUE = ("residue", "residue-window", "residue-weave")


def residue_proposals(row, program, config, stats):
    """Cut private ancestors and rebuild the root from a dependency-safe pool.

    trials limits cuts. pair_budget bounds each inverse beam (at most 128).
    Keep original indices as scheduling priorities, even for future anchors.
    """
    q = unpack(row)
    starts, targets, limit, _ = q
    if not config.trials or not config.pair_budget or limit > 10**18:
        return
    g, order = graph(q, program)
    roots = set(targets)
    users = {x: set() for x in g}
    for v, (_, x, y) in g.items():
        for a in {x, y} & g.keys():
            users[a].add(v)
    last = {x: max((order[v] for v in children), default=order[x])
            for x, children in users.items()}
    cuts = []
    for v in g:
        lost = {v}
        stack = [v]
        while stack:
            a = stack.pop()
            for x in set(g[a][1:]) - roots - lost:
                if x in g and users[x] <= lost:
                    lost.add(x)
                    stack.append(x)
        if 3 <= len(lost) <= 17:
            cuts.append((v, lost))
    stats["eligible_cuts"] = len(cuts)
    for v, lost in sorted(cuts, key=lambda item: (-len(item[1]), order[item[0]]))[:config.trials]:
        blocked = lost.copy()
        for a, (_, x, y) in g.items():
            if x in blocked or y in blocked:
                blocked.add(a)
        pool = sorted((g.keys() - blocked) | set(starts))
        if config.strategy == "residue-window":
            # A distant operand may save arithmetic and still force recomputation.
            # Give preference to operands with lifetimes near the old root.
            pool = [x for x in pool if x in starts or
                    (order[x] <= order[v] + 12 and last[x] >= order[v] - 36)]
        if not 1 <= len(pool) <= 512:
            continue
        data = " ".join(map(str, [limit, len(pool), 1, *pool, v]))
        replacement, _ = native("residue", [len(lost)-1, min(128, config.pair_budget)], data)
        if v not in replacement or replacement.keys() & (blocked - lost):
            continue
        proposal = {}
        for x in g:
            if x == v:
                proposal.update(replacement)
            elif x not in lost:
                proposal[x] = g[x]
        stats["shorter_cones"] = stats.get("shorter_cones", 0) + 1
        yield proposal
