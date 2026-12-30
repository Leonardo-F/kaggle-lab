"""Frozen V17 independent-F reconnect schedule.

The V17 study reached F=133,345 from the from-zero parent F0=137,137 with a
fixed eleven-round sequence of reconnect/reconnect-multi profiles.  This
module makes that continuation schedule available to the production CLI:

    graph_solver.py --mode optimize --strategy v17-f --baseline <CSV>

Each row starts from the shortest legal input and runs the rounds in order.
A round is accepted only if it strictly shortens the current program and the
result replays.  The schedule is frozen (seeds, trial budgets and profiles
must not be tuned without fresh full-size evidence).
"""
from __future__ import annotations

from . import reconnect

STRATEGY = "v17-f"

# (round label, native kernel, global seed, trials, (width, mode, roots, slack, polish, restart)).
# R19/R23 in the original study restricted only the IDs being attempted; this
# production schedule runs those two seeds over the full set, which is a
# superset of the original attempts and can only add legal candidates.
ROUNDS = (
    ("R04", "reconnect", 604717, 1620, (12, 7, 4, 2, 7, 310)),
    ("R06", "reconnect", 604718, 1620, (12, 7, 4, 2, 7, 310)),
    ("R09", "reconnect", 347019, 2600, (17, 7, 5, 2, 9, 520)),
    ("R11", "reconnect", 604722, 2600, (17, 7, 5, 4, 9, 520)),
    ("R14", "reconnect", 604723, 2600, (17, 7, 5, 2, 9, 520)),
    ("R17", "reconnect_multi", 604724, 2600, (17, 15, 5, 2, 9, 520)),
    ("R19", "reconnect", 604725, 2600, (17, 7, 5, 2, 9, 520)),
    ("R21", "reconnect_multi", 604725, 2600, (17, 15, 5, 2, 9, 520)),
    ("R23", "reconnect", 604726, 2600, (17, 7, 5, 2, 9, 520)),
    ("R25", "reconnect", 604726, 2600, (17, 7, 5, 2, 9, 520)),
    ("R27", "reconnect_multi", 604727, 2600, (17, 15, 5, 2, 9, 520)),
)

SUM_KEYS = ("compiled", "invalid_graphs", "schedule_failures", "new_recipes",
            "new_helpers", "native_timeouts", "native_failures",
            "replay_failures", "reconnect_fallbacks", "reconnect_skipped",
            "cuts", "multi", "proposals", "accepted", "uphill", "wins")


def v17f_answers(row, seeds, config):
    """Run the frozen V17 F continuation schedule and return the best program."""
    for program in seeds:
        reconnect.replay(row, program)
    best = min(seeds, key=len)
    stats = {key: 0 for key in SUM_KEYS}
    stats.update(pre_search=len(best), origin="input", rounds=[])
    for label, kernel, seed, trials, profile in ROUNDS:
        before = len(best)
        candidate, round_stats = reconnect._reconnect_once(
            row, best, seed=seed, trials=trials, profile=profile, kernel=kernel)
        for key in SUM_KEYS:
            stats[key] += round_stats.get(key, 0)
        stats["rounds"].append({
            "round": label, "kernel": kernel, "seed": seed, "trials": trials,
            "profile": list(profile), "before": before, "after": len(candidate),
            "saved": before - len(candidate),
            "fallbacks": round_stats["reconnect_fallbacks"],
        })
        if len(candidate) < len(best):
            best = candidate
            stats["origin"] = f"v17-f:{label}"
    return best, stats
