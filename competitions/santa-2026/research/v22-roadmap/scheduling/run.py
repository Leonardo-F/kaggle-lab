#!/usr/bin/env python3
"""Frozen same-CPU-budget scheduling A/B for v22 roadmap thread 3.

Usage (from competitions/santa-2026):
    python3 research/v22-roadmap/scheduling/run.py check
    python3 research/v22-roadmap/scheduling/run.py dev
    python3 research/v22-roadmap/scheduling/run.py holdout   # only after dev gate passes
    python3 research/v22-roadmap/scheduling/run.py holdout-report-only
                                               # explicit report-only re-check after dev failure
    python3 research/v22-roadmap/scheduling/run.py finalize  # rebuild ledger/summary

There is no retry path: an existing stage directory or stage report always
aborts.  The only scheduler input is the probe log line; the operator and seed
are identical in both arms.
"""
from __future__ import annotations

import argparse
import concurrent.futures
import csv
import glob
import hashlib
import json
import os
import platform
import re
import resource
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
REPORT_DIR = ROOT / "docs/reports/v22-scheduling"
VALIDATION_DIR = REPORT_DIR / "validation"
SCRATCH = ROOT / "experiments/v22-roadmap/scheduling"
BINARY = ROOT / "experiments/v21-tools/v21_triwalk_pro"
TOOLS = BINARY.parent
VERIFY = ROOT / "src/verify.py"
REPLAY = ROOT / "research/joint-search/replay.cjs"
COHORTS_PATH = ROOT / "research/v22-roadmap/cohorts.json"
PUZZLES = ROOT / "data/puzzles.csv"
BASELINE = ROOT / "experiments/merged-best-131535.csv"
FREEZE_PATH = HERE / "freeze.json"
HISTORY_EVIDENCE = HERE / "history_evidence.json"
N_SHARDS = 8
MAX_WORKERS = 8

sys.path.insert(0, str(ROOT / "src"))
from algorithms.common import replay as replay_program  # noqa: E402

FREEZE = json.loads(FREEZE_PATH.read_text())
SEED = FREEZE["operator"]["seed"]
T = FREEZE["budget"]["T_per_puzzle_s"]
T_PROBE = FREEZE["budget"]["t_probe_s"]

LOG_LINE = re.compile(
    r"^\s*(scored_\d+):\s+(\d+) -> (\d+) \(d=(-?\d+)\) \|.*?"
    r"rb=(\d+)\(g=(\d+)\) mx=(\d+)\(g=(\d+)\) hc=(\d+)\(g=(\d+)\) beam=(\d+)\(g=(\d+)\)"
)

LEDGER_FIELDS = [
    "stage", "id", "stratum", "H", "A", "B", "saved_A", "saved_B", "A_minus_B", "delta",
    "probe_d", "probe_gain", "probe_diversity", "probe_sum_g", "probe_capped_sum_g",
    "probe_g_rb", "probe_g_mx", "probe_g_hc", "probe_g_beam", "probe_old", "probe_new",
    "probe_len", "probe_saved", "probe_improved", "probe_measurement_ok",
    "selected", "selection_rank",
    "A_allocated_s", "probe_s", "extra_s", "allocated_s", "A_source", "B_source", "source",
]


def utcnow() -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())


def sha_file(path: Path) -> str:
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def compact(obj) -> str:
    return json.dumps(obj, separators=(",", ":"))


def read_rows(path: Path):
    with open(path, newline="") as handle:
        reader = csv.DictReader(handle)
        rows = list(reader)
        return rows, list(reader.fieldnames or [])


def write_csv(path: Path, fieldnames, rows, mode: str = "x"):
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, mode, newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(fieldnames), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def dump_json(path: Path, obj):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, indent=2) + "\n")


def stratum(row) -> str:
    """Same definition as research/v22-roadmap/cohorts.py; read-only copy."""
    starts = json.loads(row["starting_values"])
    if max(starts) > 40:
        return "independent"
    targets = json.loads(row["targets"])
    if any(sum(len(str(x)) == d for x in targets) >= 14 for d in (12, 15, 18)):
        return "bands"
    return "compact"


def ids_sha(ids) -> str:
    return hashlib.sha256("".join(x + "\n" for x in ids).encode()).hexdigest()


