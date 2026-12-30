#!/usr/bin/env python3
"""v21.6 value-set-variants pass from the 131,503 research candidate.

8 single-thread shards, ``--cpu --multi-temp --threads 1``, one fixed seed,
10 CPU seconds per puzzle, ``--variants-jsonl`` pointing at the expanded
value-set pool.  Only strictly shorter and replay-legal candidates replace
the input on a per-puzzle basis.

Concurrency gate: an 8-shard pass is submitted, but only ``--initial-jobs``
shards run while the lead's own pass is still alive (its summary.json is
absent).  As soon as ``--lead-summary`` appears (or ``--gate-max-wait``
elapses) all 8 shards may run.  This keeps the machine from being
oversubscribed for the whole pass.

After merging it runs the two independent full-set validators
(``src/verify.py`` and ``research/joint-search/replay.cjs``) and writes a
per-puzzle ledger covering all 1,000 puzzles.
"""
from __future__ import annotations

import argparse
import concurrent.futures
import csv
import hashlib
import json
import os
import resource
import subprocess
import sys
import threading
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
BINARY = ROOT / "experiments/v21-tools/v21_triwalk_pro"
TOOLS = BINARY.parent
DEFAULT_INPUT = ROOT / "experiments/v22-roadmap/merged-v22-best-131503.csv"
DEFAULT_OUTDIR = ROOT / "experiments/v23-next/variants"
DEFAULT_VARIANTS = DEFAULT_OUTDIR / "variants.jsonl"
DEFAULT_LEAD_SUMMARY = ROOT / "experiments/v23-next/lead/pass1/summary.json"
PUZZLES = ROOT / "data/puzzles.csv"

sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from build_pool import load_puzzles, replay_values  # noqa: E402
from algorithms.cone_graph import replay as cone_replay  # noqa: E402


def sha256_file(path, bufsize=1 << 20):
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        while True:
            b = fh.read(bufsize)
            if not b:
                break
            h.update(b)
    return h.hexdigest()


def read_progs(path):
    with open(path, newline="") as fh:
        return {r["id"]: json.loads(r["program"]) for r in csv.DictReader(fh)}


