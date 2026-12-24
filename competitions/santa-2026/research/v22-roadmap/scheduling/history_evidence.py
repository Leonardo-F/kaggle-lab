#!/usr/bin/env python3
"""Derive the budget-scheduling rule evidence from historical v21.6 logs only.

Numbers here come from per-puzzle 10 s v21.6 passes that predate the frozen
v22 cohorts.  They are a *stand-in* for a short probe, not a measurement of the
1 s probe used by the experiment.  No holdout outcome is read.
"""
from __future__ import annotations

import glob
import hashlib
import json
import re
from collections import defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
OUT = HERE / "history_evidence.json"
SUM_G_CAP = 500

LINE = re.compile(
    r"^\s*(scored_\d+):\s+(\d+) -> (\d+) \(d=(-?\d+)\) \| "
    r"prop/s=(\d+) swap=(\d+) "
    r"rb=(\d+)\(g=(\d+)\) mx=(\d+)\(g=(\d+)\) hc=(\d+)\(g=(\d+)\) beam=(\d+)\(g=(\d+)\) "
    r"bpDrop=(\d+) regcWin=(\d+) wFail=(\d+)/(\d+) xov=(\d+) gr=(\d+)\(w=(\d+)\)"
)

# Consecutive 1000-puzzle v21.6 10 s passes, in chronological order.
# p1/p2/p3/p5/p6 use the default operator.  p4 used the optional historical
# --variants-jsonl, and p3 -> p4 also crosses an intervening top-200 30 s run,
# so p3->p4 and p4->p5 are reported separately as a robustness check only.
ROUNDS = [
    ("p1", "experiments/v18-src/v17f/merged-H-r14-v21-10s.v21",
     "experiments/v18-src/v17f/merged-H-r14-v21-10s.json"),
    ("p2", "experiments/v18-src/v17f/merged-H-r17-v21-10s-pass2.v21",
     "experiments/v18-src/v17f/merged-H-r17-v21-10s-pass2.json"),
    ("p3", "experiments/v18-src/v17f/merged-H-r27-v21-10s-pass3.v21",
     "experiments/v18-src/v17f/merged-H-r27-v21-10s-pass3.json"),
    ("p4", "experiments/v18-src/v17f/merged-H-r27-v21-pass4-var.v21",
     "experiments/v18-src/v17f/merged-H-r27-v21-pass4-var.json"),
    ("p5", "experiments/v18-src/v17f/merged-H-r27-v21-pass5.v21",
     "experiments/v18-src/v17f/merged-H-r27-v21-pass5.json"),
    ("p6", "experiments/v21-pass6/pass6.v21",
     "experiments/v21-pass6/pass6.json"),
]
CLEAN_PAIRS = [("p1", "p2"), ("p2", "p3"), ("p5", "p6")]
ALL_PAIRS = [("p1", "p2"), ("p2", "p3"), ("p3", "p4"), ("p4", "p5"), ("p5", "p6")]


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def parse_round(log_dir: str):
    parsed = {}
    conflicts = 0
    files = sorted(glob.glob(str(ROOT / log_dir / "log-*.txt")))
    for filename in files:
        with open(filename, errors="replace") as handle:
            for line in handle:
                m = LINE.match(line)
                if not m:
                    continue
                g = m.groups()
                pid = g[0]
                old, new, d = int(g[1]), int(g[2]), int(g[3])
                fam = {"rb": int(g[7]), "mx": int(g[9]), "hc": int(g[11]),
                       "beam": int(g[13])}
                rec = {
                    "d": d, "gain": -d, "old": old, "new": new,
                    "g": fam, "diversity": sum(v > 0 for v in fam.values()),
                    "sum_g": sum(fam.values()),
                    "capped_sum_g": min(sum(fam.values()), SUM_G_CAP),
                }
                if pid in parsed and parsed[pid] != rec:
                    conflicts += 1
                parsed[pid] = rec
    return parsed, files, conflicts