def preflight(verbose: bool = True):
    f = FREEZE
    checks = {
        "puzzles": sha_file(PUZZLES) == f["inputs"]["puzzles"]["sha256"],
        "baseline": sha_file(BASELINE) == f["inputs"]["baseline"]["sha256"],
        "cohorts": sha_file(COHORTS_PATH) == f["inputs"]["cohorts"]["sha256"],
        "history_evidence": sha_file(HISTORY_EVIDENCE) == f["rule"]["history_evidence"]["sha256"],
        "binary": sha_file(BINARY) == f["operator"]["binary_sha256"],
        "library": sha_file(TOOLS / "libreg_compiler.so") == f["operator"]["shared_library_sha256"],
        "verify": sha_file(VERIFY) == f["validation"]["verifier"]["sha256"],
        "replay": sha_file(REPLAY) == f["validation"]["replay"]["sha256"],
        "simulator": sha_file(ROOT / "src/simulator.html") == f["validation"]["simulator"]["sha256"],
    }
    cohorts = json.loads(COHORTS_PATH.read_text())
    for stage in ("dev", "holdout"):
        ids = cohorts[stage]
        checks[f"{stage}_ids_sha"] = ids_sha(ids) == cohorts[f"{stage}_sha256"]
        checks[f"{stage}_n"] = len(ids) == f["inputs"]["cohorts"][f"{stage}_n"]
        checks[f"{stage}_subset_csv"] = (
            sha_file(ROOT / f"research/v22-roadmap/{stage}_puzzles.csv")
            == f["inputs"]["cohorts"][f"{stage}_puzzles_csv_sha256"])
    puzzle_rows, _fields = read_rows(PUZZLES)
    by_id = {r["id"]: r for r in puzzle_rows}
    baseline_rows, _bfields = read_rows(BASELINE)
    base_by = {r["id"]: r for r in baseline_rows}
    checks["puzzle_ids_1000"] = len(by_id) == 1000 and len(puzzle_rows) == 1000
    checks["baseline_ids_match"] = set(base_by) == set(by_id)
    base_score = sum(len(json.loads(r["program"])) for r in baseline_rows)
    checks["baseline_score_131535"] = base_score == f["inputs"]["baseline"]["score"]
    for stage in ("dev", "holdout"):
        ids = cohorts[stage]
        checks[f"{stage}_ids_in_puzzles"] = len(set(ids)) == len(ids) and set(ids) <= set(by_id)
    if verbose:
        print(json.dumps({"preflight": checks, "all_ok": all(checks.values())}, indent=2))
    if not all(checks.values()):
        raise SystemExit("freeze/input preflight failed: " + ", ".join(k for k, v in checks.items() if not v))
    return checks


def load_stage_data(stage):
    cohorts = json.loads(COHORTS_PATH.read_text())
    ids = cohorts[stage]
    puzzle_rows, fields = read_rows(PUZZLES)
    by_id = {r["id"]: r for r in puzzle_rows}
    baseline_rows, _ = read_rows(BASELINE)
    base_by = {r["id"]: r for r in baseline_rows}
    base_prog = {pid: json.loads(base_by[pid]["program"]) for pid in ids}
    assert ids_sha(ids) == cohorts[f"{stage}_sha256"]
    assert set(ids) == {r["id"] for r in read_rows(ROOT / f"research/v22-roadmap/{stage}_puzzles.csv")[0]}
    return ids, [by_id[i] for i in ids], by_id, base_prog, fields


def init_stage(stage, ids, rows_by_id, base_prog, fields):
    stage_dir = SCRATCH / stage
    if stage_dir.exists():
        raise SystemExit(f"stage directory exists (no retries): {stage_dir}")
    if (REPORT_DIR / f"{stage}.json").exists():
        raise SystemExit(f"stage report exists (no retries): {REPORT_DIR / f'{stage}.json'}")
    REPORT_DIR.mkdir(parents=True, exist_ok=True)
    VALIDATION_DIR.mkdir(parents=True, exist_ok=True)
    stage_dir.mkdir(parents=True)
    write_csv(stage_dir / "subset_puzzles.csv", fields, [rows_by_id[i] for i in ids])
    write_csv(stage_dir / "subset_input.csv", ["id", "program"],
              [{"id": i, "program": compact(base_prog[i])} for i in ids])
    started = {
        "stage": stage, "started_at_utc": utcnow(), "freeze_sha256": sha_file(FREEZE_PATH),
        "history_evidence_sha256": sha_file(HISTORY_EVIDENCE),
        "cohort_ids_sha256": ids_sha(ids), "ids": ids,
        "puzzles_sha256": sha_file(PUZZLES), "baseline_sha256": sha_file(BASELINE),
        "binary_sha256": sha_file(BINARY),
        "library_sha256": sha_file(TOOLS / "libreg_compiler.so"),
        "platform": platform.platform(), "python": platform.python_version(),
        "cpu_count": os.cpu_count(),
        "node": subprocess.check_output(["node", "-v"], text=True).strip(),
        "seed": SEED, "flags": FREEZE["operator"]["flags"], "time_per_puzzle_s": T,
        "probe_s": T_PROBE, "K": FREEZE["budget"][stage]["K"],
    }
    dump_json(stage_dir / "started.json", started)
    return stage_dir


