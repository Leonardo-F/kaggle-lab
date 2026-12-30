"""Baseline-driven bounded recipe search using the repository DAG scheduler."""

from collections import defaultdict
from dataclasses import dataclass
import random

from .exchange import EXCHANGE, RESIDUE, beam_priorities, propose_exchange, residue_proposals
from .interleave import interleave_priorities
from .common import arithmetic, replay, unpack
from .cone_graph import reachable, schedule
from .schedule import compile_candidate
from . import reconnect
from . import v17f


@dataclass(frozen=True)
class SearchConfig:
    strategy: str = "r22"
    seed: int | None = None
    trials: int | None = None
    pair_budget: int = 2000

    def __post_init__(self):
        if self.seed is None:
            object.__setattr__(self, "seed", reconnect.DEFAULT_SEED if self.strategy == reconnect.STRATEGY else 20261210)
        if self.trials is None:
            object.__setattr__(self, "trials", reconnect.DEFAULT_TRIALS if self.strategy == reconnect.STRATEGY else 12)
        if self.strategy not in {"r22", "rewrite", "joint", *RESIDUE, *EXCHANGE,
                                 reconnect.STRATEGY, v17f.STRATEGY} or min(self.trials, self.pair_budget) < 0:
            raise ValueError("invalid strategy or optimizer budget")


