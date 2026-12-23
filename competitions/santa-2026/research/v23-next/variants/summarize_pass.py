#!/usr/bin/env python3
"""Summarize the variants pass: delta histogram, per-shard table, validation."""
from __future__ import annotations

import csv
import json
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
OUT = ROOT / "experiments/v23-next/variants"


def main(outdir=OUT):
    out = Path(outdir)
    summary = json.loads((out / "summary.json").read_text())
    rows = list(csv.DictReader(open(out / "ledger.csv", newline="")))
    assert len(rows) == 1000
    delta = Counter(int(r["delta"]) for r in rows)
    wins = [r for r in rows if int(r["improved"])]
    top = sorted(rows, key=lambda r: -int(r["delta"]))[:15]
    shard = {}
    for r in rows:
        k = r["candidate_shard"] if r["adopted"] == "candidate" else ""
        s = shard.setdefault(k or "-", dict(n=0, wins=0, delta=0))
        s["n"] += 1
        if r["adopted"] == "candidate":
            s["wins"] += 1
            s["delta"] += int(r["delta"])
    stats = dict(
        score=summary["score"], saved=summary["saved"], improved=summary["improved"],
        invalid=summary["invalid_candidates"], seen=summary["seen"],
        missing=len(summary["missing"]),
        wall_seconds=summary["wall_seconds"],
        child_cpu_seconds=summary["child_cpu_seconds"],
        out_sha256=summary["out_sha256"], out_max_steps=summary["out_max_steps"],
        validation=dict(python_ok=summary["validation"]["python_ok"],
                        bigint_ok=summary["validation"]["bigint_ok"],
                        agree=summary["validation"]["agree"],
                        py_score=summary["validation"]["python"].get("score"),
                        js_score=summary["validation"]["bigint"].get("score"),
                        py_validated=summary["validation"]["python"].get("validated"),
                        js_validated=summary["validation"]["bigint"].get("validated"),
                        py_max_steps=summary["validation"]["python"].get("max_steps"),
                        js_max_steps=summary["validation"]["bigint"].get("max_steps")),
        delta_hist=dict(sorted(delta.items())),
        delta_ge2=sum(v for k, v in delta.items() if k >= 2),
        delta_ge5=sum(v for k, v in delta.items() if k >= 5),
        top=[dict(id=r["id"], input_len=int(r["input_len"]), out_len=int(r["out_len"]),
                  delta=int(r["delta"]), shard=r["candidate_shard"]) for r in top],
        by_shard=shard,
        gate=summary.get("gate", {}),
        run=summary.get("run", {}),
        variants=summary.get("variants", {}),
    )
    (out / "pass_stats.json").write_text(json.dumps(stats, indent=2) + "\n")
    print(json.dumps(stats, indent=2))
    return stats


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else OUT)