def child_env():
    env = os.environ.copy()
    prefix = str(TOOLS)
    for key in ("DYLD_LIBRARY_PATH", "LD_LIBRARY_PATH"):
        env[key] = prefix + (":" + env[key] if env.get(key) else "")
    for key in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS"):
        env[key] = "1"
    return env


def run_shards(work_dir: Path, ids, subset_puzzles: Path, input_csv: Path, time_s: float):
    """Run v21.6 on ids in <=8 concurrent single-thread processes; return raw results."""
    if work_dir.exists():
        raise SystemExit(f"shard work directory exists: {work_dir}")
    work_dir.mkdir(parents=True)
    shards = [list(ids[k::N_SHARDS]) for k in range(N_SHARDS)]
    env = child_env()
    before = resource.getrusage(resource.RUSAGE_CHILDREN)
    t0 = time.time()

    def one(k, shard):
        if not shard:
            return {"k": k, "ids": [], "out": None, "log": None, "rc": None}
        ids_file = work_dir / f"ids-{k:02d}.txt"
        out_file = work_dir / f"out-{k:02d}.csv"
        log_file = work_dir / f"log-{k:02d}.txt"
        ids_file.write_text("\n".join(shard) + "\n")
        cmd = [str(BINARY), "--puzzles", str(subset_puzzles), "--in-csv", str(input_csv),
               "--ids-file", str(ids_file), "--out-csv", str(out_file),
               "--time", str(time_s), "--seed", str(SEED),
               "--threads", "1", "--cpu", "--multi-temp"]
        timeout = time_s * len(shard) + 90
        with open(log_file, "w") as log:
            proc = subprocess.run(cmd, env=env, stdout=log, stderr=subprocess.STDOUT,
                                  timeout=timeout)
        if proc.returncode:
            raise RuntimeError(f"v21 shard {k} failed rc={proc.returncode}: {log_file}")
        return {"k": k, "ids": shard, "out": out_file, "log": log_file, "rc": 0}

    with concurrent.futures.ThreadPoolExecutor(max_workers=MAX_WORKERS) as pool:
        results = list(pool.map(lambda arg: one(*arg), enumerate(shards)))
    after = resource.getrusage(resource.RUSAGE_CHILDREN)
    cpu = (after.ru_utime - before.ru_utime) + (after.ru_stime - before.ru_stime)
    wall = time.time() - t0

    seen = []
    programs = {}
    parse_errors = []
    duplicates = []
    for result in results:
        if result["out"] is None:
            continue
        if not result["out"].exists():
            continue
        rows, _ = read_rows(result["out"])
        for row in rows:
            pid = row["id"]
            if pid not in set(ids):
                raise RuntimeError(f"unexpected id in shard output: {pid}")
            if pid in seen:
                duplicates.append(pid)
            seen.append(pid)
            try:
                programs[pid] = json.loads(row["program"])
            except Exception as exc:  # malformed row: never accept, but remember it
                parse_errors.append({"id": pid, "error": f"json: {exc!r}"})
    missing = [i for i in ids if i not in set(seen)]
    requested = sum(len(s) for s in shards) * float(time_s)
    return {
        "work_dir": str(work_dir), "shards": results, "requested_cpu_s": requested,
        "measured_cpu_s": cpu, "wall_s": wall,
        "seen": seen, "missing": missing, "duplicates": duplicates,
        "programs": programs, "parse_errors": parse_errors,
    }


def replay_error(row, program):
    try:
        replay_program(row, program)
        return None
    except Exception as exc:
        return repr(exc)


