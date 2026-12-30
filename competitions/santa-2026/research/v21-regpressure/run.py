"""Run the frozen v21.6 register-pressure A/B (dev then, only if passed, check)."""
import argparse
import concurrent.futures
import hashlib
import json
import os
import platform
import resource
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
BINARY = ROOT / "experiments/v21-tools/v21_triwalk_pro"
TOOLS = BINARY.parent

sys.path.insert(0, str(ROOT / "research/shift-join"))
import probe as p  # noqa: E402

FREEZE = HERE / "freeze.json"


def read_csv(path):
    with path.open(newline="") as f:
        import csv
        return list(csv.DictReader(f))


def run_arm(stage_dir, ids, entries, rows, source, extra, cell):
    """One arm: eight concurrent single-thread v21 processes, same ids."""
    work = stage_dir / cell
    work.mkdir(parents=True)
    shards = [[] for _ in range(8)]
    for k, pid in enumerate(ids):
        shards[k % 8].append(pid)
    env = dict(os.environ)
    env["DYLD_LIBRARY_PATH"] = str(TOOLS) + ":" + env.get("DYLD_LIBRARY_PATH", "")
    env["LD_LIBRARY_PATH"] = str(TOOLS) + ":" + env.get("LD_LIBRARY_PATH", "")
    env["OMP_NUM_THREADS"] = "1"
    frozen = json.loads(FREEZE.read_text())
    seed = frozen["budget"]["seed"]
    time_s = frozen["budget"]["per_puzzle_cpu_s"]

    before = resource.getrusage(resource.RUSAGE_CHILDREN)
    t0 = time.time()

    def one(k, shard):
        ids_file = work / f"ids-{k:02d}.txt"
        out_file = work / f"out-{k:02d}.csv"
        log_file = work / f"log-{k:02d}.txt"
        ids_file.write_text("\n".join(shard) + "\n")
        cmd = [str(BINARY), "--puzzles", str(stage_dir / "subset_puzzles.csv"),
               "--in-csv", str(stage_dir / "subset_input.csv"),
               "--ids-file", str(ids_file), "--out-csv", str(out_file),
               "--time", str(time_s), "--seed", str(seed), "--threads", "1",
               "--cpu", "--multi-temp"] + list(extra)
        timeout = time_s * len(shard) + 90
        with log_file.open("w") as log:
            proc = subprocess.run(cmd, env=env, stdout=log, stderr=subprocess.STDOUT,
                                  timeout=timeout)
        if proc.returncode:
            raise RuntimeError(f"shard {k} failed rc={proc.returncode}: {log_file}")
        return k, out_file, log_file

    with concurrent.futures.ThreadPoolExecutor(max_workers=8) as ex:
        shard_results = list(ex.map(lambda kv: one(*kv), enumerate(shards)))
    after = resource.getrusage(resource.RUSAGE_CHILDREN)
    cpu = (after.ru_utime - before.ru_utime) + (after.ru_stime - before.ru_stime)
    wall = time.time() - t0

    base = {i: json.loads(source[i]["program"]) for i in ids}
    got = {}
    invalid = []
    seen = set()
    for _k, out_file, _log in shard_results:
        if not out_file.exists():
            raise RuntimeError("missing shard output " + str(out_file))
        for r in read_csv(out_file):
            pid = r["id"]
            if pid not in base:
                raise RuntimeError(f"unexpected id {pid}")
            seen.add(pid)
            prog = json.loads(r["program"])
            try:
                p.replay(rows[pid], prog)
            except Exception as exc:  # keep verified baseline
                invalid.append({"id": pid, "error": repr(exc)})
                continue
            if len(prog) < len(base.get(pid, got.get(pid))):
                got[pid] = prog
    missing = [pid for pid in ids if pid not in seen]

    result = {}
    for pid in ids:
        best = min([base[pid]] + ([got[pid]] if pid in got else []), key=len)
        result[pid] = best

    # Write one candidate CSV for this arm in frozen order.
    sub = [p.answer(pid, result[pid]) for pid in ids]
    out_csv = stage_dir / f"{cell}.csv"
    p.write(out_csv, sub)
    return {
        "cpu": cpu, "wall": wall, "result": result, "out_csv": out_csv,
        "invalid": invalid, "missing": missing, "seen": len(seen),
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("stage", choices=("dev", "check"))
    ap.add_argument("--force", action="store_true")
    args = ap.parse_args()
    stage = args.stage
    frozen = json.loads(FREEZE.read_text())
    if args.force and (HERE / f"{stage}.json").exists():
        raise SystemExit("cannot force existing report")
    if stage == "check":
        prev = HERE / "dev.json"
        if not prev.exists() or not json.loads(prev.read_text()).get("gate", {}).get("passed"):
            raise SystemExit("check is locked until dev passes")
    out = HERE / f"{stage}.json"
    if out.exists():
        raise SystemExit(f"stage exists (no retries): {out}")
    stage_dir = ROOT / "experiments/v21-regpressure" / stage
    if stage_dir.exists():
        raise SystemExit(f"stage directory exists: {stage_dir}")

    rows = p.read(str(ROOT / "data/puzzles.csv"))
    source = p.read(str(ROOT / "submissions/joint-best-per-puzzle-score-131590.csv"))
    entries = frozen[stage]
    ids = [e["id"] for e in entries]
    assert len(ids) == 24 and len(set(ids)) == 24
    stage_dir.mkdir(parents=True)
    p.write(stage_dir / "subset_puzzles.csv", [rows[i] for i in ids])
    p.write(stage_dir / "subset_input.csv", [p.answer(i, json.loads(source[i]["program"])) for i in ids])
    h0 = {i: len(json.loads(source[i]["program"])) for i in ids}
    p.save(stage_dir / "started.json", dict(
        stage=stage, ids=ids, when=time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        platform=platform.platform(), python=platform.python_version(),
        binary_sha256=p.sha(str(BINARY)), library_sha256=p.sha(str(TOOLS / "libreg_compiler.so")),
        freeze_sha256=p.sha(str(FREEZE)),
        arms=frozen["arms"],
    ))
    print("stage", stage, "ids", len(ids), "shards", 8, flush=True)
    a = run_arm(stage_dir, ids, entries, rows, source, [], "A")
    print("A done cpu", round(a["cpu"], 2), "wall", round(a["wall"], 1), flush=True)
    b = run_arm(stage_dir, ids, entries, rows, source,
                ["--two-stage-frac", "0.45", "--relax-regs", "96"], "B")
    print("B done cpu", round(b["cpu"], 2), "wall", round(b["wall"], 1), flush=True)

    # Independent dual replay of the two candidate CSVs over the frozen subset.
    validation = {}
    for cell, ret in (("A", a), ("B", b)):
        r = p.dual(stage_dir / "subset_puzzles.csv", stage_dir / f"{cell}.csv")
        validation[cell] = r
        p.require(r["python"]["validated"] == 24 and r["python"]["puzzles"] == 24, "replay count " + cell)
        p.require(r["python"]["score"] == sum(map(len, ret["result"].values())), "score " + cell)
        p.require(r["bigint"]["validated"] == 24 and r["bigint"]["score"] == r["python"]["score"],
                  "bigint replay " + cell)

    per = []
    for i in ids:
        H = h0[i]; A = len(a["result"][i]); B = len(b["result"][i])
        per.append(dict(id=i, layer=next(e["layer"] for e in entries if e["id"] == i),
                        H=H, A=A, B=B, A_saved=H - A, B_saved=H - B,
                        A_minus_B=A - B))
    delta = sum(x["A_minus_B"] for x in per)
    largest = max(0, max(x["A_minus_B"] for x in per))
    wins = sum(x["A_minus_B"] > 0 for x in per)
    losses = sum(x["A_minus_B"] < 0 for x in per)
    gate_def = frozen["gate"]["dev"]
    checks = dict(
        sum_A_minus_B=delta >= gate_def["sum_A_minus_B_min"],
        strict_B_wins=wins >= gate_def["strict_B_wins_min"],
        sum_excluding_largest_win=(delta - largest) >= gate_def["sum_excluding_largest_win_min"],
        cpu_ratio=(b["cpu"] / a["cpu"]) <= gate_def["cpu_ratio_max"] if a["cpu"] else False,
        all_legal_and_dual_replayed=all(
            validation[x]["python"]["validated"] == 24 and
            validation[x]["bigint"]["validated"] == 24 for x in ("A", "B")),
        no_invalid_candidates=not a["invalid"] and not b["invalid"],
        no_missing_shard_outputs=not a["missing"] and not b["missing"],
    )
    report = dict(
        stage=stage, ids=ids, per=per,
        sums=dict(H=sum(x["H"] for x in per), A=sum(x["A"] for x in per),
                  B=sum(x["B"] for x in per), A_saved=sum(x["A_saved"] for x in per),
                  B_saved=sum(x["B_saved"] for x in per), sum_A_minus_B=delta,
                  sum_excluding_largest_win=delta - largest, largest_win=largest,
                  strict_B_wins=wins, strict_B_losses=losses,
                  paired_ties=sum(x["A_minus_B"] == 0 for x in per)),
        cpu=dict(A=a["cpu"], B=b["cpu"], ratio=b["cpu"] / a["cpu"],
                 wall_A=a["wall"], wall_B=b["wall"]),
        coverage=dict(A=dict(seen=a["seen"], missing=a["missing"]),
                      B=dict(seen=b["seen"], missing=b["missing"])),
        gate=dict(passed=all(checks.values()), checks=checks),
        validation=validation,
        out_csv_sha256=dict(A=p.sha(str(stage_dir / "A.csv")), B=p.sha(str(stage_dir / "B.csv")),
                            subset_puzzles=p.sha(str(stage_dir / "subset_puzzles.csv")),
                            subset_input=p.sha(str(stage_dir / "subset_input.csv"))),
        artifacts=dict(stage_dir=str(stage_dir)),
    )
    p.save(out, report)
    print(json.dumps({"stage": stage, "sums": report["sums"], "gate": report["gate"],
                      "cpu": report["cpu"]}, indent=2), flush=True)


if __name__ == "__main__":
    main()
