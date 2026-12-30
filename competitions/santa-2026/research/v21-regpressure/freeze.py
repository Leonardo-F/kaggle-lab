"""Freeze the v21.6 register-pressure A/B cohort before any search.

Hypothesis: the v21.6 source has default-off register-pressure machinery
(`--two-stage-frac`, `--soft-reg-max`, `--reg-rescue-inline`) that our five
existing 10s passes never used.  This first experiment tests the single
pre-registered change `--two-stage-frac 0.45` on 24+24 high-length,
high-live-value programs from the current H archive.
"""
import csv
import hashlib
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]


def sha_text(text):
    return hashlib.sha256(text.encode()).hexdigest()


def peak_live(program, start, registers):
    """Count live defined values: defined, still read later.

    Values are individual writes (not unique values).  At each step the peak
    is the larger of the live count just before reads and after the operands'
    last uses are released plus one write slot.  This local diagnostic is
    used only to freeze the cohort; scoring always uses legal instruction
    count from src/verify.py and the BigInt replay.
    """
    regs = [None] * registers
    for i in range(len(start)):
        regs[i] = i
    uses = [0] * (len(start) + len(program))
    ops = []
    for i, (op, a, b, d) in enumerate(program):
        na, nb = regs[a], regs[b]
        ops.append((na, nb))
        regs[d] = len(start) + i
    for na, nb in ops:
        for x in {na, nb}:
            uses[x] += 1
    active = {i for i in range(len(start)) if uses[i] > 0}
    peak = len(active)
    for i, (na, nb) in enumerate(ops):
        before = len(active)
        for x in {na, nb}:
            uses[x] -= 1
            if uses[x] == 0:
                active.remove(x)
        out = len(start) + i
        after = len(active) + (1 if uses[out] > 0 else 0)
        peak = max(peak, before, after)
        if uses[out] > 0:
            active.add(out)
    return peak


def read_csv(path):
    with path.open(newline="") as f:
        return list(csv.DictReader(f))


def main():
    sys.path.insert(0, str(ROOT / "research" / "shift-join"))
    import probe as p

    out = HERE / "freeze.json"
    if out.exists():
        raise SystemExit(f"freeze exists: {out}")
    puzzles = ROOT / "data" / "puzzles.csv"
    source = ROOT / "submissions" / "joint-best-per-puzzle-score-131590.csv"
    rows = p.read(str(puzzles))
    source_rows = p.read(str(source))
    programs = {i: json.loads(r["program"]) for i, r in source_rows.items()}
    assert sum(map(len, programs.values())) == 131590

    pool = {"dev": {"independent": [], "bands": []},
            "check": {"independent": [], "bands": []}}
    candidates = []
    for i, row in rows.items():
        layer = p.stratum(row)
        steps = len(programs[i])
        kv = peak_live(programs[i], json.loads(row["starting_values"]), int(row["registers"]))
        if layer in ("independent", "bands") and steps >= 200 and kv == int(row["registers"]):
            candidates.append(dict(id=i, layer=layer, h_steps=steps, peak_live=kv))
    by_layer = {}
    for layer in ("independent", "bands"):
        items = [c for c in candidates if c["layer"] == layer]
        items.sort(key=lambda c: sha_text("santa-v21-regpressure-v1|" + c["id"]))
        by_layer[layer] = items
    assert len(by_layer["independent"]) >= 32 and len(by_layer["bands"]) >= 16

    def entry(c):
        i = c["id"]
        return dict(id=i, layer=c["layer"], h_steps=c["h_steps"], peak_live=c["peak_live"],
                    rank_sha256=sha_text("santa-v21-regpressure-v1|" + i),
                    program_sha256=sha_text(p.compact(programs[i])),
                    puzzle_row_sha256=sha_text(p.compact(rows[i])))

    dev = [entry(c) for c in by_layer["independent"][:16]] + \
          [entry(c) for c in by_layer["bands"][:8]]
    check = [entry(c) for c in by_layer["independent"][16:32]] + \
            [entry(c) for c in by_layer["bands"][8:16]]
    assert len(dev) == len(check) == 24

    import platform
    import subprocess
    rec = {
        "name": "v21.6 two-stage register-relaxed polish",
        "created_local": "2026-12-22",
        "hypothesis": "Same 10 CPU s/puzzle, --two-stage-frac 0.45 --relax-regs 96 beats the default v21.6 run on register-tight long H programs.",
        "source_score": 131590,
        "source_sha256": p.sha(str(source)),
        "official_sha256": p.sha(str(puzzles)),
        "selection": {
            "candidate_pool": "independent or bands; len(H program)>=200; peak_live==registers==48",
            "candidate_count": len(candidates),
            "pool_counts": {k: len(v) for k, v in by_layer.items()},
            "rank": "sha256('santa-v21-regpressure-v1|'+id), ascending within layer",
            "dev": "first 16 independent + first 8 bands",
            "check": "next 16 independent + next 8 bands",
            "note": "All 1,000 puzzles have participated in earlier full v21 passes; this is a frozen mechanism A/B, not an unseen-puzzle holdout.",
        },
        "dev": dev, "check": check,
        "arms": {
            "A": "v21.6 defaults: --time 10 --cpu --multi-temp --threads 1 --seed 20261226",
            "B": "same + --two-stage-frac 0.45 --relax-regs 96",
        },
        "budget": {"per_puzzle_cpu_s": 10, "seed": 20261226, "threads": 1,
                   "shards": 8, "arms": "same subset, same input and seed; separate runs"},
        "gate": {
            "dev": {"sum_A_minus_B_min": 6, "strict_B_wins_min": 3,
                    "sum_excluding_largest_win_min": 1, "cpu_ratio_max": 1.10,
                    "all_legal_and_dual_replayed": True},
            "check": {"same_as_dev": True, "only_run_if_dev_pass": True},
        },
        "fingerprints": {
            "v21_source": p.sha(str(ROOT / "research/v21/v21_triwalk_pro.cpp")),
            "reg_compiler": p.sha(str(ROOT / "research/v21/reg_compiler.cpp")),
            "v21_binary": p.sha(str(ROOT / "experiments/v21-tools/v21_triwalk_pro")),
            "v21_library": p.sha(str(ROOT / "experiments/v21-tools/libreg_compiler.so")),
            "freeze_py": p.sha(str(HERE / "freeze.py")),
        },
        "toolchain": {"platform": platform.platform(), "python": platform.python_version(),
                      "node": subprocess.check_output(["node", "--version"], text=True).strip()},
    }
    out.write_text(json.dumps(rec, indent=2) + "\n")
    print(json.dumps({"candidate_count": len(candidates),
                      "pool_counts": {k: len(v) for k, v in by_layer.items()},
                      "dev": [e["id"] for e in dev],
                      "check": [e["id"] for e in check],
                      "freeze_sha256": p.sha(str(out))}, indent=2))


if __name__ == "__main__":
    main()