class Recipes:
    """Arithmetic constructors keyed by the value they produce."""

    def __init__(self, starts, targets, limit):
        self.starts = set(starts)
        self.targets = sorted(set(targets))
        self.limit = limit
        self.edges = defaultdict(set)

    @property
    def values(self):
        return self.starts | self.edges.keys()

    def add(self, op, a, b, *, wanted=None):
        if not 0 < a <= self.limit or not 0 < b <= self.limit:
            return None
        try:
            value = arithmetic(op, a, b)
        except ValueError:
            return None
        if not 0 < value <= self.limit or value in self.starts or value in (a, b):
            return None
        if wanted is not None and value not in wanted:
            return None
        if op in ("+", "*") and a > b:
            a, b = b, a
        edge = (op, a, b)
        if edge in self.edges[value]:
            return None
        self.edges[value].add(edge)
        return value

    def extract(self, row, program):
        first = {}
        for op, a, b, value in replay(row, program, trace=True):
            self.add(op, a, b)
            if value not in self.starts:
                first.setdefault(value, (op, min(a, b), max(a, b)) if op in ("+", "*") else (op, a, b))
        return first

    def discover(self, rng, pair_budget):
        old = self.values
        targets = set(self.targets)
        wanted = targets | {b-a for b in targets for a in targets if b>a}
        values = sorted(old)
        anchors = values
        if len(values) > 96:
            anchors = sorted(set(values[:32]) | self.starts | (targets & old)
                             | set(rng.sample(values, min(64, len(values)))))
        before = sum(map(len, self.edges.values()))
        for trial in range(min(pair_budget, len(anchors)**2)):
            i, j = divmod(trial, len(anchors))
            for op in ("+", "-", "*", "/"):
                self.add(op, anchors[i], anchors[j], wanted=wanted)
        available = self.values
        for target in self.targets:
            for a in sorted(available):
                options = (("+", a, target-a), ("-", a, a-target), ("-", target+a, a),
                           ("*", a, target//a if target % a == 0 else 0),
                           ("/", a, a//target if a % target == 0 else 0))
                for op, x, y in options:
                    if x in available and y in available:
                        self.add(op, x, y)
        return {"new_recipes":sum(map(len,self.edges.values()))-before,
                "new_helpers":len(self.values-old-targets)}


def propose(recipes, base, rng, trial):
    """Change one or a small group of recipes while constructing dependencies."""
    keys = sorted(value for value, edges in recipes.edges.items() if len(edges)>1 or value not in base)
    if not keys:
        return base
    if trial % 3 == 0 and recipes.targets:
        start = (trial//3) % len(recipes.targets)
        group = recipes.targets[start:start+4]
    elif trial % 3 == 1:
        group = rng.sample(keys,min(4,len(keys)))
    else:
        group = [rng.choice(keys)]
    graph = base.copy()
    known = recipes.starts | base.keys()

    def expand(value, active, depth, force=False):
        if value in recipes.starts:
            return True
        if value in active or depth > 12:
            return False
        if value in graph and not force:
            return True
        options = sorted(recipes.edges.get(value,()))
        rng.shuffle(options)
        options.sort(key=lambda edge: (edge[1] not in known)+(edge[2] not in known))
        if len(options)>1:
            j = rng.randrange(min(4,len(options)))
            options[0],options[j] = options[j],options[0]
        next_active = active | {value}
        for edge in options[:6]:
            snapshot = graph.copy()
            graph[value] = edge
            if expand(edge[1],next_active,depth+1) and expand(edge[2],next_active,depth+1):
                return True
            graph.clear()
            graph.update(snapshot)
        return False

    for value in group:
        expand(value,set(),0,True)
    return graph


def search_answers(row, seeds, config):
    """Return a legal incumbent and measured improvement for explicit seed programs."""
    if not seeds:
        raise ValueError("answer optimization requires an input program")
    if config.strategy == reconnect.STRATEGY:
        return reconnect.reconnect_answers(row, seeds, config)
    if config.strategy == v17f.STRATEGY:
        return v17f.v17f_answers(row, seeds, config)
    q = unpack(row)
    starts, targets, limit, _ = q
    recipes = Recipes(starts,targets,limit)
    rng = random.Random(config.seed)
    best = min(seeds, key=len)
    stats = {"pre_search":len(best), "compiled":0, "invalid_graphs":0, "schedule_failures":0,
             "new_recipes":0, "new_helpers":0, "origin":"input"}
    best_graph = None
    if config.strategy in EXCHANGE or config.strategy in RESIDUE:
        for seed in seeds:
            replay(row, seed)

    def evaluate(graph, origin):
        nonlocal best, best_graph
        order = reachable(q,graph)
        if order is None:
            stats["invalid_graphs"] += 1
            return
        if len(order) >= len(best):
            return
        # The graph size is a lower bound. Register pressure can erase the gain.
        try:
            keep = {v:graph[v] for v in order}
            priorities = graph if origin in EXCHANGE or origin in RESIDUE else order
            program = schedule(q, keep, {v: i for i, v in enumerate(priorities)}, order)
            if program is None and origin in {"exchange-beam", "exchange-pair", "exchange-weave", *RESIDUE}:
                rank = beam_priorities(q, keep, list(keep))
                if rank is not None:
                    program = schedule(q, keep, rank, order)
                    stats["beam_rescued"] = stats.get("beam_rescued", 0) + int(program is not None)
            if program is None and origin in {"residue-weave", "exchange-weave"}:
                rank = interleave_priorities(q, keep, graph)
                if rank is not None:
                    program = schedule(q, keep, rank, order)
                    stats["weave_rescued"] = stats.get("weave_rescued", 0) + int(program is not None)
            if program is None:
                program, _ = compile_candidate(row,keep,local_search=True)
            score = replay(row,program)
        except (ValueError, KeyError, RecursionError):
            stats["schedule_failures"] += 1
            return
        stats["compiled"] += 1
        if score < len(best):
            best, best_graph = program, graph
            stats["origin"] = origin

    if config.strategy in RESIDUE:
        for candidate in residue_proposals(row, best, config, stats):
            evaluate(candidate, config.strategy)
        return best, stats

    if config.strategy in EXCHANGE:
        candidate, counts = propose_exchange(row, best, config)
        stats.update(counts)
        if candidate is not None:
            stats["proposed_nodes"] = len(candidate)
            evaluate(candidate, config.strategy)
        return best, stats

    bases = [recipes.extract(row,program) for program in seeds]
    best_graph = bases[min(range(len(seeds)), key=lambda i:len(seeds[i]))]
    if config.strategy == "r22":
        stats.update(recipes.discover(rng,config.pair_budget))
    for base in bases:
        evaluate(base,"rewrite")
    if config.strategy != "rewrite":
        for trial in range(config.trials):
            base = best_graph if trial % 4 == 0 else bases[trial % len(bases)]
            evaluate(propose(recipes,base,rng,trial),"joint")
    return best, stats