def parse_probe_features(work_dir: Path, ids):
    idset = set(ids)
    feats = {}
    dup = []
    for filename in sorted(glob.glob(str(work_dir / "log-*.txt"))):
        with open(filename, errors="replace") as handle:
            for line in handle:
                m = LOG_LINE.match(line)
                if not m:
                    continue
                g = m.groups()
                pid = g[0]
                if pid not in idset:
                    continue
                if pid in feats:
                    dup.append(pid)
                    continue
                fam = {"rb": int(g[5]), "mx": int(g[7]), "hc": int(g[9]), "beam": int(g[11])}
                d = int(g[3])
                feats[pid] = {
                    "probe_d": d,
                    "probe_gain": max(0, -d),
                    "probe_old": int(g[1]),
                    "probe_new": int(g[2]),
                    "probe_g_rb": fam["rb"], "probe_g_mx": fam["mx"],
                    "probe_g_hc": fam["hc"], "probe_g_beam": fam["beam"],
                    "probe_diversity": sum(v > 0 for v in fam.values()),
                    "probe_sum_g": sum(fam.values()),
                    "probe_capped_sum_g": min(sum(fam.values()), 500),
                }
    return feats, [i for i in ids if i not in feats], dup


def rank_ids(ids, feats):
    return sorted(ids, key=lambda pid: (
        -feats[pid]["probe_gain"], -feats[pid]["probe_diversity"],
        -feats[pid]["probe_capped_sum_g"],
        hashlib.sha256(pid.encode()).hexdigest()))


def write_answers(path: Path, ids, programs):
    write_csv(path, ["id", "program"],
              [{"id": i, "program": compact(programs[i])} for i in ids])


def run_uniform(stage, stage_dir, ids, rows_by_id, base_prog):
    res = run_shards(stage_dir / "A", ids, stage_dir / "subset_puzzles.csv",
                     stage_dir / "subset_input.csv", T)
    best = {i: base_prog[i] for i in ids}
    sources = {i: "baseline" for i in ids}
    invalid = list(res["parse_errors"])
    for pid in ids:
        program = res["programs"].get(pid)
        if program is None:
            continue
        err = replay_error(rows_by_id[pid], program)
        if err:
            invalid.append({"id": pid, "error": err})
            continue
        if len(program) < len(best[pid]):
            best[pid] = program
            sources[pid] = "v21_uniform_3s"
    write_answers(stage_dir / "A.csv", ids, best)
    return {
        "best": best, "sources": sources, "invalid": invalid,
        "run": {k: res[k] for k in ("requested_cpu_s", "measured_cpu_s", "wall_s",
                                     "missing", "duplicates", "seen", "shards")},
    }


def run_adaptive(stage, stage_dir, ids, rows_by_id, base_prog, K):
    # 1 s probe on every id.
    probe = run_shards(stage_dir / "B_probe", ids, stage_dir / "subset_puzzles.csv",
                       stage_dir / "subset_input.csv", T_PROBE)
    feats, feat_missing, feat_dup = parse_probe_features(stage_dir / "B_probe", ids)
    probe_best = {i: base_prog[i] for i in ids}
    probe_sources = {i: "baseline" for i in ids}
    invalid_probe = list(probe["parse_errors"])
    for pid in ids:
        program = probe["programs"].get(pid)
        if program is None:
            continue
        err = replay_error(rows_by_id[pid], program)
        if err:
            invalid_probe.append({"id": pid, "error": err})
            continue
        if len(program) < len(probe_best[pid]):
            probe_best[pid] = program
            probe_sources[pid] = "v21_probe_1s"

    # Measurement consistency: the logged (old, new, d) must agree with the
    # baseline and with the candidate bytes that v21 wrote.
    consistency = {}
    for pid in ids:
        f = feats.get(pid)
        if f is None:
            consistency[pid] = False
            continue
        raw = probe["programs"].get(pid)
        consistency[pid] = (
            f["probe_old"] == len(base_prog[pid])
            and f["probe_new"] == f["probe_old"] + f["probe_d"]
            and raw is not None and len(raw) == f["probe_new"]
            and f["probe_gain"] == len(base_prog[pid]) - len(probe_best[pid])
        )

    order = rank_ids(ids, feats) if len(feats) == len(ids) else []
    selected = order[:K]
    rank_of = {pid: rank + 1 for rank, pid in enumerate(order)}
    extra_s = (len(ids) * T - len(ids) * T_PROBE) / K

    # Top-up input: all N rows, selected rows use the accepted probe program.
    write_csv(stage_dir / "subset_input_topup.csv", ["id", "program"],
              [{"id": i, "program": compact(probe_best[i])} for i in ids])
    topup = run_shards(stage_dir / "B_topup", selected,
                       stage_dir / "subset_puzzles.csv",
                       stage_dir / "subset_input_topup.csv", extra_s)
    best = dict(probe_best)
    sources = dict(probe_sources)
    invalid_topup = list(topup["parse_errors"])
    for pid in selected:
        program = topup["programs"].get(pid)
        if program is None:
            continue
        err = replay_error(rows_by_id[pid], program)
        if err:
            invalid_topup.append({"id": pid, "error": err})
            continue
        if len(program) < len(best[pid]):
            best[pid] = program
            sources[pid] = "v21_adaptive_topup_8s"
    write_answers(stage_dir / "B.csv", ids, best)
    return {
        "best": best, "probe_best": probe_best, "sources": sources,
        "probe_sources": probe_sources, "features": feats,
        "feature_missing": feat_missing, "feature_duplicates": feat_dup,
        "consistency": consistency, "order": order, "selected": selected,
        "rank_of": rank_of,
        "invalid_probe": invalid_probe, "invalid_topup": invalid_topup,
        "probe_run": {k: probe[k] for k in ("requested_cpu_s", "measured_cpu_s", "wall_s",
                                             "missing", "duplicates", "seen", "shards")},
        "topup_run": {k: topup[k] for k in ("requested_cpu_s", "measured_cpu_s", "wall_s",
                                             "missing", "duplicates", "seen", "shards")},
        "extra_s": extra_s,
    }


