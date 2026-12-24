"""V17 multi-root reconnect: frozen native graph search, verified Python tape.

Only the best explicit input is optimized. Keep the released input tape on
ties or on a native/scheduling/replay failure; never confuse a fallback with
an improvement.
"""
import hashlib
import json
import subprocess

from .common import replay, unpack
from .cone_graph import graph, schedule
from .construct import parse_graph, synthesis_data
from .native.build import BUILD_DIR

STRATEGY = "reconnect-multi"
DEFAULT_SEED = 604731
DEFAULT_TRIALS = 2600
# Frozen V17 multibias profile: width, mode, roots, slack, polish, restart.
PROFILE = (17, 15, 5, 2, 9, 520)
TIMEOUT = 1800


def child_seed(identifier, seed):
    # Match research/joint-search/run.py: hash JSON-encoded ID, including quotes.
    encoded = json.dumps(identifier, separators=(",", ":"), sort_keys=True).encode()
    return (seed + int(hashlib.sha256(encoded).hexdigest()[:8], 16)) & 0xffffffff


def _reconnect_once(row, best, *, seed, trials, profile, kernel="reconnect_multi"):
    """Run one frozen reconnect profile on ``best``; never return a regression.

    The caller owns the current incumbent and the aggregation of statistics.
    The argument protocol matches research/joint-search/run.py: seed regs
    trials width mode roots slack polish restart.
    """
    stats = dict(pre_search=len(best), compiled=0, invalid_graphs=0,
                 schedule_failures=0, new_recipes=0, new_helpers=0, origin="input",
                 native_timeouts=0, native_failures=0, replay_failures=0,
                 reconnect_fallbacks=0, reconnect_skipped=0)

    def fallback(reason):
        stats[reason] += 1
        stats["reconnect_fallbacks"] += 1
        return best, stats

    q = unpack(row)
    starts, targets, limit, regs = q
    if not trials or set(targets) <= set(starts):
        stats["reconnect_skipped"] += 1
        return best, stats
    before, _ = graph(q, best)
    if not (1 <= len(starts) <= regs <= 1024 and 1 <= limit <= 10**18
            and len(before) <= 4096 and len(targets) <= 4096):
        return fallback("native_failures")
    command = [str((BUILD_DIR / kernel).resolve()),
               *map(str, (child_seed(row["id"], seed), regs, trials, *profile))]
    try:
        result = subprocess.run(command, input=synthesis_data(row, before), text=True,
                                capture_output=True, timeout=TIMEOUT)
    except subprocess.TimeoutExpired:
        return fallback("native_timeouts")
    except OSError:
        return fallback("native_failures")
    if result.returncode:
        return fallback("native_failures")
    try:
        counts = json.loads(result.stderr)
        for key in ("cuts", "multi", "proposals", "accepted", "uphill", "wins"):
            if type(counts[key]) is not int or counts[key] < 0:
                return fallback("native_failures")
    except (ValueError, TypeError, KeyError):
        return fallback("native_failures")
    stats.update({key: counts[key] for key in ("cuts", "multi", "proposals", "accepted", "uphill", "wins")})
    try:
        proposal = parse_graph(result.stdout)
    except ValueError:
        return fallback("invalid_graphs")
    if not proposal:
        return fallback("invalid_graphs")
    try:
        program = schedule(q, proposal, {v: i for i, v in enumerate(proposal)})
    except (ValueError, KeyError, RecursionError):
        return fallback("schedule_failures")
    if program is None:
        return fallback("schedule_failures")
    try:
        score = replay(row, program)
    except ValueError:
        return fallback("replay_failures")
    stats["compiled"] += 1
    if score < len(best):
        stats["origin"] = STRATEGY
        return program, stats
    return best, stats


def reconnect_answers(row, seeds, config):
    for program in seeds:
        replay(row, program)
    best = min(seeds, key=len)
    return _reconnect_once(row, best, seed=config.seed, trials=config.trials,
                           profile=PROFILE, kernel="reconnect_multi")
