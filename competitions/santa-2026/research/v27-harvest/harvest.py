#!/usr/bin/env python3
"""v27 harvest: sweep every archived id,program CSV for a shorter valid program.

Starts from the current 131393 candidate (experiments/v23-next/merged-v23-best-131390.csv),
accepts only strictly shorter rows whose program replays legally, then writes a
new candidate and the two independent full-1000 replay receipts.

The only new shorter programs this round are the two v21 dev outputs from the
v26 blocked-hub run (scored_0426, scored_0335), but the sweep is exhaustive
over experiments/, docs/ and research/ CSV files so it catches earlier misses.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT / "src"))
from algorithms.common import replay, unpack  # noqa: E402

BASE = ROOT / "experiments" / "v23-next" / "merged-v23-best-131390.csv"
OUTDIR = ROOT / "experiments" / "v27-harvest"
DOC = ROOT / "docs" / "reports" / "v27-harvest"


def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--base", default=str(BASE))
    ap.add_argument("--out", default=str(OUTDIR / "merged-v27-best-131391.csv"))
    args = ap.parse_args()
    out = Path(args.out)
    if out.exists():
        raise SystemExit(f"refusing to overwrite {out}")
    rows = {r["id"]: r for r in csv.DictReader(open(ROOT / "data" / "puzzles.csv", newline=""))}
    cur = {}
    for r in csv.DictReader(open(args.base, newline="")):
        cur[r["id"]] = json.loads(r["program"])
    base_score = sum(map(len, cur.values()))
    assert len(cur) == 1000

    files = sorted(list((ROOT / "experiments").rglob("*.csv")) +
                   list((ROOT / "docs").rglob("*.csv")) +
                   list((ROOT / "research").rglob("*.csv")))
    wins = []
    program_files = 0
    for f in files:
        try:
            rd = csv.DictReader(open(f, newline=""))
            if not rd.fieldnames or "id" not in rd.fieldnames or "program" not in rd.fieldnames:
                continue
            program_files += 1
            for r in rd:
                pid, s = r.get("id"), r.get("program")
                if pid not in cur or s is None:
                    continue
                try:
                    p = json.loads(s)
                except Exception:
                    continue
                if isinstance(p, list) and len(p) < len(cur[pid]):
                    try:
                        replay(rows[pid], p)
                    except Exception:
                        continue
                    wins.append({
                        "id": pid, "old": len(cur[pid]), "new": len(p),
                        "saved": len(cur[pid]) - len(p),
                        "source_csv": str(f.relative_to(ROOT)),
                        "program_sha256": hashlib.sha256(
                            json.dumps(p, separators=(",", ":")).encode()).hexdigest(),
                    })
                    cur[pid] = p
        except (OSError, csv.Error):
            continue

    out.parent.mkdir(parents=True, exist_ok=True)
    with open(out, "w", newline="") as fp:
        w = csv.writer(fp, lineterminator="\n")
        w.writerow(("id", "program"))
        for i, p in cur.items():
            w.writerow((i, json.dumps(p, separators=(",", ":"))))

    py_path = OUTDIR / "merged-v27-best.python.json"
    js_path = OUTDIR / "merged-v27-best.bigint.json"
    py = json.loads(subprocess.check_output(
        [sys.executable, str(ROOT / "src" / "verify.py"), str(ROOT / "data" / "puzzles.csv"),
         str(out), "--report", str(py_path)], text=True))
    with js_path.open("w") as fp:
        subprocess.run(["node", str(ROOT / "research" / "joint-search" / "replay.cjs"),
                        str(ROOT / "data" / "puzzles.csv"), str(out)], check=True, stdout=fp)
    js = json.loads(js_path.read_text())
    assert py["validated"] == 1000 and py["score"] == sum(map(len, cur.values()))
    assert all(js.get(k) == v for k, v in py.items())

    summary = {
        "base": str(Path(args.base).relative_to(ROOT)), "base_sha256": sha(args.base),
        "base_score": base_score, "score": py["score"], "saved": base_score - py["score"],
        "candidate": str(out.relative_to(ROOT)), "candidate_sha256": sha(out),
        "files_scanned": len(files), "program_files": program_files,
        "wins": wins, "python": py, "bigint": js,
    }
    (OUTDIR / "summary.json").write_text(json.dumps(summary, indent=2) + "\n")
    DOC.mkdir(parents=True, exist_ok=True)
    (DOC / "summary.json").write_text(json.dumps(summary, indent=2) + "\n")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