def validate_arm(stage, stage_dir, ids, arm, csv_path):
    py_report = VALIDATION_DIR / f"{stage}-{arm}.python.json"
    js_report = VALIDATION_DIR / f"{stage}-{arm}.bigint.json"
    py = subprocess.run(
        [sys.executable, str(VERIFY), str(stage_dir / "subset_puzzles.csv"), str(csv_path),
         "--report", str(py_report)],
        check=True, capture_output=True, text=True)
    js = subprocess.run(
        ["node", str(REPLAY), str(stage_dir / "subset_puzzles.csv"), str(csv_path)],
        check=True, capture_output=True, text=True)
    js_report.write_text(js.stdout)
    py_json = json.loads(py_report.read_text())
    js_json = json.loads(js.stdout)
    sub_rows, _ = read_rows(csv_path)
    sub_ids = [r["id"] for r in sub_rows]
    arm_total = sum(len(json.loads(r["program"])) for r in sub_rows)
    shared = ("puzzles", "validated", "score", "max_steps", "submission_sha256", "puzzles_sha256")
    return {
        "python": py_json, "bigint": js_json,
        "python_report": str(py_report), "bigint_report": str(js_report),
        "ids_in_order": sub_ids == list(ids),
        "all_ids_once": sorted(sub_ids) == sorted(ids),
        "arm_total_from_csv": arm_total,
        "python_ok": (py_json.get("puzzles") == len(ids)
                      and py_json.get("validated") == len(ids)
                      and py_json.get("score") == arm_total),
        "bigint_ok": (js_json.get("puzzles") == len(ids)
                      and js_json.get("validated") == len(ids)
                      and js_json.get("score") == arm_total),
        "agree": all(py_json.get(k) == js_json.get(k) for k in shared),
        "simulator_sha256_matches_freeze": (
            js_json.get("simulator_sha256") == FREEZE["validation"]["simulator"]["sha256"]),
    }


def stage_gate(stage, sums, cpu, val_a, val_b, invalid, coverage, features):
    g = FREEZE["gate"][stage]
    n = FREEZE["inputs"]["cohorts"][f"{stage}_n"]
    k = FREEZE["budget"][stage]["K"]
    checks = {
        "sum_delta_ge_min": sums["sum_delta"] >= g["sum_delta_min"],
        "strict_B_wins_ge_min": sums["strict_B_wins"] >= g["strict_B_wins_min"],
        "sum_delta_excluding_largest_ge_min":
            sums["sum_delta_excluding_largest"] >= g["sum_delta_excluding_largest_B_gain_min"],
        "measured_cpu_within_2pct": abs(cpu["ratio_measured"] - 1.0)
            <= g["measured_cpu_abs_relative_deviation_max"],
        "requested_cpu_equal_exactly": cpu["A_requested_s"] == cpu["B_requested_s"],
        "both_arms_python_verify_validated": val_a["python_ok"] and val_b["python_ok"],
        "both_arms_node_replay_validated": val_a["bigint_ok"] and val_b["bigint_ok"],
        "validate_and_replay_json_agree": val_a["agree"] and val_b["agree"],
        "arm_ids_and_only_ids_covered": val_a["ids_in_order"] and val_b["ids_in_order"],
        "no_invalid_candidates": not invalid["A"] and not invalid["B_probe"] and not invalid["B_topup"],
        "no_missing_shard_outputs": (not coverage["A"]["missing"]
                                      and not coverage["B_probe"]["missing"]
                                      and not coverage["B_topup"]["missing"]),
        "no_duplicate_shard_outputs": (not coverage["A"]["duplicates"]
                                        and not coverage["B_probe"]["duplicates"]
                                        and not coverage["B_topup"]["duplicates"]),
        "probe_successfully_measured_for_all_ids": len(features) == n
            and all(features[i].get("probe_measurement_ok", False) for i in features)
            and coverage["probe_consistency_n"] == n,
        "rule_tops_up_exactly_K_ids": coverage["selected_n"] == k
            and coverage["B_topup"]["seen_n"] == k,
    }
    return {"passed": all(checks.values()), "checks": checks}


