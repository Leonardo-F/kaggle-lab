"""V19 from-scratch staged portfolio: v18 raw followed by the 2026-12-20 polish chain.

The stage order, tool, seed, parameters and domain filters reproduce the
research chain recorded in ``docs/v18-from-scratch.md`` and
``docs/reports/v18-from-scratch/from-scratch-chain.json``:

    v18 raw -> ladder44 -> product36 -> free96 -> bands88 -> fwalk ->
    fsplit -> rich96 -> {split2, cascade} -> per-puzzle shortest

Every stage reads only the official puzzle (constructors) or the current
best program's value graph (graph optimizers).  A candidate replaces the
incumbent only when its scheduled, replayed program is strictly shorter;
ties keep the earlier candidate, matching ``research/joint-search/run.py``
and ``research/v18-p1/choose_stages.py``.  No historical answer CSV is read.
"""

from __future__ import annotations

import subprocess

from .common import replay, unpack
from .cone_graph import graph, schedule
from .construct import parse_graph, synthesis_data
from .native.build import BUILD_DIR
from .raw_v18 import child_seed, search_v18, stratum

STAGED_VERSION = "v19"
STAGE_TIMEOUT = 1800

# (name, tool, seed, params, domain).  ``domain`` is the raw_v18 stratum:
# "structured" = not independent (758), "bands" = the 211 band puzzles,
# "independent" = 242; "all" runs on every puzzle.
# ``reads_input`` is False for pure constructors (they receive an empty graph,
# exactly like ``run.py --exe ...`` without ``--input``) and True for the
# graph optimizers (they receive the current incumbent's value graph).
STAGES = (
    ("ladder44", "ladder", 878758, ("44", "9", "1", "44", "0.57", "31"), "structured", False),
    ("product36", "latent", 681713, ("36", "12", "1", "44", "0.60"), "structured", False),
    ("free96", "cold", 923471, ("96", "16", "1", "30", "6", "0.67"), "independent", False),
    ("bands88", "bands", 524944, ("88", "12", "1", "38", "0.65", "31", "38"), "bands", False),
    ("fwalk", "walk", 334598, ("1260", "1700", "1", "6", "10", "8500", "129"), "all", True),
    ("fsplit", "split", 871730, ("2", "10", "23", "0"), "all", True),
    ("rich96", "refine", 84974, ("96", "16", "1", "28", "0.69", "31", "48"), "independent", False),
)
# Both final graph optimizers were run on the rich96 state independently;
# the merged research result keeps the shortest of {rich96, split2, cascade}.
FINAL_STAGES = (
    ("split2", "split", 973611, ("2", "14", "31", "48")),
    ("cascade", "cascade", 41118, ("720", "155", "8", "3", "1", "10", "8000", "115")),
)


def _domain(row: dict) -> str:
    stratum_value = stratum(row)
    return "independent" if stratum_value == "independent" else (
        "bands" if stratum_value == "bands" else "compact")


def _matches(domain: str, row: dict) -> bool:
    if domain == "all":
        return True
    if domain == "structured":
        return _domain(row) in ("bands", "compact")
    return _domain(row) == domain


def _invoke(row: dict, tool: str, seed: int, params, current, reads_input: bool) -> list | None:
    """Run one native stage; return the scheduled program or None if unchanged."""
    q = unpack(row)
    before = graph(q, current)[0] if reads_input else {}
    command = [str((BUILD_DIR / tool).resolve()),
               str(child_seed(row["id"], seed)), str(q[3]), *map(str, params)]
    result = subprocess.run(command, input=synthesis_data(row, before), text=True,
                            capture_output=True, timeout=STAGE_TIMEOUT)
    if result.returncode:
        raise RuntimeError(f"{tool}: {result.stderr[-500:]}")
    proposal = parse_graph(result.stdout)
    if not proposal:
        return None
    program = schedule(q, proposal, {value: index for index, value in enumerate(proposal)})
    if program is None:
        raise ValueError(f"{tool}: unschedulable candidate graph for {row['id']}")
    replay(row, program)
    return program


def _v18_base(row: dict) -> list:
    result = search_v18(row)
    programs, scores = result["programs"], result["scores"]
    winner = min(scores, key=scores.get)
    return programs[winner]


def search_v19(row: dict) -> dict:
    """Run the frozen from-scratch stage chain for one puzzle."""
    current = _v18_base(row)
    for _name, tool, seed, params, domain, reads_input in STAGES:
        if not _matches(domain, row):
            continue
        candidate = _invoke(row, tool, seed, params, current, reads_input)
        if candidate is not None and len(candidate) < len(current):
            current = candidate
    finals = []
    for _name, tool, seed, params in FINAL_STAGES:
        candidate = _invoke(row, tool, seed, params, current, True)
        if candidate is not None and len(candidate) < len(current):
            finals.append(candidate)
    for candidate in finals:
        if len(candidate) < len(current):
            current = candidate
    return {"id": row["id"], "programs": {"staged": current},
            "scores": {"staged": len(current)}}
