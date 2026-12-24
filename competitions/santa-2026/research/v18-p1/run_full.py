#!/usr/bin/env python3
"""Run the frozen V18 P1 A/B comparison on all 1,000 official puzzles.

This is the expansion explicitly authorized after both 24-puzzle batches
passed.  It reuses the frozen A/B constructors and shared-hub rule without
changing any parameter.  The one scaled budget is 7,500 CPU seconds per arm
(180 CPU seconds per 24-puzzle batch, proportionally) plus the same 20 s
per-puzzle cap.  Runs are single-process and alternate A/B by official row.

Progress is appended to ``records.jsonl`` after each puzzle so an interrupted
run can resume with the same command.  Completion writes full A/B CSVs and a
summary.  Run from ``competitions/santa-2026``.
"""

from __future__ import annotations

import argparse
import csv
import json
import os
import sys
import time
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(ROOT / "src"))

from run_batch import (  # noqa: E402
    ARM_CONFIG,
    BLOOM_ARGS,
    program_sha,
    run_A,
    run_B,
    sha,
    snapshot,
    stratum_of,
    write_csv,
)
from cohorts import STRATA  # noqa: E402

FULL_FROZEN = ROOT / "research" / "v18-p1" / "frozen-full.json"


def load_records(path: Path) -> dict[tuple[str, str], dict]:
    done: dict[tuple[str, str], dict] = {}
    if not path.exists():
        return done
    with path.open() as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            rec = json.loads(line)
            key = (rec["arm"], rec["id"])
            if key in done:
                raise ValueError(f"duplicate record: {key}")
            done[key] = rec
    return done


