#!/usr/bin/env python3
"""Analyze the V18 P1 1,000-puzzle expansion and write tracked evidence.

Run after ``run_full.py`` completed and both full outputs were independently
replayed into ``experiments/v18-p1/full/full-{A,B}.{python,bigint}.json``::

    python research/v18-p1/analyze_full.py
"""

from __future__ import annotations

import csv
import hashlib
import json
import shutil
import sys
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
EXP = ROOT / "experiments" / "v18-p1" / "full"
OUT = ROOT / "docs" / "reports" / "v18-p1"
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "research" / "joint-search"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from algorithms.common import unpack  # noqa: E402
from algorithms.cone_graph import graph  # noqa: E402
from analyze import format_float, hub_usage  # noqa: E402
from cohorts import STRATA  # noqa: E402
from run_batch import stratum_of  # noqa: E402


def read(path: Path):
    return json.loads(path.read_text())


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main() -> None:
    rows = list(csv.DictReader((ROOT / "data" / "puzzles.csv").open(newline="")))
    assert len(rows) == 1000
    A_recs = {r["id"]: r for r in read(EXP / "full-A.json")}
    B_recs = {r["id"]: r for r in read(EXP / "full-B.json")}
    assert set(A_recs) == set(B_recs) == {r["id"] for r in rows}
    records = {}
    with (EXP / "records.jsonl").open() as f:
        for line in f:
            if line.strip():
                rec = json.loads(line)
                records[(rec["arm"], rec["id"])] = rec
    assert all((arm, r["id"]) in records for arm in ("A", "B") for r in rows)

    validations = {}
    for arm in ("A", "B"):
        py = read(EXP / f"full-{arm}.python.json")
        bi = read(EXP / f"full-{arm}.bigint.json")
        assert py["puzzles"] == py["validated"] == 1000
        assert all(bi[k] == v for k, v in py.items())
        assert py["submission_sha256"] == sha(EXP / f"full-{arm}.csv")
        validations[arm] = {"python": py, "bigint": bi}

    A = validations["A"]["python"]
    B = validations["B"]["python"]
    a_steps = {r["id"]: A_recs[r["id"]]["steps"] for r in rows}
    b_steps = {r["id"]: B_recs[r["id"]]["steps"] for r in rows}
    b_first = {r["id"]: B_recs[r["id"]]["candidate_records"][0]["steps"] for r in rows}
    ab_min = {r["id"]: min(a_steps[r["id"]], b_steps[r["id"]]) for r in rows}

    net = wins = ties = losses = 0
    for r in rows:
        d = a_steps[r["id"]] - b_steps[r["id"]]
        net += d
        wins += d > 0
        ties += d == 0
        losses += d < 0

    single_net = single_wins = single_ties = single_losses = 0
    for r in rows:
        d = a_steps[r["id"]] - b_first[r["id"]]
        single_net += d
        single_wins += d > 0
        single_ties += d == 0
        single_losses += d < 0

    by_stratum = {}
    for s in STRATA:
        ids = [r["id"] for r in rows if stratum_of(r) == s]
        by_stratum[s] = {
            "n": len(ids),
            "A": sum(a_steps[k] for k in ids),
            "B": sum(b_steps[k] for k in ids),
            "net_A_minus_B": sum(a_steps[k] - b_steps[k] for k in ids),
            "wins": sum(b_steps[k] < a_steps[k] for k in ids),
            "ties": sum(b_steps[k] == a_steps[k] for k in ids),
            "losses": sum(b_steps[k] > a_steps[k] for k in ids),
            "A_minus_B_first": sum(a_steps[k] - b_first[k] for k in ids),
        }

    for name, data in (("A", A_recs), ("B", B_recs)):
        assert all(data[r["id"]]["status"] == "success" for r in rows)
        assert all(data[r["id"]]["steps"] == len(data[r["id"]]["program"]) for r in rows)

    selected_cfg = Counter(B_recs[r["id"]]["selected_config"] for r in rows)
    hub_records = []
    reuse = []
    for r in rows:
        b = B_recs[r["id"]]
        hubs = b["candidate"]["hubs"]
        if hubs:
            reuse.append(hub_usage(r, b["program"], hubs))
            group_sizes = []
            for hub in hubs:
                for item in b["hub_record"]["observed"]:
                    if item["hub"] == hub:
                        group_sizes.append(item["covered_n"])
                        break
            hub_records.append((r["id"], hubs, group_sizes, reuse[-1]))
        else:
            reuse.append(0)

    # Build the roadmap rows for the full set using the same chain rules.
    from analyze import build_rows

    all_rows, _ = build_rows("full", rows, A_recs, B_recs)
    for row in all_rows:
        row["run_id"] = "v18-p1-full"

    metrics = []
    for r in rows:
        pid = r["id"]
        b = B_recs[pid]
        hubs = b["candidate"]["hubs"]
        group_sizes = []
        for hub in hubs:
            for item in b["hub_record"]["observed"]:
                if item["hub"] == hub:
                    group_sizes.append(item["covered_n"])
                    break
        metrics.append({
            "split": "full", "id": pid, "stratum": stratum_of(r),
            "A_steps": a_steps[pid], "B_steps": b_steps[pid],
            "A_minus_B": a_steps[pid] - b_steps[pid],
            "outcome": "win" if b_steps[pid] < a_steps[pid] else "tie" if b_steps[pid] == a_steps[pid] else "loss",
            "B_selected_config": b["selected_config"],
            "B_first_steps": b_first[pid],
            "B_hubs": "+".join(map(str, hubs)),
            "B_declared_group_sizes": "+".join(map(str, group_sizes)),
            "B_hub_reuse_targets": hub_usage(r, b["program"], hubs),
            "A_program_sha256": A_recs[pid]["program_sha256"],
            "B_program_sha256": b["program_sha256"],
            "A_cpu_seconds": format_float(A_recs[pid]["cpu_seconds"]),
            "B_cpu_seconds": format_float(b["cpu_seconds"]),
            "A_wall_seconds": format_float(A_recs[pid]["wall_seconds"]),
            "B_wall_seconds": format_float(b["wall_seconds"]),
            "status_A": A_recs[pid]["status"], "status_B": b["status"],
        })

    total_cpu_a = round(sum(A_recs[r["id"]]["cpu_seconds"] for r in rows), 6)
    total_cpu_b = round(sum(B_recs[r["id"]]["cpu_seconds"] for r in rows), 6)
    total_wall_a = round(sum(A_recs[r["id"]]["wall_seconds"] for r in rows), 6)
    total_wall_b = round(sum(B_recs[r["id"]]["wall_seconds"] for r in rows), 6)
    summary = {
        "experiment": "V18 P1 full 1,000-puzzle expansion",
        "run_id": "v18-p1-full",
        "route": "R: from-puzzle raw construction only",
        "cohort": "official 1,000 puzzles (data/puzzles.csv)",
        "puzzles_sha256": "b0c70d849eca078a0e1cf9a4f7b47fd40b7435663f6f84de6725f84724500428",
        "frozen_full": {
            "path": "research/v18-p1/frozen-full.json",
            "sha256": sha(ROOT / "research" / "v18-p1" / "frozen-full.json"),
            "parent_small_frozen_sha256": "623b1529639f64c6f86ceb9eea58f112ac93d9fd88495430aa490d40bc08ccad",
        },
        "results": {
            "A": {
                "n": 1000, "validated": 1000, "steps": A["score"],
                "max_steps": A["max_steps"], "submission_sha256": A["submission_sha256"],
                "cpu_seconds": total_cpu_a, "wall_seconds": total_wall_a,
                "max_puzzle_cpu_seconds": max(A_recs[r["id"]]["cpu_seconds"] for r in rows),
            },
            "B": {
                "n": 1000, "validated": 1000, "steps": B["score"],
                "max_steps": B["max_steps"], "submission_sha256": B["submission_sha256"],
                "cpu_seconds": total_cpu_b, "wall_seconds": total_wall_b,
                "max_puzzle_cpu_seconds": max(B_recs[r["id"]]["cpu_seconds"] for r in rows),
                "selected_config_counts": dict(selected_cfg),
                "hub_constructions": len(hub_records),
                "hub_reuse_histogram": dict(sorted(Counter(reuse).items())),
            },
            "paired": {"net_A_minus_B": net, "wins": wins, "ties": ties, "losses": losses},
            "B_first_candidate": {
                "steps": sum(b_first.values()), "net_A_minus_B": single_net,
                "wins": single_wins, "ties": single_ties, "losses": single_losses,
            },
            "A_B_choose_shortest": {
                "steps": sum(ab_min.values()),
                "net_A_minus_min": sum(a_steps.values()) - sum(ab_min.values()),
                "wins": sum(ab_min[r["id"]] < a_steps[r["id"]] for r in rows),
                "note": "diagnostic only; requires both arms and both CPU costs",
            },
            "by_stratum": by_stratum,
            "gate": {
                "net_ge_6": net >= 6,
                "wins_ge_3": wins >= 3,
                "legal_1000": A["validated"] == B["validated"] == 1000,
                "no_failures": all(A_recs[r["id"]]["status"] == "success" and
                                   B_recs[r["id"]]["status"] == "success" for r in rows),
            },
            "cpu_efficiency": {
                "B_net_per_100_cpu_seconds_vs_A": round(net / total_cpu_b * 100, 3),
                "A_and_B_net_per_100_cpu_seconds": round(net / (total_cpu_a + total_cpu_b) * 100, 3),
            },
        },
        "validations": {
            "A": validations["A"], "B": validations["B"],
        },
    }
    summary["results"]["gate"]["pass"] = all(summary["results"]["gate"].values())

    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "validation").mkdir(exist_ok=True)
    for arm in ("A", "B"):
        for suffix in ("python", "bigint"):
            shutil.copyfile(EXP / f"full-{arm}.{suffix}.json", OUT / "validation" / f"full-{arm}.{suffix}.json")
    with (OUT / "full-rows.csv").open("w", newline="") as f:
        writer = csv.DictWriter(f, list(all_rows[0]))
        writer.writeheader()
        writer.writerows(all_rows)
    with (OUT / "full-metrics.csv").open("w", newline="") as f:
        writer = csv.DictWriter(f, list(metrics[0]))
        writer.writeheader()
        writer.writerows(metrics)
    (OUT / "full-summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2, sort_keys=True) + "\n")
    print(json.dumps({k: summary["results"][k] for k in ("A", "B", "paired", "B_first_candidate",
                                                         "A_B_choose_shortest", "by_stratum", "gate",
                                                         "cpu_efficiency")},
                     ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
