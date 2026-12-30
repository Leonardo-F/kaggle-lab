#!/usr/bin/env python3
"""Dual-replay the four v23 signal CSVs (A-zero, B-zero, after-A, after-B).

For each CSV we run, on the frozen ``subset_puzzles.csv``:
  * ``python3 src/verify.py subset_puzzles.csv <csv>``
  * ``node research/joint-search/replay.cjs subset_puzzles.csv <csv>``
and store both JSON receipts in ``research/v23-next/signal/receipts/``.
Both must report 100 puzzles / 100 validated and agree on every shared field.
"""
from __future__ import annotations

import csv
import hashlib
import json
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
EXP = ROOT / "experiments" / "v23-next" / "signal"
SUBSET = HERE / "subset_puzzles.csv"
RECEIPTS = HERE / "receipts"


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def csv_len_sum(path: Path) -> int:
    return sum(len(json.loads(r["program"]))
               for r in csv.DictReader(open(path, newline="")))


def validate(name: str, csv_path: Path):
    py_out = subprocess.check_output(
        [sys.executable, str(ROOT / "src" / "verify.py"), str(SUBSET), str(csv_path)],
        text=True)
    js_out = subprocess.check_output(
        ["node", str(ROOT / "research" / "joint-search" / "replay.cjs"),
         str(SUBSET), str(csv_path)], text=True)
    py = json.loads(py_out)
    js = json.loads(js_out)
    (RECEIPTS / f"{name}.python.json").write_text(json.dumps(py, indent=2) + "\n")
    (RECEIPTS / f"{name}.bigint.json").write_text(json.dumps(js, indent=2) + "\n")

    n_rows = sum(1 for _ in csv.DictReader(open(SUBSET, newline="")))
    shared_eq = all(js.get(k) == v for k, v in py.items())
    score_ok = py.get("score") == csv_len_sum(csv_path)
    ok = (py.get("puzzles") == n_rows and py.get("validated") == n_rows and
          js.get("puzzles") == n_rows and js.get("validated") == n_rows and
          shared_eq and score_ok)
    return dict(
        name=name,
        csv=str(csv_path.relative_to(ROOT)),
        csv_sha256=sha256_file(csv_path),
        python=py,
        bigint=js,
        shared_fields_equal=bool(shared_eq),
        score_matches_csv_length_sum=bool(score_ok),
        ok=bool(ok),
    )


def main():
    RECEIPTS.mkdir(parents=True, exist_ok=True)
    targets = [
        ("A-zero", EXP / "input-A.csv"),
        ("B-zero", EXP / "B-zero.csv"),
        ("A-after", EXP / "after-A.csv"),
        ("B-after", EXP / "after-B.csv"),
    ]
    out = {
        "validated_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "subset_puzzles": str(SUBSET.relative_to(ROOT)),
        "subset_puzzles_sha256": sha256_file(SUBSET),
        "verify_py_sha256": sha256_file(ROOT / "src" / "verify.py"),
        "replay_cjs_sha256": sha256_file(ROOT / "research" / "joint-search" / "replay.cjs"),
        "results": [],
    }
    for name, path in targets:
        r = validate(name, path)
        out["results"].append(r)
        print(name, "ok", r["ok"], "score", r["python"].get("score"),
              "validated", r["python"].get("validated"), "/", r["bigint"].get("validated"),
              "equal", r["shared_fields_equal"], flush=True)
    out["all_ok"] = all(r["ok"] for r in out["results"])
    (HERE / "validation.json").write_text(json.dumps(out, indent=2) + "\n")
    print("ALL_OK", out["all_ok"])
    raise SystemExit(0 if out["all_ok"] else 1)


if __name__ == "__main__":
    main()