def summarize(rows, records):
    out = {}
    for arm in ("A", "B"):
        recs = [records[(arm, r["id"])] for r in rows if (arm, r["id"]) in records]
        success = [r for r in recs if r["status"] == "success" and r["program"] is not None]
        out[arm] = {
            "n": len(recs),
            "valid": len(success),
            "steps": sum(r["steps"] for r in success) if len(success) == len(rows) else None,
            "max_steps": max((r["steps"] for r in success), default=None),
            "cpu_seconds": round(sum(r["cpu_seconds"] for r in recs), 6),
            "wall_seconds": round(sum(r["wall_seconds"] for r in recs), 6),
            "max_puzzle_cpu_seconds": max((r["cpu_seconds"] for r in recs), default=None),
            "by_stratum": {
                s: {
                    "n": sum(1 for r in success if r["stratum"] == s),
                    "steps": sum(r["steps"] for r in success if r["stratum"] == s),
                }
                for s in STRATA
            },
        }
    if all((arm, r["id"]) in records for arm in ("A", "B") for r in rows):
        A = {r["id"]: records[("A", r["id"])] for r in rows}
        B = {r["id"]: records[("B", r["id"])] for r in rows}
        net = wins = ties = losses = 0
        for r in rows:
            k = r["id"]
            d = A[k]["steps"] - B[k]["steps"]
            net += d
            wins += d > 0
            ties += d == 0
            losses += d < 0
        out["paired"] = {"net_A_minus_B": net, "wins": wins, "ties": ties, "losses": losses}
        b_first = sum(records[("B", r["id"])]["candidate_records"][0]["steps"] for r in rows)
        out["B_first_candidate_steps"] = b_first
        out["B_first_candidate_net"] = out["A"]["steps"] - b_first
        out["gate"] = {
            "net_ge_6": net >= 6,
            "wins_ge_3": wins >= 3,
            "legal_1000": out["A"]["valid"] == 1000 and out["B"]["valid"] == 1000,
            "no_failures": all(records[(arm, r["id"])]["status"] == "success"
                               for arm in ("A", "B") for r in rows),
        }
        out["gate"]["pass"] = all(out["gate"].values())
    return out


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--puzzles", type=Path, default=ROOT / "data" / "puzzles.csv")
    parser.add_argument("--out", type=Path, default=ROOT / "experiments" / "v18-p1" / "full")
    parser.add_argument("--tools", type=Path, default=ROOT / "experiments/v18-p1/tools")
    parser.add_argument("--bloom", type=Path, default=ROOT / "experiments/native-current/bloom")
    parser.add_argument("--frozen-full", type=Path, default=FULL_FROZEN)
    parser.add_argument("--puzzle-cpu-cap", type=float, default=20.0)
    parser.add_argument("--batch-cpu-cap", type=float, default=7500.0)
    parser.add_argument("--call-timeout", type=float, default=25.0)
    parser.add_argument("--proposal-timeout", type=float, default=20.0)
    parser.add_argument("--limit", type=int, default=0, help="debug-only prefix limit; 0 = all 1000")
    args = parser.parse_args()

    frozen = json.loads(args.frozen_full.read_text())
    if sha(args.puzzles) != frozen["data"]["sha256"]:
        raise ValueError("puzzles.csv SHA-256 does not match frozen-full.json")
    for name, cfg in ARM_CONFIG.items():
        exp = frozen["raw_config"][name]
        if cfg["seed"] != exp["seed"] or cfg["params"] != exp["params"]:
            raise ValueError(f"raw config mismatch: {name}")
        if sha(args.tools / cfg["tool"]) != frozen["tools"][cfg["tool"]]["sha256"]:
            raise ValueError(f"tool hash mismatch: {cfg['tool']}")
    if sha(args.bloom) != frozen["bloom"]["sha256"]:
        raise ValueError("bloom hash mismatch")
    sidecar = args.frozen_full.with_suffix(".sha256")
    if not sidecar.exists() or sha(args.frozen_full) != sidecar.read_text().strip():
        raise ValueError("frozen-full.json sidecar SHA-256 mismatch")
    if sha(ROOT / "research/v18-p1/frozen.json") != frozen["parent_frozen"]["sha256"]:
        raise ValueError("parent frozen.json hash mismatch")

    with args.puzzles.open(newline="") as f:
        rows = list(csv.DictReader(f))
    if len(rows) != 1000:
        raise ValueError("expected 1000 official puzzle rows")
    if args.limit:
        rows = rows[:args.limit]
    args.out.mkdir(parents=True, exist_ok=True)
    progress_path = args.out / "records.jsonl"
    records = load_records(progress_path)
    if records:
        print(f"resume: {len(records)} records", flush=True)

    used = {a: sum(r["cpu_seconds"] for r in records.values() if r["arm"] == a) for a in ("A", "B")}
    started = time.monotonic()
    for index, row in enumerate(rows):
        order = ["A", "B"] if index % 2 == 0 else ["B", "A"]
        for arm in order:
            key = (arm, row["id"])
            if key in records:
                continue
            if used[arm] >= args.batch_cpu_cap:
                raise RuntimeError(f"{arm} batch CPU cap reached at {used[arm]:.3f}")
            cfg = ARM_CONFIG[stratum_of(row)]
            tag = f"{index + 1}/{len(rows)} {row['id']} {arm}"
            print(f"[start] {tag} order={order}", flush=True)
            t0, w0 = snapshot()
            if arm == "A":
                result = run_A(row, cfg, args.tools, args.call_timeout)
            else:
                result = run_B(row, cfg, args.tools, args.bloom,
                               args.call_timeout, args.proposal_timeout)
            cpu, wall = snapshot()
            elapsed_cpu = cpu - t0
            elapsed_wall = wall - w0
            used[arm] += elapsed_cpu
            status = result.get("status", "success")
            if result.get("program") is None:
                status = "failed"
            if elapsed_cpu > args.puzzle_cpu_cap:
                status = "failed_cpu_cap"
            rec = {
                "id": row["id"],
                "stratum": stratum_of(row),
                "arm": arm,
                "split": "full",
                "cohort_index": index,
                "order": order,
                "position": order.index(arm) + 1,
                "status": status,
                "source": result.get("source"),
                "steps": len(result["program"]) if result.get("program") is not None else None,
                "program_sha256": program_sha(result["program"]) if result.get("program") is not None else None,
                "cpu_seconds": round(elapsed_cpu, 6),
                "wall_seconds": round(elapsed_wall, 6),
                "puzzle_cpu_cap": args.puzzle_cpu_cap,
                "candidate": result.get("candidate"),
                "candidate_records": result.get("candidate_records"),
                "hub_record": result.get("hub_record"),
                "proposal_cpu_seconds": result.get("proposal_cpu_seconds"),
                "selected_config": result.get("selected_config"),
                "program": result.get("program"),
            }
            records[key] = rec
            with progress_path.open("a") as f:
                f.write(json.dumps(rec, ensure_ascii=False, sort_keys=True) + "\n")
                f.flush()
                os.fsync(f.fileno())
            print(f"[done]  {tag} steps={rec['steps']} cpu={rec['cpu_seconds']:.3f}s "
                  f"wall={rec['wall_seconds']:.3f}s source={rec['source']}", flush=True)

    complete = all((arm, r["id"]) in records for arm in ("A", "B") for r in rows)
    summary = {
        "experiment": "V18 P1 full 1,000-puzzle expansion",
        "frozen_full_sha256": sha(FULL_FROZEN),
        "puzzles_sha256": frozen["data"]["sha256"],
        "n": len(rows),
        "complete": complete,
        "budgets": frozen["budgets"],
        "tools": frozen["tools"],
        "bloom": frozen["bloom"],
        "results": summarize(rows, records),
    }
    (args.out / "summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2, sort_keys=True) + "\n")
    if complete:
        for arm in ("A", "B"):
            rows_arm = [records[(arm, r["id"])] for r in rows]
            if all(r["program"] is not None for r in rows_arm):
                write_csv(args.out / f"full-{arm}.csv", rows_arm)
        (args.out / "full-A.json").write_text(json.dumps([records[("A", r["id"])] for r in rows],
                                                        ensure_ascii=False, indent=2, sort_keys=True) + "\n")
        (args.out / "full-B.json").write_text(json.dumps([records[("B", r["id"])] for r in rows],
                                                        ensure_ascii=False, indent=2, sort_keys=True) + "\n")
        print(json.dumps(summary["results"], ensure_ascii=False, indent=2), flush=True)
    print(f"complete={complete} records={len(records)} wall={time.monotonic() - started:.1f}s", flush=True)


if __name__ == "__main__":
    main()
