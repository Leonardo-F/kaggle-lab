"""V18 from-scratch raw-constructor portfolio.

This is the productionized form of the V18 P1 experiment: the three frozen
raw constructors (refine/bands/ladder, eight attempts, no walk/polish) are
run directly from the puzzle, and Bloom's shared-basis ranking proposes up to
two shared intermediates for 2-3 target groups.  The A candidates and the
shared-hub B candidates are all returned; the normal per-puzzle chooser keeps
the shortest legal program.

The model, seeds, attempt counts and shared-hub rule are unchanged from
``research/v18-p1/frozen.json``; this module merely makes them callable from
the production CLI without a research path dependency.
"""

from __future__ import annotations

import hashlib
import json
import subprocess

from .common import replay, unpack
from .cone_graph import schedule
from .construct import parse_graph, puzzle_data, synthesis_data
from .native.build import BUILD_DIR

# Frozen V18 P1 raw configurations (8 attempts, polish=0).
RAW_CONFIG = {
    "independent": {
        "label": "richraw", "tool": "refine", "seed": 84974,
        "params": ("8", "16", "1", "0", "0.69", "31", "48"),
    },
    "bands": {
        "label": "bands88raw", "tool": "bands", "seed": 524944,
        "params": ("8", "12", "1", "0", "0.65", "31", "38"),
    },
    "compact": {
        "label": "compactraw", "tool": "ladder", "seed": 710549,
        "params": ("8", "13", "1", "0", "0.52", "31"),
    },
}
BLOOM_ARGS = ("6", "3", "2", "1909")
CONSTRUCTOR_TIMEOUT = 25.0
BLOOM_TIMEOUT = 20.0


def digest(value) -> str:
    encoded = json.dumps(value, separators=(",", ":"), sort_keys=True).encode()
    return hashlib.sha256(encoded).hexdigest()


def child_seed(identifier: str, seed: int) -> int:
    return (seed + int(digest(identifier)[:8], 16)) & 0xFFFFFFFF


def stratum(row: dict) -> str:
    starts = json.loads(row["starting_values"])
    targets = json.loads(row["targets"])
    if max(starts) > 40:
        return "independent"
    if any(sum(len(str(x)) == d for x in targets) >= 14 for d in (12, 15, 18)):
        return "bands"
    return "compact"


def construct(row: dict, config: dict, timeout: float = CONSTRUCTOR_TIMEOUT) -> list:
    """Run one raw constructor from the puzzle, schedule and replay it."""
    q = unpack(row)
    args = [str(child_seed(row["id"], config["seed"])), str(q[3]), *config["params"]]
    result = subprocess.run(
        [str(BUILD_DIR / config["tool"]), *args],
        input=synthesis_data(row, {}), text=True, capture_output=True, timeout=timeout,
    )
    if result.returncode:
        raise RuntimeError(f"{config['tool']}: {result.stderr[-500:]}")
    graph = parse_graph(result.stdout)
    order = {value: index for index, value in enumerate(graph)}
    program = schedule(q, graph, order)
    if program is None:
        raise ValueError(f"{config['tool']}: unschedulable graph")
    replay(row, program)
    return program


def _seed_has(row: dict) -> tuple[set[int], set[int]]:
    """Reproduce the small-value closure Bloom has at global_basis() time."""
    limit = int(row["value_limit"])
    starts = set(json.loads(row["starting_values"]))
    active = starts | {v for v in range(1, 17) if v <= limit}
    active |= {v for v in (32, 64, 128, 256) if v <= limit}
    one_step: set[int] = set()
    for a in active:
        for b in active:
            values = [a + b, a * b]
            if a > b:
                values.append(a - b)
            if b > a:
                values.append(b - a)
            if b and a % b == 0:
                values.append(a // b)
            if a and b % a == 0:
                values.append(b // a)
            for value in values:
                if 1 <= value <= limit and value not in active:
                    one_step.add(value)
    return active, one_step


def _hub_targets(row: dict, hub: int, known: set[int], has: set[int]) -> list[int]:
    starts = set(json.loads(row["starting_values"]))
    limit = int(row["value_limit"])
    members = []
    for target in json.loads(row["targets"]):
        if target in starts:
            continue
        q, r = divmod(target, hub)
        if r and hub - r < r:
            q += 1
            r = hub - r
        if q * hub > limit or r > 256 or (r and r not in has):
            continue
        leaf_cost = 1.0 if q in has else max(1.0, (q.bit_length() - 6) * 0.23)
        cost = 1 + int(r != 0) + int(r != 0 and r not in known) + leaf_cost
        baseline = max(1.0, (target.bit_length() - 6) * 0.23)
        if baseline > cost:
            members.append(target)
    return members


def propose_hubs(row: dict, timeout: float = BLOOM_TIMEOUT) -> list[int]:
    """Return up to two shared hubs whose covered target group has size 2-3."""
    if set(json.loads(row["targets"])) <= set(json.loads(row["starting_values"])):
        return []
    result = subprocess.run(
        [str(BUILD_DIR / "bloom"), *BLOOM_ARGS], input=puzzle_data(row),
        text=True, capture_output=True, timeout=timeout,
    )
    if result.returncode:
        return []
    raw = []
    for line in result.stderr.splitlines():
        if line.startswith(" candidates "):
            raw = [int(token) for token in line.split()[2:]]
    starts = set(json.loads(row["starting_values"]))
    targets = set(json.loads(row["targets"]))
    limit = int(row["value_limit"])
    known, one_step = _seed_has(row)
    has = known | one_step
    usable: list[int] = []
    seen = set()
    for hub in raw:
        if hub in seen or not 0 < hub <= limit or hub in starts or hub in targets:
            continue
        seen.add(hub)
        if 2 <= len(_hub_targets(row, hub, known, has)) <= 3:
            usable.append(hub)
        if len(usable) == 2:
            break
    return usable


def search_v18(row: dict) -> dict:
    """Run A (raw) and B (shared-hub) candidates; the chooser picks the shortest."""
    config = RAW_CONFIG[stratum(row)]
    programs = {}
    scores = {}
    baseline = construct(row, config)
    programs["raw"] = baseline
    scores["raw"] = len(baseline)
    usable = propose_hubs(row)
    configs = [("hub1", usable[:1])] if usable else []
    if len(usable) >= 2:
        configs.append(("hub12", usable[:2]))
    for name, hubs in configs:
        context = dict(row)
        context["targets"] = json.dumps(sorted(set(json.loads(row["targets"])) | set(hubs)))
        try:
            candidate = construct(context, config)
            replay(row, candidate)  # original targets, independent of extra hubs
        except Exception:
            continue
        programs[name] = candidate
        scores[name] = len(candidate)
    return {"id": row["id"], "programs": programs, "scores": scores}