def cond(rounds, pairs, gain_bucket):
    n = wins = saved = 0
    for a, b in pairs:
        for pid, row in rounds[a].items():
            g = row["gain"]
            ok = (g == 0) if gain_bucket == 0 else (
                g >= 3 if gain_bucket == 3 else g == gain_bucket)
            if ok:
                n += 1
                wins += rounds[b][pid]["d"] < 0
                saved += -rounds[b][pid]["d"]
    return {"n": n, "next_wins": wins,
            "next_win_rate": round(wins / n, 4) if n else None,
            "next_saved": saved,
            "next_saved_per_puzzle": round(saved / n, 4) if n else None}


def diversity_zero(rounds, pairs):
    out = {}
    for label, want in (("div_4", 4), ("div_lt_4", None)):
        n = wins = saved = 0
        for a, b in pairs:
            for pid, row in rounds[a].items():
                if row["gain"] != 0:
                    continue
                if (row["diversity"] == 4) if want == 4 else (row["diversity"] < 4):
                    n += 1
                    wins += rounds[b][pid]["d"] < 0
                    saved += -rounds[b][pid]["d"]
        out[label] = {"n": n, "next_wins": wins,
                      "next_win_rate": round(wins / n, 4) if n else None,
                      "next_saved": saved}
    return out


def sum_g_zero_div4(rounds, pairs):
    buckets = [(0, 99), (100, 199), (200, 299), (300, 399), (400, 499),
               (500, 699), (700, 999), (1000, None)]
    out = []
    for lo, hi in buckets:
        n = wins = saved = 0
        for a, b in pairs:
            for pid, row in rounds[a].items():
                if row["gain"] != 0 or row["diversity"] != 4:
                    continue
                s = row["sum_g"]
                if s >= lo and (hi is None or s <= hi):
                    n += 1
                    wins += rounds[b][pid]["d"] < 0
                    saved += -rounds[b][pid]["d"]
        out.append({"sum_g": f"{lo}-{'inf' if hi is None else hi}", "n": n,
                    "next_wins": wins,
                    "next_win_rate": round(wins / n, 4) if n else None,
                    "next_saved": saved})
    return out


def tie(pid: str) -> str:
    return hashlib.sha256(pid.encode()).hexdigest()


def top_quartile_backtest(rounds, pairs):
    out = []
    for a, b in pairs:
        ranked = sorted(rounds[a], key=lambda pid: (
            -rounds[a][pid]["gain"], -rounds[a][pid]["diversity"],
            -rounds[a][pid]["capped_sum_g"], tie(pid)))
        selected = set(ranked[:250])
        sel_saved = sum(-rounds[b][p]["d"] for p in selected)
        all_saved = sum(-rounds[b][p]["d"] for p in rounds[a])
        sel_wins = sum(rounds[b][p]["d"] < 0 for p in selected)
        all_wins = sum(rounds[b][p]["d"] < 0 for p in rounds[a])
        out.append({
            "from": a, "to": b, "selected": 250,
            "selected_next_wins": sel_wins,
            "selected_next_win_rate": round(sel_wins / 250, 4),
            "all_next_wins": all_wins,
            "all_next_win_rate": round(all_wins / 1000, 4),
            "selected_next_saved": sel_saved,
            "all_next_saved": all_saved,
            "per_puzzle_lift": round(sel_saved / 250 - all_saved / 1000, 5),
            "cohort24_lift": round((sel_saved / 250 - all_saved / 1000) * 24, 4),
        })
    return out


