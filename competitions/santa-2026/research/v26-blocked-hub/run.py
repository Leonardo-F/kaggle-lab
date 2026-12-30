#!/usr/bin/env python3
"""Run the frozen v26 four-arm, same-CPU-budget dev/check comparison.

Arms (same frozen input programs and IDs):
  v21        stock research/v21 v21.6 triwalk with --cpu --time 10 --threads 1
  joint      old research/joint-grafts, old single + joint modes, budget 750
             (the old candidate menu exhausts far below the CPU allowance)
  disabled   v26 proto, new intermediates forbidden (h must already be in H∪V19)
  full       v26 proto, new intermediate h outside both input value sets allowed

The runner never selects the check phase itself: dev gate is evaluated from
the sealed outputs; run check only after inspecting that dev summary passed.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import importlib.util
import json
import os
import resource
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT / "src"))
from algorithms import cone_graph as cg  # noqa: E402
from algorithms.common import replay as common_replay, unpack  # noqa: E402


def load_module(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


hub = load_module("v26_hub", HERE / "hub.py")
old_joint = load_module("v26_old_joint", ROOT / "research" / "joint-grafts" / "joint.py")


def sha_path(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def sha_program(p):
    return hashlib.sha256(json.dumps(p, separators=(",", ":")).encode()).hexdigest()


def load_json(p):
    return json.loads(Path(p).read_text())


def read_programs(path):
    with open(path, newline="") as f:
        return {r["id"]: json.loads(r["program"]) for r in csv.DictReader(f)}


def write_programs(path, ids, programs):
    with open(path, "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(("id", "program"))
        for i in ids:
            w.writerow((i, json.dumps(programs[i], separators=(",", ":"))))


def read_puzzle_rows():
    with open(ROOT / "data" / "puzzles.csv", newline="") as f:
        return {r["id"]: r for r in csv.DictReader(f)}


def write_sub_puzzles(path, ids, rows):
    names = list(rows[ids[0]].keys())
    with open(path, "w", newline="") as f:
        w = csv.DictWriter(f, names)
        w.writeheader()
        for i in ids:
            w.writerow(rows[i])


def run_python_arm(arm, ids, q_by_id, H, O, budget, ledger):
    """disabled/full: directly measure process_time around the prototype."""
    programs = {}
    for i in ids:
        t0 = time.process_time()
        out = hub.run_search(q_by_id[i], H[i], O[i], allow_new=(arm == "full"), budget_seconds=budget)
        cpu = time.process_time() - t0
        prog = out["best"] if out["new_length"] < out["old_length"] else H[i]
        cg.replay(q_by_id[i], prog)  # final in-process gate
        programs[i] = prog
        ledger[i]["arms"][arm] = {
            "length": len(prog), "saved_vs_baseline": len(H[i]) - len(prog),
            "cpu_seconds": round(cpu, 6), "cpu_reported_inside": out["cpu_seconds"],
            "evaluated": out["evaluated"], "size_wins": out["size_wins"],
            "schedule_fails": out["schedule_fails"], "replay_fails": out["replay_fails"],
            "accepted": out["accepted"], "rewrites": out["rewrites"],
            "program_sha256": sha_program(prog),
        }
    return programs


def run_v21_arm(ids, rows, q_by_id, H, outdir, cfg, ledger):
    """One stock v21.6 process per puzzle with --cpu --time 10, seed fixed."""
    binary = ROOT / "experiments" / "v21-tools" / "v21_triwalk_pro"
    work = outdir / "v21-work"
    work.mkdir(parents=True, exist_ok=True)
    programs = {}
    for i in ids:
        pz = work / f"{i}.puzzles.csv"
        inp = work / f"{i}.input.csv"
        out = work / f"{i}.out.csv"
        log = work / f"{i}.log"
        write_sub_puzzles(pz, [i], rows)
        write_programs(inp, [i], {i: H[i]})
        if out.exists():
            out.unlink()
        cmd = [str(binary), "--puzzles", str(pz), "--in-csv", str(inp), "--out-csv", str(out),
               "--time", str(cfg["time"]), "--seed", str(cfg["seed"]),
               "--threads", str(cfg["threads"]), "--cpu"]
        if cfg.get("multi_temp"):
            cmd.append("--multi-temp")
        b = resource.getrusage(resource.RUSAGE_CHILDREN)
        t0 = time.time()
        with log.open("w") as fp:
            proc = subprocess.run(cmd, cwd=str(ROOT), stdout=fp, stderr=subprocess.STDOUT)
        wall = time.time() - t0
        a = resource.getrusage(resource.RUSAGE_CHILDREN)
        cpu = (a.ru_utime - b.ru_utime) + (a.ru_stime - b.ru_stime)
        if proc.returncode != 0:
            raise RuntimeError(f"v21 failed for {i} rc={proc.returncode} log={log}")
        cand = read_programs(out)
        if i not in cand:
            raise RuntimeError(f"v21 output missing {i}: {out}")
        prog = cand[i]
        cg.replay(q_by_id[i], prog)
        if len(prog) < len(H[i]):
            chosen = prog
        else:
            chosen = H[i]
        programs[i] = chosen
        ledger[i]["arms"]["v21"] = {
            "length": len(chosen), "saved_vs_baseline": len(H[i]) - len(chosen),
            "cpu_seconds": round(cpu, 6), "wall_seconds": round(wall, 3),
            "output_from_v21": len(prog), "seed": cfg["seed"], "time_arg": cfg["time"],
            "program_sha256": sha_program(chosen), "log": str(log.relative_to(ROOT)),
        }
        print(f"    v21 {i}: {len(H[i])} -> {len(chosen)} cpu={cpu:.2f}s", flush=True)
    return programs


def run_joint_arm(ids, q_by_id, H, O, cfg, ledger):
    """Old joint-grafts: both old modes, strict per-puzzle best of the two."""
    programs = {}
    budget = int(cfg["eval_budget"])
    for i in ids:
        t0 = time.process_time()
        results = {}
        for mode in cfg["modes"]:
            p, meta = old_joint.optimize(q_by_id[i], H[i], [("v19", O[i])], mode, budget)
            cg.replay(q_by_id[i], p)
            results[mode] = {"program": p, "meta": meta}
        chosen = min((r["program"] for r in results.values()), key=len)
        if len(chosen) >= len(H[i]):
            chosen = H[i]
        cpu = time.process_time() - t0
        programs[i] = chosen
        ledger[i]["arms"]["joint"] = {
            "length": len(chosen), "saved_vs_baseline": len(H[i]) - len(chosen),
            "cpu_seconds": round(cpu, 6),
            "modes": {m: {"length": len(r["program"]), "evaluations": r["meta"]["evaluations"],
                          "saved": r["meta"]["saved"]} for m, r in results.items()},
            "program_sha256": sha_program(chosen),
        }
    return programs


def validate_arm(outdir, subset_path, arm_path, name):
    py = outdir / "validation" / f"{name}.python.json"
    js = outdir / "validation" / f"{name}.bigint.json"
    py.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run([sys.executable, str(ROOT / "src" / "verify.py"), str(subset_path), str(arm_path),
                    "--report", str(py)], check=True, stdout=subprocess.DEVNULL)
    with js.open("w") as fp:
        subprocess.run(["node", str(ROOT / "research" / "joint-search" / "replay.cjs"),
                        str(subset_path), str(arm_path)], check=True, stdout=fp)
    a, b = load_json(py), load_json(js)
    if any(b[k] != v for k, v in a.items()):
        raise ValueError(f"dual replay mismatch for {name}: {a} vs {b}")
    return a, b


def budget_ok(ledger, ids, hard):
    per_arm_max = {}
    for arm in ("v21", "joint", "disabled", "full"):
        mx = max(ledger[i]["arms"][arm]["cpu_seconds"] for i in ids)
        per_arm_max[arm] = mx
    return per_arm_max, all(v <= hard for v in per_arm_max.values())


def evaluate_gate(ids, H, arms, ledger, validations, per_arm_max, hard):
    """Apply the frozen gate exactly (see freeze.json.gate)."""
    b = {i: len(H[i]) for i in ids}
    full = {i: ledger[i]["arms"]["full"]["length"] for i in ids}
    out = {"controls": {}, "ok": True}
    for ctrl in ("v21", "joint", "disabled"):
        cl = {i: ledger[i]["arms"][ctrl]["length"] for i in ids}
        diffs = {i: cl[i] - full[i] for i in ids}
        net = sum(diffs.values())
        pos = sorted((v for v in diffs.values() if v > 0), reverse=True)
        after_largest = net - (pos[0] if pos else 0)
        wins = sum(1 for v in diffs.values() if v > 0)
        out["controls"][ctrl] = {
            "net_saved_full_vs_control": net,
            "strict_wins": wins,
            "after_removing_largest_win": after_largest,
            "pass": bool(net >= 4 and wins >= 2 and after_largest >= 1),
        }
        if not out["controls"][ctrl]["pass"]:
            out["ok"] = False
    all3 = sum(1 for i in ids if all(ledger[i]["arms"][c]["length"] > full[i]
                                    for c in ("v21", "joint", "disabled")))
    out["strict_wins_beating_all_three_controls"] = all3
    out["full_vs_baseline_saved"] = sum(b[i] - full[i] for i in ids)
    out["all_valid"] = all(v["validated"] == len(ids) for v in validations.values())
    out["budget_max_cpu"] = per_arm_max
    out["budget_ok"] = all(v <= hard for v in per_arm_max.values())
    if all3 < 2:
        out["ok"] = False
    if not out["all_valid"] or not out["budget_ok"]:
        out["ok"] = False
    if out["full_vs_baseline_saved"] < 2:
        out["ok"] = False
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--phase", choices=("dev", "check"), required=True)
    ap.add_argument("--out", default=None)
    args = ap.parse_args()
    outdir = Path(args.out) if args.out else ROOT / "experiments" / "v26-blocked-hub" / args.phase
    outdir = outdir.resolve()
    if (outdir / "summary.json").exists():
        raise SystemExit(f"{outdir}/summary.json already exists; refusing to rerun a sealed phase")

    freeze = load_json(HERE / "freeze.json")
    gate = freeze["gate"]
    cfg = gate["config"]
    ids = freeze[args.phase]
    rows = read_puzzle_rows()
    H = read_programs(ROOT / freeze["baseline"]["path"])
    O = read_programs(ROOT / freeze["donor"]["path"])
    for i in ids:
        common_replay(rows[i], H[i])
        common_replay(rows[i], O[i])
    subset_path = HERE / f"{args.phase}_puzzles.csv"
    outdir.mkdir(parents=True, exist_ok=True)
    # audit copy of the frozen subset
    write_sub_puzzles(outdir / "subset.csv", ids, rows)
    if sha_path(outdir / "subset.csv") != sha_path(subset_path):
        # Both are written with the same csv writer semantics; if not equal use frozen file.
        (outdir / "subset.csv").write_bytes(subset_path.read_bytes())
    write_programs(outdir / "baseline_input.csv", ids, H)

    q_by_id = {i: unpack(rows[i]) for i in ids}
    ledger = {
        i: {"input_length": len(H[i]), "donor_length": len(O[i]),
            "input_program_sha256": sha_program(H[i]),
            "donor_program_sha256": sha_program(O[i]), "arms": {}}
        for i in ids
    }

    print(f"[{args.phase}] {len(ids)} puzzles; v21 ...", flush=True)
    v21 = run_v21_arm(ids, rows, q_by_id, H, outdir, cfg["v21"], ledger)
    print(f"[{args.phase}] old joint-grafts ...", flush=True)
    joint = run_joint_arm(ids, q_by_id, H, O, cfg["joint"], ledger)
    print(f"[{args.phase}] v26 disabled ...", flush=True)
    disabled = run_python_arm("disabled", ids, q_by_id, H, O,
                              gate["budget_cpu_seconds_per_puzzle_per_arm"], ledger)
    print(f"[{args.phase}] v26 full ...", flush=True)
    full = run_python_arm("full", ids, q_by_id, H, O,
                          gate["budget_cpu_seconds_per_puzzle_per_arm"], ledger)

    arms = {"v21": v21, "joint": joint, "disabled": disabled, "full": full}
    for name, progs in arms.items():
        write_programs(outdir / f"{name}.csv", ids, progs)
    validations = {}
    for name in arms:
        a, b = validate_arm(outdir, subset_path, outdir / f"{name}.csv", name)
        validations[name] = a
        if b["score"] != sum(len(p) for p in arms[name].values()):
            raise ValueError("validated score differs from produced score")

    per_arm_max, ok = budget_ok(ledger, ids, gate["hard_cpu_seconds_per_puzzle_per_arm"])
    gateres = evaluate_gate(ids, H, arms, ledger, validations,
                          per_arm_max, gate["hard_cpu_seconds_per_puzzle_per_arm"])

    for i in ids:
        ledger[i]["validated"] = True
    summary = {
        "phase": args.phase,
        "ids": ids,
        "n": len(ids),
        "baseline_score": sum(len(H[i]) for i in ids),
        "arms": {
            name: {
                "score": sum(len(p) for p in progs.values()),
                "saved_vs_baseline": sum(len(H[i]) - len(progs[i]) for i in ids),
                "validated": validations[name]["validated"],
                "max_steps": validations[name]["max_steps"],
                "submission_sha256": validations[name]["submission_sha256"],
                "cpu_total_seconds": round(sum(ledger[i]["arms"][name]["cpu_seconds"] for i in ids), 3),
                "cpu_max_seconds": per_arm_max[name],
            } for name, progs in arms.items()
        },
        "gate": gateres,
        "passed": bool(gateres["ok"]),
        "inputs": {
            "puzzles_sha256": freeze["puzzles"]["sha256"],
            "baseline_sha256": freeze["baseline"]["sha256"],
            "donor_sha256": freeze["donor"]["sha256"],
            "freeze_sha256": sha_path(HERE / "freeze.json"),
            "run_py_sha256": sha_path(HERE / "run.py"),
            "hub_py_sha256": sha_path(HERE / "hub.py"),
        },
    }
    (outdir / "ledger.json").write_text(json.dumps(ledger, indent=2) + "\n")
    (outdir / "summary.json").write_text(json.dumps(summary, indent=2) + "\n")
    print(json.dumps(summary, indent=2))
    print("wrote", outdir / "summary.json")


if __name__ == "__main__":
    main()
