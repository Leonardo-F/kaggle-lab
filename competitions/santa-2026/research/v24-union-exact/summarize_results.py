#!/usr/bin/env python3
"""v24 union-exact / collect all probe JSONs into one ledger + summary.

Reads every `*.json` in experiments/v24-union-exact/ that looks like a
union_exact report (has top-level "puzzles" and "baseline"), extracts one row
per (id, stage), and writes:

  - experiments/v24-union-exact/ledger.csv
  - experiments/v24-union-exact/summary.json

Usage (from competitions/santa-2026/):
    python research/v24-union-exact/summarize_results.py
"""
from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path

HERE = Path(__file__).resolve()
ROOT = HERE.parents[2]  # competitions/santa-2026

FIELDS = [
    "id",
    "stage",
    "source_file",
    "baseline_len",
    "baseline_S",
    "universe_size",
    "n_x",
    "n_z",
    "n_constraints",
    "n_free_values",
    "n_forced_values",
    "status",
    "objective",
    "bound",
    "gap",
    "nodes",
    "solve_s",
    "total_s",
    "result",
    "improved",
    "delta",
    "selected",
    "proved_no_strict_improvement",
    "extraction_error",
    "universe_note",
]


def stage_row(pid, entry, stage, res, fname):
    return {
        "id": pid,
        "stage": stage,
        "source_file": fname,
        "baseline_len": entry.get("baseline_len"),
        "baseline_S": entry.get("baseline_S"),
        "universe_size": res.get("universe_size"),
        "n_x": res.get("n_x"),
        "n_z": res.get("n_z"),
        "n_constraints": res.get("n_constraints"),
        "n_free_values": res.get("n_free_values"),
        "n_forced_values": res.get("n_forced_values"),
        "status": res.get("status", res.get("result")),
        "objective": res.get("objective"),
        "bound": res.get("bound"),
        "gap": res.get("gap"),
        "nodes": res.get("nodes"),
        "solve_s": res.get("solve_s"),
        "total_s": res.get("total_s"),
        "result": res.get("result"),
        "improved": res.get("improved"),
        "delta": res.get("delta"),
        "selected": res.get("selected"),
        "proved_no_strict_improvement": res.get("proved_no_strict_improvement"),
        "extraction_error": res.get("extraction_error"),
        "universe_note": None,
    }


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--dir", default=str(ROOT / "experiments" / "v24-union-exact"))
    args = ap.parse_args()
    d = Path(args.dir)
    files = sorted(d.glob("*.json"))
    rows = []
    report_files = []
    accepted = {}
    for f in files:
        try:
            j = json.loads(f.read_text())
        except Exception:  # noqa: BLE001
            continue
        if not (isinstance(j, dict) and "puzzles" in j and "config" in j and "inputs" in j):
            continue
        report_files.append(f.name)
        for pid, entry in j["puzzles"].items():
            for stage, res in entry.get("stages", {}).items():
                r = stage_row(pid, entry, stage, res, f.name)
                if stage == "union":
                    r["universe_note"] = ",".join(
                        f"{p.get('source')}:{p.get('index')}" for p in res.get("parents", [])
                    ) or None
                rows.append(r)
            if entry.get("accepted"):
                accepted[pid] = entry["accepted"]
    rows.sort(key=lambda r: (r["id"], r["stage"], r["source_file"]))
    ledger = d / "ledger.csv"
    with open(ledger, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=FIELDS)
        w.writeheader()
        w.writerows(rows)
    summary = {
        "report_files": report_files,
        "n_rows": len(rows),
        "ids": sorted(set(r["id"] for r in rows)),
        "stages": sorted(set(r["stage"] for r in rows)),
        "accepted": accepted,
        "proved_no_strict_improvement": sorted(
            set(r["id"] for r in rows if r.get("proved_no_strict_improvement"))
        ),
        "proved_no_strict_improvement_core": sorted(
            set(r["id"] for r in rows if r["stage"] == "core" and r.get("proved_no_strict_improvement"))
        ),
        "proved_no_strict_improvement_union": sorted(
            set(r["id"] for r in rows if r["stage"] == "union" and r.get("proved_no_strict_improvement"))
        ),
        "timeouts": sorted(
            set(f"{r['id']}:{r['source_file']}" for r in rows if r.get("status") == "time_limit")
        ),
        "any_improved": sorted(
            set(r["id"] for r in rows if r.get("improved") is True)
        ),
    }
    (d / "summary.json").write_text(json.dumps(summary, indent=2) + "\n")
    print(f"wrote {ledger} ({len(rows)} rows)")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    raise SystemExit(main())
