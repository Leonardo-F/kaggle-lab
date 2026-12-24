#!/usr/bin/env python3
"""Run the v29 two-new-value dev/check protocol on the frozen 16-puzzle sample.

Arms: single-new (v26 blocked-hub search, first-stage only) and two-new
(single-new + equal-size frontier second stage).  Same 20 CPU s per puzzle cap.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import importlib.util
import json
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT / "src"))
from algorithms.common import replay as common_replay  # noqa: E402
from algorithms.common import unpack  # noqa: E402

spec = importlib.util.spec_from_file_location("v29_two_value", HERE / "two_value.py")
tv = importlib.util.module_from_spec(spec)
spec.loader.exec_module(tv)
hub = tv.hub


def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def prog_sha(p):
    return hashlib.sha256(json.dumps(p, separators=(",", ":")).encode()).hexdigest()


def write_programs(path, ids, programs):
    with open(path, "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(("id", "program"))
        for i in ids:
            w.writerow((i, json.dumps(programs[i], separators=(",", ":"))))


def read_programs(path):
    return {r["id"]: json.loads(r["program"]) for r in csv.DictReader(open(path, newline=""))}


def validate(outdir, subset, arm_path, name):
    py = outdir / "validation" / f"{name}.python.json"
    js = outdir / "validation" / f"{name}.bigint.json"
    py.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run([sys.executable, str(ROOT / "src" / "verify.py"), str(subset), str(arm_path),
                    "--report", str(py)], check=True, stdout=subprocess.DEVNULL)
    with js.open("w") as f:
        subprocess.run(["node", str(ROOT / "research" / "joint-search" / "replay.cjs"),
                        str(subset), str(arm_path)], check=True, stdout=f)
    a, b = json.loads(py.read_text()), json.loads(js.read_text())
    assert all(b.get(k) == v for k, v in a.items())
    return a


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--phase", choices=("dev", "check"), required=True)
    ap.add_argument("--out", default=None)
    a = ap.parse_args()
    outdir = Path(a.out) if a.out else ROOT / "experiments" / "v29-two-value" / a.phase
    if (outdir / "summary.json").exists():
        raise SystemExit(f"refusing to overwrite sealed {outdir}/summary.json")
    freeze = json.loads((HERE / "freeze.json").read_text())
    gate = freeze["gate"]
    ids = freeze[a.phase]
    rows = {r["id"]: r for r in csv.DictReader(open(ROOT / "data" / "puzzles.csv", newline=""))}
    H = read_programs(ROOT / freeze["baseline"]["path"])
    O = read_programs(ROOT / freeze["donor"]["path"])
    for i in ids:
        common_replay(rows[i], H[i]); common_replay(rows[i], O[i])
    outdir.mkdir(parents=True, exist_ok=True)
    # canonical copy of frozen subset
    (outdir / "subset.csv").write_bytes((HERE / f"{a.phase}_puzzles.csv").read_bytes())
    write_programs(outdir / "baseline_input.csv", ids, H)

    led = {i: {"input_length": len(H[i]), "donor_length": len(O[i]),
               "input_program_sha256": prog_sha(H[i]), "donor_program_sha256": prog_sha(O[i])}
           for i in ids}
    ctrl, full = {}, {}
    for i in ids:
        q = unpack(rows[i])
        r = tv.two_value_search(q, H[i], O[i], gate["budget_cpu_seconds_per_puzzle_per_arm"])
        c = r["control"]; f = r["full"]
        ctrl[i] = c["best_program"]; full[i] = f["best_program"]
        hub_ok = len(f["new_values_outside_union"]) >= 2
        led[i]["control"] = {k: v for k, v in c.items() if k != "best_program"}
        led[i]["full"] = {k: v for k, v in f.items() if k != "best_program"}
        led[i]["full"]["uses_two_or_more_new_values"] = hub_ok
        print(f"[{a.phase}] {i}: input {len(H[i])}, control {len(ctrl[i])}, full {len(full[i])}, "
              f"frontiers {f['frontier_states']}, tested {f['second_states_tested']}, "
              f"cpu {f['cpu_seconds']}s", flush=True)
    arms = {"single-new": ctrl, "two-new": full}
    for name, progs in arms.items():
        write_programs(outdir / f"{name}.csv", ids, progs)
    vals = {}
    for name in arms:
        vals[name] = validate(outdir, HERE / f"{a.phase}_puzzles.csv", outdir / f"{name}.csv", name)

    net = sum(len(ctrl[i]) - len(full[i]) for i in ids)
    diffs = {i: len(ctrl[i]) - len(full[i]) for i in ids}
    pos = sorted((v for v in diffs.values() if v > 0), reverse=True)
    after = net - (pos[0] if pos else 0)
    wins = sum(1 for v in diffs.values() if v > 0)
    qual = sum(1 for i in ids if diffs[i] > 0 and led[i]["full"]["uses_two_or_more_new_values"])
    maxcpu = {
        "single-new": max(led[i]["control"]["cpu_seconds"] for i in ids),
        "two-new": max(led[i]["full"]["cpu_seconds"] for i in ids),
    }
    budget_ok = all(v <= gate["hard_cpu_seconds_per_puzzle_per_arm"] for v in maxcpu.values())
    valid_ok = all(v["validated"] == len(ids) for v in vals.values())
    gate_out = {
        "net_saved_two_vs_single": net,
        "strict_wins_two_vs_single": wins,
        "after_removing_largest_win": after,
        "qualified_wins_using_two_new_values": qual,
        "net_saved_vs_baseline": sum(len(H[i]) - len(full[i]) for i in ids),
        "all_valid": valid_ok, "budget_ok": budget_ok,
        "max_cpu_seconds": maxcpu,
        "pass": bool(valid_ok and budget_ok and net >= gate["min_net_saved_vs_control"]
                     and wins >= gate["min_strict_win_puzzles_vs_control"]
                     and after >= gate["after_removing_largest_win_min"] and qual >= 2),
    }
    summary = {"phase": a.phase, "ids": ids, "n": len(ids),
               "baseline_score": sum(len(H[i]) for i in ids),
               "arms": {name: {"score": sum(len(p) for p in progs.values()),
                                "saved_vs_baseline": sum(len(H[i]) - len(progs[i]) for i in ids),
                                "validated": vals[name]["validated"],
                                "submission_sha256": vals[name]["submission_sha256"]}
                        for name, progs in arms.items()},
               "gate": gate_out, "passed": gate_out["pass"],
               "inputs": {"puzzles_sha256": freeze["puzzles"]["sha256"],
                          "baseline_sha256": freeze["baseline"]["sha256"],
                          "donor_sha256": freeze["donor"]["sha256"],
                          "freeze_sha256": sha(HERE / "freeze.json"),
                          "run_py_sha256": sha(HERE / "run.py"),
                          "two_value_py_sha256": sha(HERE / "two_value.py")}}
    (outdir / "ledger.json").write_text(json.dumps(led, indent=2) + "\n")
    (outdir / "summary.json").write_text(json.dumps(summary, indent=2) + "\n")
    print(json.dumps(summary, indent=2))
    print("wrote", outdir / "summary.json")


if __name__ == "__main__":
    main()
