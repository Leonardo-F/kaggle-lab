#!/usr/bin/env python3
"""V18 P1 shared-basis proposal from the frozen Bloom constructor.

Bloom's ``global_basis`` step enumerates shared arithmetic intermediates from
shifted-target gcds, ranks them by a common-dependency cost over 2+ targets,
and prints the ranked candidates.  P1 uses only this ranking: the first
candidate becomes a required value in a fresh, unchanged raw-constructor run.
The Bloom graph itself is never used as a candidate program.
"""

from __future__ import annotations

import json
import subprocess
from pathlib import Path

from algorithms.construct import puzzle_data

ROOT = Path(__file__).resolve().parents[2]
NATIVE_BUILD_DIR = ROOT / "experiments" / "native-current"
BLOOM_BINARY = NATIVE_BUILD_DIR / "bloom"
BLOOM_ARGS = ("6", "3", "2", "1909")
BLOOM_SHA256 = "4b1f1b3f81d7599e80302ed5ab483b7a18ec6b727622361077461b02ac2e0044"
def _bits(value: int) -> int:
    return value.bit_length()


def seed_has(row: dict) -> tuple[set[int], set[int]]:
    """Reproduce Bloom's ``known`` and one-step ``dict`` set at global_basis().

    Bloom seeds 1..16 and 32/64/128/256, then every pair of active values is
    passed through the four operations once.  The final membership is
    order-independent, so this small closure reproduces ``has(v)`` for the
    targets' small residual check.
    """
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


def hub_targets(row: dict, hub: int) -> list[int]:
    """Target group whose common-dependency cost improves with ``hub``.

    This mirrors the frozen ranking's cost comparison.  Bloom supplies the
    candidate order; V18 P1 additionally retains only groups of two or three
    targets, as required by the roadmap.
    """
    starts = set(json.loads(row["starting_values"]))
    targets = [t for t in json.loads(row["targets"]) if t not in starts]
    limit = int(row["value_limit"])
    known, one_step = seed_has(row)
    has = known | one_step
    members = []
    for target in targets:
        q, r = divmod(target, hub)
        if r and hub - r < r:
            q += 1
            r = hub - r
        if q * hub > limit or r > 256 or (r and r not in has):
            continue
        leaf_cost = 1.0 if q in has else max(1.0, (_bits(q) - 6) * 0.23)
        cost = 1 + int(r != 0) + int(r != 0 and r not in known) + leaf_cost
        baseline = max(1.0, (_bits(target) - 6) * 0.23)
        if baseline > cost:
            members.append(target)
    return members


def propose(row: dict, bloom: Path = BLOOM_BINARY, timeout: float = 20.0) -> dict:
    """Run frozen Bloom's shared-basis analysis and return ranked candidates."""
    result = subprocess.run(
        [str(bloom), *BLOOM_ARGS],
        input=puzzle_data(row),
        text=True,
        capture_output=True,
        timeout=timeout,
    )
    if result.returncode != 0:
        raise RuntimeError(f"bloom proposal failed for {row['id']}: {result.stderr[-400:]}")
    candidates: list[int] = []
    summary = {}
    for line in result.stderr.splitlines():
        if line.startswith(" candidates "):
            candidates = [int(token) for token in line.split()[2:]]
        if line.startswith("hubs "):
            parts = line.split()
            if len(parts) >= 7:
                summary = {
                    "hubs": int(parts[1]),
                    "covered": int(parts[3]),
                    "gain": float(parts[5]),
                }
    starts = set(json.loads(row["starting_values"]))
    targets = set(json.loads(row["targets"]))
    limit = int(row["value_limit"])
    clean = []
    skipped = []
    for hub in candidates:
        if not 0 < hub <= limit:
            skipped.append({"hub": hub, "reason": "range"})
        elif hub in starts:
            skipped.append({"hub": hub, "reason": "start"})
        elif hub in targets:
            skipped.append({"hub": hub, "reason": "target"})
        elif hub in clean:
            continue
        else:
            clean.append(hub)
    observed = []
    eligible = []
    for hub in clean:
        members = hub_targets(row, hub)
        item = {"hub": hub, "covered_targets": members, "covered_n": len(members)}
        observed.append(item)
        if 2 <= len(members) <= 3:
            eligible.append(hub)
    described = []
    for hub in eligible[:2]:
        members = hub_targets(row, hub)
        described.append({"hub": hub, "covered_targets": members, "covered_n": len(members)})
    return {
        "candidates": candidates,
        "usable": eligible,
        "observed": observed,
        "top": described,
        "bloom_summary": summary,
        "skipped": skipped,
    }