def run_stage(stage, protocol_note=None):
    preflight()
    ids, subset_rows, rows_by_id, base_prog, fields = load_stage_data(stage)
    stage_dir = init_stage(stage, ids, rows_by_id, base_prog, fields)
    K = FREEZE["budget"][stage]["K"]
    print(f"stage={stage} n={len(ids)} K={K} T={T} probe={T_PROBE}", flush=True)

    print("A uniform ...", flush=True)
    a = run_uniform(stage, stage_dir, ids, rows_by_id, base_prog)
    print("A cpu measured", round(a["run"]["measured_cpu_s"], 3), "requested",
          a["run"]["requested_cpu_s"], flush=True)
    print("B adaptive ...", flush=True)
    b = run_adaptive(stage, stage_dir, ids, rows_by_id, base_prog, K)
    print("B probe cpu", round(b["probe_run"]["measured_cpu_s"], 3),
          "topup cpu", round(b["topup_run"]["measured_cpu_s"], 3), flush=True)

    val_a = validate_arm(stage, stage_dir, ids, "A", stage_dir / "A.csv")
    val_b = validate_arm(stage, stage_dir, ids, "B", stage_dir / "B.csv")

    per = []
    for pid in ids:
        H = len(base_prog[pid])
        A = len(a["best"][pid])
        B = len(b["best"][pid])
        f = b["features"].get(pid, {})
        selected = pid in b["selected"]
        entry = {
            "stage": stage, "id": pid, "stratum": stratum(rows_by_id[pid]),
            "H": H, "A": A, "B": B, "saved_A": H - A, "saved_B": H - B,
            "A_minus_B": A - B, "delta": (H - B) - (H - A),
            "probe_d": f.get("probe_d"), "probe_gain": f.get("probe_gain"),
            "probe_diversity": f.get("probe_diversity"),
            "probe_sum_g": f.get("probe_sum_g"),
            "probe_capped_sum_g": f.get("probe_capped_sum_g"),
            "probe_g_rb": f.get("probe_g_rb"), "probe_g_mx": f.get("probe_g_mx"),
            "probe_g_hc": f.get("probe_g_hc"), "probe_g_beam": f.get("probe_g_beam"),
            "probe_old": f.get("probe_old"), "probe_new": f.get("probe_new"),
            "probe_len": len(b["probe_best"][pid]),
            "probe_saved": H - len(b["probe_best"][pid]),
            "probe_improved": len(b["probe_best"][pid]) < H,
            "probe_measurement_ok": bool(b["consistency"].get(pid, False)),
            "selected": selected, "selection_rank": b["rank_of"].get(pid),
            "A_allocated_s": T, "probe_s": T_PROBE, "extra_s": b["extra_s"] if selected else 0.0,
            "allocated_s": T_PROBE + (b["extra_s"] if selected else 0.0),
            "A_source": a["sources"][pid], "B_source": b["sources"][pid],
            "source": f"A={a['sources'][pid]};B={b['sources'][pid]}",
        }
        per.append(entry)

    sums = {
        "H": sum(x["H"] for x in per), "A": sum(x["A"] for x in per),
        "B": sum(x["B"] for x in per), "saved_A": sum(x["saved_A"] for x in per),
        "saved_B": sum(x["saved_B"] for x in per),
        "sum_delta": sum(x["delta"] for x in per),
        "strict_B_wins": sum(x["delta"] > 0 for x in per),
        "strict_B_losses": sum(x["delta"] < 0 for x in per),
        "ties": sum(x["delta"] == 0 for x in per),
        "largest_B_gain": max([0] + [x["delta"] for x in per]),
        "sum_delta_excluding_largest": sum(x["delta"] for x in per) - max([0] + [x["delta"] for x in per]),
        "A_improved": sum(x["saved_A"] > 0 for x in per),
        "B_improved": sum(x["saved_B"] > 0 for x in per),
        "B_probe_improved": sum(x["probe_improved"] for x in per),
    }
    cpu = {
        "A_requested_s": a["run"]["requested_cpu_s"],
        "B_requested_s": b["probe_run"]["requested_cpu_s"] + b["topup_run"]["requested_cpu_s"],
        "A_measured_s": a["run"]["measured_cpu_s"],
        "B_probe_measured_s": b["probe_run"]["measured_cpu_s"],
        "B_topup_measured_s": b["topup_run"]["measured_cpu_s"],
        "B_measured_s": b["probe_run"]["measured_cpu_s"] + b["topup_run"]["measured_cpu_s"],
        "A_wall_s": a["run"]["wall_s"],
        "B_probe_wall_s": b["probe_run"]["wall_s"],
        "B_topup_wall_s": b["topup_run"]["wall_s"],
    }
    cpu["ratio_measured"] = cpu["B_measured_s"] / cpu["A_measured_s"]
    cpu["abs_relative_deviation"] = abs(cpu["ratio_measured"] - 1.0)
    cpu["ratio_requested"] = cpu["B_requested_s"] / cpu["A_requested_s"]

    invalid = {"A": a["invalid"], "B_probe": b["invalid_probe"], "B_topup": b["invalid_topup"]}
    coverage = {
        "A": {"seen_n": len(a["run"]["seen"]), "missing": a["run"]["missing"],
              "duplicates": a["run"]["duplicates"]},
        "B_probe": {"seen_n": len(b["probe_run"]["seen"]), "missing": b["probe_run"]["missing"],
                    "duplicates": b["probe_run"]["duplicates"]},
        "B_topup": {"seen_n": len(b["topup_run"]["seen"]), "missing": b["topup_run"]["missing"],
                    "duplicates": b["topup_run"]["duplicates"]},
        "selected_n": len(b["selected"]),
        "probe_consistency_n": sum(b["consistency"].values()),
        "feature_duplicates": b["feature_duplicates"],
        "feature_missing": b["feature_missing"],
    }
    features = {}
    for pid in ids:
        if pid in b["features"]:
            f = dict(b["features"][pid])
            f["probe_measurement_ok"] = bool(b["consistency"].get(pid, False))
            features[pid] = f
    gate = stage_gate(stage, sums, cpu, val_a, val_b, invalid, coverage, features)

    report = {
        "stage": stage, "finished_at_utc": utcnow(), "freeze_sha256": sha_file(FREEZE_PATH),
        "seed": SEED, "flags": FREEZE["operator"]["flags"],
        "history_evidence_sha256": sha_file(HISTORY_EVIDENCE),
        "protocol_note": protocol_note,
        "ids": ids, "N": len(ids), "K": K, "selected": b["selected"],
        "selection_ranking": b["order"],
        "rule": FREEZE["rule"]["rank"],
        "budget": FREEZE["budget"][stage],
        "sums": sums, "cpu": cpu, "gate": gate,
        "per": per, "coverage": coverage, "invalid": invalid,
        "validation": {"A": val_a, "B": val_b},
        "run_dir": str(stage_dir),
        "csv_sha256": {"A": sha_file(stage_dir / "A.csv"), "B": sha_file(stage_dir / "B.csv"),
                        "subset_puzzles": sha_file(stage_dir / "subset_puzzles.csv"),
                        "subset_input": sha_file(stage_dir / "subset_input.csv")},
        "probe_features": features,
    }
    dump_json(REPORT_DIR / f"{stage}.json", report)
    refresh_summary()
    print(json.dumps({"stage": stage, "sums": sums, "cpu": cpu,
                      "gate": gate["passed"], "gate_checks": gate["checks"]}, indent=2),
          flush=True)
    return report


