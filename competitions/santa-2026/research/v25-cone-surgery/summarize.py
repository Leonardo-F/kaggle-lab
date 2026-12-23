#!/usr/bin/env python3
"""v25 / cone-surgery: aggregate all result files into summary.json + ledger.csv.

Usage (from competitions/santa-2026/):
    python research/v25-cone-surgery/summarize.py
"""
from __future__ import annotations

import csv
import hashlib
import json
from collections import Counter
from pathlib import Path

EXP = Path("experiments/v25-cone-surgery")
OUT = EXP / "summary.json"
LEDGER = EXP / "ledger.csv"

IDS = ["scored_0729", "scored_0610", "scored_0771", "scored_0218", "scored_0269"]


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def load(name):
    p = EXP / name
    return json.loads(p.read_text()) if p.exists() else None


def main():
    survey = load("cone-survey.json")
    screen = load("screen-5-all.json")
    tw = {
        1: load("twostep-singles-5-v2.json"),
        2: load("twostep-pairs-5.json"),
        3: load("twostep-triples-5.json"),
    }
    local5 = load("local-scan-5.json")
    local_sizes = load("local-scan-sizes-5.json")
    atoms = {e: load(f"atoms-0729-tri-e{e}.json") for e in (1, 2)}
    mini = load("mini-batch-5.json")
    selftest = load("self-test/self-test.json")

    # frontier only for gap ranking
    ledger = {}
    try:
        for r in csv.DictReader(open("/tmp/frontier/frontier_ledger.csv")):
            ledger[r["id"]] = r
    except FileNotFoundError:
        pass

    summary = {
        "inputs": {
            "puzzles": "data/puzzles.csv",
            "puzzles_sha256": sha("data/puzzles.csv"),
            "baseline": "experiments/v23-next/merged-v23-best-131410.csv",
            "baseline_sha256": sha("experiments/v23-next/merged-v23-best-131410.csv"),
            "frontier_ledger": "/tmp/frontier/frontier_ledger.csv",
            "frontier_ledger_sha256": sha("/tmp/frontier/frontier_ledger.csv") if Path("/tmp/frontier/frontier_ledger.csv").exists() else None,
            "frontier_usage": "ranking only; never read programs",
        },
        "puzzles": {},
    }
    rows = []

    for pid in IDS:
        sv = survey["puzzles"][pid]
        sc = screen["puzzles"][pid]
        row = {
            "id": pid,
            "frontier_steps": int(ledger[pid]["steps"]) if pid in ledger else None,
            "gap": (sv["n_values"] - int(ledger[pid]["steps"])) if pid in ledger else None,
            "n_values_S": sv["n_values"],
            "n_targets": sv["n_target_nodes"],
            "max_cone_size": sv["max_cone_size"],
        }
        e = {
            "n_values": sv["n_values"],
            "n_targets": sv["n_target_nodes"],
            "gap": row["gap"],
            "max_cone_size": sv["max_cone_size"],
            "direct_screen": {"candidates": len(sc["candidates"]), "hits_equal_length": len(sc["direct_hits"])},
            "twostep": {},
            "local_milp": {},
        }
        for size, res in tw.items():
            if res is None:
                continue
            arr = res["puzzles"][pid]["results"]
            e["twostep"][str(size)] = {
                "tested": len(arr),
                "strict_hits": sum(1 for c in arr if c["strict_hit"]),
                "cost_nonnull": sum(1 for c in arr if c["two_step_cost"] is not None),
                "saving_hist": dict(Counter(str(c["two_step_saving"]) for c in arr)),
            }
            row[f"twostep_{size}_tested"] = len(arr)
            row[f"twostep_{size}_hits"] = sum(1 for c in arr if c["strict_hit"])

        # local MILP: top-6 scan + size scan
        lm_cases = []
        if local5 is not None:
            lm_cases += local5["cases"].get(pid, [])
        if local_sizes is not None:
            lm_cases += [c for c in local_sizes["cases"].get(pid, []) if c.get("size") != 3]
            # triples already covered by the top-6 scan (top by cone size); add only if not duplicate T
            seen_T = {tuple(c["T"]) for c in local5["cases"].get(pid, [])} if local5 else set()
            lm_cases += [c for c in local_sizes["cases"].get(pid, []) if c.get("size") == 3 and tuple(c["T"]) not in seen_T]
        e["local_milp"] = {
            "cases": len(lm_cases),
            "optimal": sum(1 for c in lm_cases if c.get("status") == "optimal"),
            "strict_hits": sum(1 for c in lm_cases if c.get("improved")),
            "optimal_eq_cone": sum(
                1 for c in lm_cases if c.get("status") == "optimal" and c.get("objective") == c.get("cone_size")
            ),
            "cone_sizes": sorted(c["cone_size"] for c in lm_cases),
            "solve_s_sum": round(sum(c.get("solve_s", 0.0) for c in lm_cases), 2),
            "pool_s_sum": round(sum(c.get("pool_s", 0.0) for c in lm_cases), 2),
        }
        row["local_milp_cases"] = len(lm_cases)
        row["local_milp_strict_hits"] = e["local_milp"]["strict_hits"]
        row["local_milp_optimal_eq_cone"] = e["local_milp"]["optimal_eq_cone"]

        if mini and pid in mini["cases"]:
            cs = mini["cases"][pid]
            e["mini_v21"] = {
                "cases": len(cs),
                "improved": sum(1 for c in cs if c.get("improved")),
                "detail": [
                    {k: c.get(k) for k in ("kind", "T", "input_len", "out_len", "improved", "leaves", "error")}
                    for c in cs
                ],
            }
            row["mini_cases"] = len(cs)
            row["mini_improved"] = e["mini_v21"]["improved"]
        e["accepted"] = None
        summary["puzzles"][pid] = e
        rows.append(row)

    # atoms detail
    summary["local_atoms_0729_top_triple"] = {
        "T": [193103735206698863, 241512523431645633, 764650928919770520],
        "cone_size": 22,
        "rounds": [
            {"P": 92, "source": "local_milp.py (atoms=False model)", "objective": 22.0, "status": "optimal", "solve_s": 0.259},
        ],
        "e1": None,
        "e2": None,
    }
    for ek, key in ((1, "e1"), (2, "e2")):
        a = atoms.get(ek)
        if a:
            summary["local_atoms_0729_top_triple"][key] = {
                "P_rounds": a["universe"]["P_rounds"],
                "n_atoms": a["universe"]["n_atoms"],
                "n_need": a["universe"]["n_need"],
                "nx": a["model"]["nx"],
                "nz": a["model"]["nz"],
                "status": a["status"],
                "objective": a.get("objective"),
                "solve_s": a["solve_s"],
                "added_values": a.get("added_values"),
                "removed_values": a.get("removed_values"),
                "proved_no_strict_improvement": a.get("proved_no_strict_improvement"),
            }

    summary["totals"] = {
        "puzzles": len(IDS),
        "direct_candidates": sum(v["direct_screen"]["candidates"] for v in summary["puzzles"].values()),
        "direct_equal_length_hits": sum(v["direct_screen"]["hits_equal_length"] for v in summary["puzzles"].values()),
        "twostep_tested": sum(c["tested"] for v in summary["puzzles"].values() for c in v["twostep"].values()),
        "twostep_strict_hits": sum(c["strict_hits"] for v in summary["puzzles"].values() for c in v["twostep"].values()),
        "local_milp_cases": sum(v["local_milp"]["cases"] for v in summary["puzzles"].values()),
        "local_milp_strict_hits": sum(v["local_milp"]["strict_hits"] for v in summary["puzzles"].values()),
        "local_milp_proved_optimal_eq_cone": sum(v["local_milp"]["optimal_eq_cone"] for v in summary["puzzles"].values()),
        "mini_cases": sum(v.get("mini_v21", {}).get("cases", 0) for v in summary["puzzles"].values()),
        "mini_improved": sum(v.get("mini_v21", {}).get("improved", 0) for v in summary["puzzles"].values()),
        "accepted": 0,
        "strict_improvements": 0,
    }
    summary["self_test"] = None
    if selftest:
        summary["self_test"] = {
            "ok": selftest.get("ok"),
            "coupling_ok": selftest.get("coupling_ok"),
            "baseline_n": selftest.get("baseline", {}).get("n"),
            "candidate_n": selftest.get("candidate", {}).get("n"),
            "delta": selftest.get("candidate", {}).get("delta"),
            "verify_improved": json.loads(selftest["validation"]["verify_improved_stdout"]),
            "replay_improved": json.loads(selftest["validation"]["replay_improved_stdout"]),
        }

    OUT.write_text(json.dumps(summary, indent=2) + "\n")
    with open(LEDGER, "w", newline="") as f:
        fields = [
            "id", "frontier_steps", "gap", "n_values_S", "n_targets", "max_cone_size",
            "twostep_1_tested", "twostep_1_hits", "twostep_2_tested", "twostep_2_hits",
            "twostep_3_tested", "twostep_3_hits", "local_milp_cases", "local_milp_strict_hits",
            "local_milp_optimal_eq_cone", "mini_cases", "mini_improved",
        ]
        w = csv.DictWriter(f, fieldnames=fields, extrasaction="ignore")
        w.writeheader()
        for r in rows:
            w.writerow(r)
    print(json.dumps(summary["totals"], indent=2))
    print("wrote", OUT, LEDGER)


if __name__ == "__main__":
    main()
