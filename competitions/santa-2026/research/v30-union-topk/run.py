#!/usr/bin/env python3
"""Run v30 union-topK dev: top-K union-exact vs K1 union-exact (30s/puzzle each)."""
from __future__ import annotations

import argparse
import csv
import hashlib
import importlib.util
import json
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT / "src"))
from algorithms.common import replay as common_replay, unpack  # noqa: E402

spec = importlib.util.spec_from_file_location("v30_union_topk", HERE / "union_topk.py")
ut = importlib.util.module_from_spec(spec); spec.loader.exec_module(ut)
ue = ut.ue


def sha(p): return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def psha(p): return hashlib.sha256(json.dumps(p, separators=(",", ":")).encode()).hexdigest()


def write_programs(path, ids, programs):
    with open(path, "w", newline="") as f:
        w = csv.writer(f); w.writerow(("id", "program"))
        for i in ids:
            w.writerow((i, json.dumps(programs[i], separators=(",", ":"))))


def validate(outdir, subset, arm_path, name):
    py = outdir / "validation" / (name + ".python.json")
    js = outdir / "validation" / (name + ".bigint.json")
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
    outdir = Path(a.out) if a.out else ROOT / "experiments" / "v30-union-topk" / a.phase
    if (outdir / "summary.json").exists():
        raise SystemExit(f"refusing to overwrite sealed {outdir}/summary.json")
    freeze = json.loads((HERE / "freeze.json").read_text())
    gate = freeze["gate"]
    ids = freeze[a.phase]
    rows = {r["id"]: r for r in csv.DictReader(open(ROOT / "data" / "puzzles.csv", newline=""))}
    H = {r["id"]: json.loads(r["program"]) for r in csv.DictReader(open(ROOT / freeze["baseline"]["path"], newline=""))}
    V = ut.load_valuesets()
    outdir.mkdir(parents=True, exist_ok=True)
    (outdir / "subset.csv").write_bytes((HERE / f"{a.phase}_puzzles.csv").read_bytes())
    write_programs(outdir / "baseline_input.csv", ids, H)
    Q = {i: unpack(rows[i]) for i in ids}
    S = {i: set(ue.distinct_values(Q[i][0], H[i])[0]) for i in ids}
    plans = {}
    for i in ids:
        U, chosen, jac = ut.choose(S[i], V.get(i, []), Q[i][0], Q[i][1])
        U1, k1 = ut.choose_single(S[i], V.get(i, []), Q[i][0], Q[i][1])
        plans[i] = {"topk": {"U": len(U), "chosen": chosen, "jaccard": jac},
                    "k1": {"U": len(U1), "chosen": k1}}
        assert U1 <= U
    print("plans", {i: (plans[i]["k1"]["U"], plans[i]["topk"]["U"]) for i in ids}, flush=True)

    led = {i: {"input_length": len(H[i]), "input_program_sha256": psha(H[i]),
               "plan": plans[i], "arms": {}} for i in ids}
    arms_prog = {"k1-union": {}, "topk-union": {}}
    for arm in ("k1-union", "topk-union"):
        for i in ids:
            if arm == "k1-union":
                U, k1 = ut.choose_single(S[i], V.get(i, []), Q[i][0], Q[i][1]); U = sorted(U)
            else:
                U, chosen, jac = ut.choose(S[i], V.get(i, []), Q[i][0], Q[i][1]); U = sorted(U)
            t0 = time.process_time(); tw = time.time()
            out = ue.solve_stage(rows[i], S[i], U, gate["budget_wall_seconds_per_puzzle_per_arm"],
                                 "union", strict_bound=len(S[i]) - 1)
            cpu = time.process_time() - t0; wall = time.time() - tw
            prog = out.get("program") if out.get("result") == "ok" else None
            if prog is not None:
                common_replay(rows[i], prog)
                if len(prog) >= len(H[i]):
                    prog = None
            if prog is None:
                prog = H[i]
            arms_prog[arm][i] = prog
            led[i]["arms"][arm] = {
                "length": len(prog), "saved_vs_baseline": len(H[i]) - len(prog),
                "cpu_seconds": round(cpu, 4), "wall_seconds": round(wall, 3),
                "status": out.get("status"), "result": out.get("result"),
                "objective": out.get("objective"), "bound": out.get("bound"),
                "solve_s": out.get("solve_s"), "nodes": out.get("nodes"),
                "n_x": out.get("n_x"), "n_z": out.get("n_z"), "universe_size": out.get("universe_size"),
                "program_sha256": psha(prog),
            }
            print(f"[{a.phase}] {arm} {i}: {out.get('status')}/{out.get('result')} obj={out.get('objective')} "
                  f"{len(H[i])}->{len(prog)} cpu={cpu:.1f}s wall={wall:.1f}s", flush=True)
    for arm, progs in arms_prog.items():
        write_programs(outdir / (arm + ".csv"), ids, progs)
    vals = {arm: validate(outdir, HERE / f"{a.phase}_puzzles.csv", outdir / (arm + ".csv"), arm)
            for arm in arms_prog}

    k1, top = arms_prog["k1-union"], arms_prog["topk-union"]
    diffs = {i: len(k1[i]) - len(top[i]) for i in ids}
    net = sum(diffs.values()); pos = sorted((v for v in diffs.values() if v > 0), reverse=True)
    after = net - (pos[0] if pos else 0); wins = sum(1 for v in diffs.values() if v > 0)
    maxcpu = {arm: max(led[i]["arms"][arm]["cpu_seconds"] for i in ids) for arm in arms_prog}
    gate_out = {"net_saved_topk_vs_k1": net, "strict_wins_topk_vs_k1": wins,
                "after_removing_largest_win": after,
                "net_saved_vs_baseline": sum(len(H[i]) - len(top[i]) for i in ids),
                "all_valid": all(v["validated"] == len(ids) for v in vals.values()),
                "budget_ok": all(v <= gate["hard_cpu_seconds_per_puzzle_per_arm"] for v in maxcpu.values()),
                "max_cpu_seconds": maxcpu,
                "pass": bool(net >= gate["min_net_saved_vs_control"] and wins >= gate["min_strict_win_puzzles_vs_control"]
                             and after >= gate["after_removing_largest_win_min"]
                             and all(v["validated"] == len(ids) for v in vals.values())
                             and all(v <= gate["hard_cpu_seconds_per_puzzle_per_arm"] for v in maxcpu.values()))}
    summary = {"phase": a.phase, "ids": ids, "n": len(ids),
               "baseline_score": sum(len(H[i]) for i in ids),
               "arms": {arm: {"score": sum(len(p) for p in progs.values()),
                              "saved_vs_baseline": sum(len(H[i]) - len(progs[i]) for i in ids),
                              "validated": vals[arm]["validated"],
                              "submission_sha256": vals[arm]["submission_sha256"]}
                        for arm, progs in arms_prog.items()},
               "gate": gate_out, "passed": gate_out["pass"],
               "inputs": {"puzzles_sha256": freeze["puzzles"]["sha256"],
                          "baseline_sha256": freeze["baseline"]["sha256"],
                          "freeze_sha256": sha(HERE / "freeze.json"),
                          "run_py_sha256": sha(HERE / "run.py"),
                          "union_topk_py_sha256": sha(HERE / "union_topk.py"),
                          "union_exact_py_sha256": sha(ROOT / "research" / "v24-union-exact" / "union_exact.py")}}
    (outdir / "ledger.json").write_text(json.dumps(led, indent=2) + "\n")
    (outdir / "summary.json").write_text(json.dumps(summary, indent=2) + "\n")
    print(json.dumps(summary, indent=2))
    print("wrote", outdir / "summary.json")


if __name__ == "__main__":
    main()