def _stage_summary(report):
    return {
        "ran": True, "gate_passed": report["gate"]["passed"],
        "N": report["N"], "K": report["K"], "selected": report["selected"],
        "H_sum": report["sums"]["H"], "A_sum": report["sums"]["A"], "B_sum": report["sums"]["B"],
        "saved_A_sum": report["sums"]["saved_A"], "saved_B_sum": report["sums"]["saved_B"],
        "sum_delta": report["sums"]["sum_delta"],
        "strict_B_wins": report["sums"]["strict_B_wins"],
        "strict_B_losses": report["sums"]["strict_B_losses"],
        "ties": report["sums"]["ties"],
        "largest_B_gain": report["sums"]["largest_B_gain"],
        "sum_delta_excluding_largest": report["sums"]["sum_delta_excluding_largest"],
        "cpu": report["cpu"], "gate_checks": report["gate"]["checks"],
        "validation": {
            "A": {"python_ok": report["validation"]["A"]["python_ok"],
                  "bigint_ok": report["validation"]["A"]["bigint_ok"],
                  "agree": report["validation"]["A"]["agree"]},
            "B": {"python_ok": report["validation"]["B"]["python_ok"],
                  "bigint_ok": report["validation"]["B"]["bigint_ok"],
                  "agree": report["validation"]["B"]["agree"]},
        },
        "protocol_note": report.get("protocol_note"),
        "report": f"docs/reports/v22-scheduling/{report['stage']}.json",
    }