def main():
    rounds = {}
    round_meta = []
    for name, log_dir, summary_path in ROUNDS:
        parsed, files, conflicts = parse_round(log_dir)
        summary = json.loads((ROOT / summary_path).read_text())
        assert len(parsed) == 1000, (name, len(parsed))
        assert conflicts == 0, (name, conflicts)
        assert sum(r["d"] for r in parsed.values()) == -summary["saved"], name
        assert sum(r["d"] < 0 for r in parsed.values()) == summary["improved"], name
        assert sum(r["gain"] for r in parsed.values()) == summary["saved"], name
        rounds[name] = parsed
        round_meta.append({
            "name": name, "log_dir": log_dir, "log_files": len(files),
            "rows": len(parsed), "improved": summary["improved"],
            "saved": summary["saved"], "time_per_puzzle_s": summary["time"],
            "seed": summary["seed"], "variants": name == "p4",
            "sha256_logs": sorted(sha(Path(f)) for f in files),
            "sha256_summary_json": sha(ROOT / summary_path),
        })
    import csv
    with open(ROOT / "data/puzzles.csv", newline="") as f:
        ids_official = {row["id"] for row in csv.DictReader(f)}
    assert all(set(r) == ids_official for r in rounds.values())

    ev = {
        "schema": 1,
        "purpose": "historical-only calibration of the v22 scheduling rule",
        "source": "per-puzzle v21.6 10 s logs (all 1000 puzzles); no v22 arm result used",
        "probe_proxy": "a whole historical 10 s pass; actual experiment uses 1 s probe",
        "rounds": round_meta,
        "clean_transitions": CLEAN_PAIRS,
        "all_transitions": ALL_PAIRS,
        "clean_note": "default operator only: p1->p2, p2->p3, p5->p6; p4 used --variants-jsonl and is excluded",
        "conditional_next_pass_gain": {},
        "diversity_given_zero_probe_gain": {},
        "sum_g_given_zero_probe_gain_and_div4": {},
        "top_quartile_rule_backtest": {},
    }
    for label, pairs in (("clean", CLEAN_PAIRS), ("all", ALL_PAIRS)):
        ev["conditional_next_pass_gain"][label] = {
            "probe_gain_0": cond(rounds, pairs, 0),
            "probe_gain_1": cond(rounds, pairs, 1),
            "probe_gain_2": cond(rounds, pairs, 2),
            "probe_gain_3plus": cond(rounds, pairs, 3),
        }
        ev["diversity_given_zero_probe_gain"][label] = diversity_zero(rounds, pairs)
        ev["sum_g_given_zero_probe_gain_and_div4"][label] = sum_g_zero_div4(rounds, pairs)
        ev["top_quartile_rule_backtest"][label] = top_quartile_backtest(rounds, pairs)

    ev["decision"] = {
        "probe_gain": "primary key, larger first (gain = -d)",
        "diversity": "secondary key, number of rb/mx/hc/beam families with g>0, larger first",
        "capped_sum_g": f"tertiary key, min(sum of the four g, {SUM_G_CAP}), larger first",
        "tie_break": "sha256(id) ascending (constant, independent of outcomes)",
        "selection": "top N/4 by that order; fixed K = 6 (dev) / 25 (holdout)",
        "cap_rationale": "zero-gain, div=4 historical rate rises to ~7% at sum_g 300-699 then falls to 1.5% at >=1000; cap at 500 keeps candidate volume a tie-breaker only",
        "historical_mean_cohort24_lift": round(
            sum(x["cohort24_lift"] for x in ev["top_quartile_rule_backtest"]["clean"]) / len(CLEAN_PAIRS), 3),
        "historical_mean_cohort24_lift_all": round(
            sum(x["cohort24_lift"] for x in ev["top_quartile_rule_backtest"]["all"]) / len(ALL_PAIRS), 3),
    }
    OUT.write_text(json.dumps(ev, indent=2) + "\n")
    print(json.dumps({
        "conditional": ev["conditional_next_pass_gain"]["clean"],
        "diversity": ev["diversity_given_zero_probe_gain"]["clean"],
        "backtest": ev["top_quartile_rule_backtest"]["clean"],
        "decision": ev["decision"],
    }, indent=2))


if __name__ == "__main__":
    main()