def write_csv(path, ids, progs):
    with open(path, "w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["id", "program"])
        for pid in ids:
            w.writerow([pid, json.dumps(progs[pid], separators=(",", ":"))])


def cpu_children():
    r = resource.getrusage(resource.RUSAGE_CHILDREN)
    return r.ru_utime + r.ru_stime


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--input", default=str(DEFAULT_INPUT))
    ap.add_argument("--outdir", default=str(DEFAULT_OUTDIR))
    ap.add_argument("--variants-jsonl", default=str(DEFAULT_VARIANTS))
    ap.add_argument("--time", type=float, default=10.0)
    ap.add_argument("--seed", type=int, default=20261231)
    ap.add_argument("--shards", type=int, default=8)
    ap.add_argument("--initial-jobs", type=int, default=4,
                    help="concurrency allowed while the lead pass is alive")
    ap.add_argument("--lead-summary", default=str(DEFAULT_LEAD_SUMMARY))
    ap.add_argument("--gate-max-wait", type=float, default=2400.0,
                    help="after this many seconds without lead summary, allow all shards")
    ap.add_argument("--poll", type=float, default=15.0)
    ap.add_argument("--validate-only", action="store_true")
    a = ap.parse_args()

    out = Path(a.outdir)
    out.mkdir(parents=True, exist_ok=True)
    shard_dir = out / "shards"
    shard_dir.mkdir(parents=True, exist_ok=True)
    inp = Path(a.input)
    variants_path = Path(a.variants_jsonl)
    puzzles = load_puzzles(PUZZLES)
    base = read_progs(inp)
    ids = list(base)
    if set(ids) != set(puzzles):
        raise SystemExit("input ids do not match puzzles")
    input_score = sum(len(v) for v in base.values())
    lead_summary = Path(a.lead_summary)

    t_start = time.time()
    gate_log = out / "gate.log"
    run_info = dict(
        started_at=time.strftime("%Y-%m-%dT%H:%M:%S%z"),
        input=str(inp.resolve()), input_sha256=sha256_file(inp),
        input_score=input_score, seed=a.seed, time=a.time,
        shards=a.shards, initial_jobs=a.initial_jobs,
        lead_summary_exists_at_launch=lead_summary.exists(),
        variants_jsonl=str(variants_path.resolve()),
        variants_sha256=sha256_file(variants_path),
        variants_records=sum(1 for _ in open(variants_path)),
    )
    print(json.dumps(run_info, indent=2), flush=True)

    if not a.validate_only:
        shards = [[] for _ in range(a.shards)]
        for i, pid in enumerate(ids):
            shards[i % a.shards].append(pid)
        for k, sh in enumerate(shards):
            (shard_dir / f"ids-{k:02d}.txt").write_text("\n".join(sh) + "\n")
        env = dict(os.environ)
        env["DYLD_LIBRARY_PATH"] = str(TOOLS) + ":" + env.get("DYLD_LIBRARY_PATH", "")
        env["LD_LIBRARY_PATH"] = str(TOOLS) + ":" + env.get("LD_LIBRARY_PATH", "")
        env["OMP_NUM_THREADS"] = "1"

        cond = threading.Condition()
        gate = dict(active=0, limit=min(a.initial_jobs, a.shards), lead_seen=False)
        gate_events = [f"{time.strftime('%H:%M:%S')} launch: limit={gate['limit']} "
                       f"lead_summary_exists={lead_summary.exists()}"]
        gate_log.write_text("\n".join(gate_events) + "\n")

        def log_event(msg):
            with cond:
                gate_events.append(f"{time.strftime('%H:%M:%S')} {msg}")
                gate_log.write_text("\n".join(gate_events) + "\n")

        def acquire():
            with cond:
                while gate["active"] >= gate["limit"]:
                    cond.wait()
                gate["active"] += 1

        def release():
            with cond:
                gate["active"] -= 1
                cond.notify_all()

        def monitor():
            while not lead_summary.exists():
                if time.time() - t_start >= a.gate_max_wait:
                    with cond:
                        if gate["limit"] < a.shards:
                            gate["limit"] = a.shards
                            log_event(f"gate timeout {a.gate_max_wait}s: limit={a.shards}")
                            cond.notify_all()
                    return
                time.sleep(min(a.poll, max(0.5, a.gate_max_wait)))
            with cond:
                if gate["limit"] < a.shards:
                    gate["limit"] = a.shards
                    log_event(f"lead summary appeared: limit={a.shards}")
                    cond.notify_all()

        mon = threading.Thread(target=monitor, daemon=True)
        mon.start()

        shard_t0 = {}
        shard_t1 = {}

        def one(k):
            acquire()
            shard_t0[k] = time.time()
            try:
                idsf = shard_dir / f"ids-{k:02d}.txt"
                outf = shard_dir / f"out-{k:02d}.csv"
                logf = shard_dir / f"log-{k:02d}.txt"
                cmd = [str(BINARY), "--puzzles", str(PUZZLES), "--in-csv", str(inp.resolve()),
                       "--ids-file", str(idsf.resolve()), "--out-csv", str(outf.resolve()),
                       "--time", str(a.time), "--seed", str(a.seed), "--threads", "1",
                       "--cpu", "--multi-temp", "--variants-jsonl", str(variants_path.resolve())]
                with logf.open("w") as log:
                    r = subprocess.run(cmd, env=env, cwd=str(ROOT), stdout=log,
                                       stderr=subprocess.STDOUT,
                                       timeout=a.time * len(shards[k]) * 3 + 1800)
                if r.returncode:
                    raise SystemExit(f"shard {k} rc {r.returncode}")
            finally:
                shard_t1[k] = time.time()
                release()
            return k

        cpu0 = cpu_children()
        with concurrent.futures.ThreadPoolExecutor(max_workers=a.shards) as ex:
            list(ex.map(one, range(a.shards)))
        cpu_used = cpu_children() - cpu0
        mon.join(timeout=1)

        # ---- merge: strictly shorter + replay legal only ----
        got = {}
        seen = set()
        cand_len = {}
        cand_shard = {}
        invalid = 0
        for k in range(a.shards):
            for r in csv.DictReader(open(shard_dir / f"out-{k:02d}.csv", newline="")):
                pid = r["id"]
                if pid not in base:
                    continue
                seen.add(pid)
                p = json.loads(r["program"])
                if pid not in cand_len or len(p) < cand_len[pid]:
                    cand_len[pid] = len(p)
                    cand_shard[pid] = k
                try:
                    replay_values(puzzles[pid], p)
                    cone_replay((puzzles[pid][0], puzzles[pid][1],
                                 puzzles[pid][2], puzzles[pid][3]), p)
                except Exception:
                    invalid += 1
                    continue
                if len(p) < len(got.get(pid, base[pid])):
                    got[pid] = p
        merged = {pid: got.get(pid, base[pid]) for pid in ids}
        out_csv = out / "out.csv"
        write_csv(out_csv, ids, merged)
        input_sha = run_info["input_sha256"]
    else:
        out_csv = out / "out.csv"
        merged = read_progs(out_csv)
        seen = set(merged)
        got = {}
        cand_len, cand_shard = {}, {}
        invalid = 0
        cpu_used = None
        shard_t0, shard_t1 = {}, {}
        if not out_csv.exists():
            raise SystemExit("--validate-only needs out.csv")

    score = sum(len(v) for v in merged.values())
    improved_ids = [pid for pid in ids if len(merged[pid]) < len(base[pid])]
    saved = input_score - score

    # ---- independent validation (both full 1000) ----
    py_report = out / "verify.python.json"
    js_report = out / "replay.bigint.json"
    v1 = subprocess.run([sys.executable, str(ROOT / "src/verify.py"),
                         str(PUZZLES), str(out_csv), "--report", str(py_report)],
                        cwd=str(ROOT), capture_output=True, text=True)
    py = json.loads(py_report.read_text()) if py_report.exists() else {}
    v2 = subprocess.run(["node", str(ROOT / "research/joint-search/replay.cjs"),
                         str(PUZZLES), str(out_csv)],
                        cwd=str(ROOT), capture_output=True, text=True)
    js = json.loads(v2.stdout) if v2.returncode == 0 else {}
    if v2.returncode == 0:
        js_report.write_text(json.dumps(js, indent=2) + "\n")
    py_ok = (v1.returncode == 0 and py.get("validated") == 1000
             and py.get("puzzles") == 1000 and py.get("score") == score)
    js_ok = (v2.returncode == 0 and js.get("validated") == 1000
             and js.get("puzzles") == 1000 and js.get("score") == score
             and js.get("submission_sha256") == py.get("submission_sha256"))
    agree = (py_ok and js_ok and all(py.get(k) == js.get(k) for k in
                                     ("puzzles", "validated", "score", "max_steps",
                                      "submission_sha256", "puzzles_sha256")))

    # ---- per-puzzle ledger ----
    ledger_path = out / "ledger.csv"
    # quick replay checks on the final program for every puzzle
    quick_ok = {}
    for pid in ids:
        try:
            replay_values(puzzles[pid], merged[pid])
            quick_ok[pid] = True
        except Exception:
            quick_ok[pid] = False
    with open(ledger_path, "w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["id", "input_len", "candidate_len", "out_len", "delta", "improved",
                    "adopted", "candidate_shard", "replay_quick", "replay_python",
                    "replay_bigint"])
        for pid in ids:
            il, ol = len(base[pid]), len(merged[pid])
            cl = cand_len.get(pid, "")
            w.writerow([pid, il, cl, ol, il - ol, int(ol < il),
                        "candidate" if ol < il else "input",
                        cand_shard.get(pid, ""), int(quick_ok[pid]),
                        int(py_ok), int(js_ok)])

    summary = dict(
        run=run_info,
        finished_at=time.strftime("%Y-%m-%dT%H:%M:%S%z"),
        wall_seconds=round(time.time() - t_start, 1),
        child_cpu_seconds=round(cpu_used, 1) if cpu_used is not None else None,
        score=score, saved=saved, improved=len(improved_ids),
        improved_ids=improved_ids,
        invalid_candidates=invalid,
        seen=len(seen), missing=[pid for pid in ids if pid not in seen],
        out_csv=str(out_csv.resolve()), out_sha256=sha256_file(out_csv),
        out_max_steps=max(len(v) for v in merged.values()),
        ledger=str(ledger_path.resolve()),
        validation=dict(
            python=dict(returncode=v1.returncode, report=str(py_report), **py),
            bigint=dict(returncode=v2.returncode, report=str(js_report), **js),
            python_ok=py_ok, bigint_ok=js_ok, agree=agree,
            stderr_python=v1.stderr[-500:], stderr_bigint=v2.stderr[-500:],
        ),
        gate=dict(initial_jobs=a.initial_jobs, shards=a.shards,
                  lead_summary=str(lead_summary),
                  lead_summary_exists_at_launch=run_info["lead_summary_exists_at_launch"],
                  shard_wall={str(k): round(shard_t1.get(k, 0) - shard_t0.get(k, 0), 1)
                              for k in range(a.shards)} if shard_t0 else {}),
        variants=dict(path=str(variants_path.resolve()),
                      sha256=sha256_file(variants_path),
                      records=sum(1 for _ in open(variants_path))),
    )
    (out / "summary.json").write_text(json.dumps(summary, indent=2) + "\n")
    print(json.dumps({k: summary[k] for k in
                      ("score", "saved", "improved", "invalid_candidates", "seen",
                       "wall_seconds", "child_cpu_seconds", "out_sha256")},
                     indent=2), flush=True)
    print("validation:", dict(py_ok=py_ok, js_ok=js_ok, agree=agree,
                              py_score=py.get("score"), js_score=js.get("score")), flush=True)
    if not agree:
        raise SystemExit("validation failed")


if __name__ == "__main__":
    main()