def refresh_summary():
    stages = {}
    ledger = []
    for stage in ("dev", "holdout"):
        path = REPORT_DIR / f"{stage}.json"
        if path.exists():
            report = json.loads(path.read_text())
            stages[stage] = _stage_summary(report)
            ledger.extend(report["per"])
    dev = stages.get("dev")
    holdout = stages.get("holdout")
    if dev is not None and holdout is None:
        if dev["gate_passed"]:
            holdout = {"ran": False, "reason": "not yet run (dev passed; holdout command pending)"}
        else:
            holdout = {"ran": False, "reason": "dev gate failed; protocol says stop, holdout not run"}
    deviation = None
    if dev is not None and holdout is not None and not dev["gate_passed"]:
        # This branch only exists because the user explicitly asked for a
        # report-only confirmatory re-check after the frozen dev gate failed.
        holdout["role"] = "report-only confirmatory re-check after dev gate failure"
        holdout["counts_as_frozen_gate_pass"] = False
        holdout["dev_gate_passed"] = False
        deviation = {
            "dev_gate_failed": True,
            "holdout_run_role": "report-only confirmatory re-check",
            "reason": "explicit user request after dev gate failure",
            "frozen_gate_or_rule_changed": False,
            "counts_as_frozen_gate_pass": False,
        }
    summary = {
        "schema": 1, "study": FREEZE["study"], "generated_at_utc": utcnow(),
        "freeze_sha256": sha_file(FREEZE_PATH), "baseline_score": FREEZE["inputs"]["baseline"]["score"],
        "seed": SEED, "T_per_puzzle_s": T, "t_probe_s": T_PROBE,
        "rule": FREEZE["rule"]["rank"],
        "dev": dev, "holdout": holdout,
        "protocol_deviation": deviation,
        "protocol_outcome": (
            "dev gate failed; frozen protocol stops. Holdout was subsequently run as a "
            "report-only confirmatory re-check at explicit user request and is not a "
            "pre-registered gate pass." if deviation else None),
        "ledger_json": "docs/reports/v22-scheduling/ledger.json",
        "ledger_csv": "docs/reports/v22-scheduling/ledger.csv",
        "report": "docs/reports/v22-scheduling/report.md",
        "validation_dir": "docs/reports/v22-scheduling/validation",
    }
    dump_json(REPORT_DIR / "summary.json", summary)
    if ledger:
        dump_json(REPORT_DIR / "ledger.json", ledger)
        rows = [{k: row.get(k) for k in LEDGER_FIELDS} for row in ledger]
        write_csv(REPORT_DIR / "ledger.csv", LEDGER_FIELDS, rows, mode="w")
    print("wrote summary/ledger", flush=True)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("command", choices=("check", "dev", "holdout", "holdout-report-only", "finalize"))
    args = ap.parse_args()
    if args.command == "check":
        preflight()
        return
    if args.command == "finalize":
        refresh_summary()
        return
    if args.command == "holdout":
        dev_path = REPORT_DIR / "dev.json"
        if not dev_path.exists():
            raise SystemExit("dev report missing; cannot run holdout")
        dev = json.loads(dev_path.read_text())
        if not dev.get("gate", {}).get("passed"):
            raise SystemExit("dev gate failed; holdout is locked")
    if args.command == "holdout-report-only":
        dev_path = REPORT_DIR / "dev.json"
        if not dev_path.exists():
            raise SystemExit("dev report missing; cannot run holdout")
        dev = json.loads(dev_path.read_text())
        if dev.get("gate", {}).get("passed"):
            raise SystemExit("dev gate passed; use the normal holdout command")
        note = ("User-requested report-only confirmatory holdout after the dev gate failed. "
                "The frozen rule, budget and thresholds are unchanged; this is not a "
                "pre-registered gate pass and does not overturn the dev failure.")
        run_stage("holdout", protocol_note=note)
        return
    run_stage(args.command)


if __name__ == "__main__":
    main()
