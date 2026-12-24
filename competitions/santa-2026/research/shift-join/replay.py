"""Replay the archived probe, with only the official questions supplied locally."""
import json
import sys
from pathlib import Path

from probe import F, ROOT, apply_steps, graph, read, require, select, sha, unpack, verify
from restore import reconstruct

out = ROOT / "docs/reports/shift-join"
questions = Path(sys.argv[1])
require(sha(questions) == F["puzzles"], "official puzzles hash")
rows = read(questions)
programs = {i: json.loads(r["program"]) for i, r in read(out/"input.csv").items()}
# The one-row Sol update did not touch these eight programs.
old = read(ROOT/"submissions/joint-best-per-puzzle-score-131590.csv")
require("scored_0823" not in programs and all(
    json.loads(old[i]["program"]) == programs[i] for i in programs), "input rows differ")
paired, receipts = verify(rows, programs, out)
require(receipts == json.loads((out/"replay.json").read_text()), "receipt drift")
require(paired == json.loads((out/"paired.json").read_text()), "score drift")
for rec in json.loads((out/"ledger.json").read_text()):
    i = rec["id"]
    row, base = rows[i], programs[i]
    q = unpack(row)
    target, cut = select(row, base)
    g, _ = graph(q, base)
    info = rec["B"]["join"]
    require([[op, a, b, z] for z, (op, a, b) in g.items() if z in cut] == info["old"],
            "before witness")
    for witness in info["candidates"]:
        apply_steps(q, base, target, cut, witness)
    require(max(rec[arm]["cpu"] for arm in "AB") <= F["hard_cpu_s"], "CPU cap")
for k in ("H", "A", "pure", "B", "A_minus_B", "extra_pure", "cpu_A", "cpu_B"):
    print(k, sum(r[k] for r in paired))
print("Verified four 8-row CSVs, 32 single-row dual replays and all arithmetic witnesses.")

# No search, no timed native scheduler. Check the successful allocation witnesses.
updates, audit = reconstruct(rows, programs)
sealed = read(out/"pure.csv")
require(all(p == json.loads(sealed[i]["program"]) for i, p in updates.items()), "order replay")
require(audit == json.loads((out/"candidate.json").read_text())["changed"], "candidate drift")
print("All four programs rebuilt byte-for-byte from recipes and fixed orders.")
