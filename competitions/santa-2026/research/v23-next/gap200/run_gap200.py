#!/usr/bin/env python3
"""v23 gap200: one 30 CPU-s/puzzle v21.6 pass over the previous gap-200 list.

Input is the 131,503 research candidate (or the lead's newer pass1 out.csv when
its summary.json already exists at pass start).  Eight shards, ``--cpu
--multi-temp --threads 1``, one fixed seed 20261230.  A candidate replaces the
input only when it is strictly shorter and passes a full replay.

The 200-puzzle subset is also replayed by ``src/verify.py`` and
``research/joint-search/replay.cjs`` for both the input and the output.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import os
import resource
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path.insert(0, str(ROOT / "src"))
from algorithms.cone_graph import replay  # noqa: E402

BINARY = ROOT / "experiments/v21-tools/v21_triwalk_pro"
TOOLS = BINARY.parent
DEFAULT_PUZZLES = ROOT / "data/puzzles.csv"
DEFAULT_IDS = ROOT / "experiments/v18-src/v17f/top200-gap-ids.txt"
DEFAULT_INPUT = ROOT / "experiments/v22-roadmap/merged-v22-best-131503.csv"
DEFAULT_WORK = ROOT / "experiments/v23-next/gap200/pass1"
DEFAULT_LEAD_SUMMARY = ROOT / "experiments/v23-next/lead/pass1/summary.json"
DEFAULT_LEAD_OUT = ROOT / "experiments/v23-next/lead/pass1/out.csv"
SUBSET = HERE / "puzzles-gap200.csv"
INPUT = HERE / "input.csv"
OUT = HERE / "out.csv"


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def rel(path):
    try:
        return str(Path(path).resolve().relative_to(ROOT))
    except ValueError:
        return str(path)


def read_ids(path):
    ids = [line.strip() for line in open(path) if line.strip()]
    if len(ids) != len(set(ids)):
        raise SystemExit("duplicate ids")
    return ids


def read_puzzles(path):
    with open(path, newline="") as f:
        reader = csv.DictReader(f)
        rows = {r["id"]: r for r in reader}
        return rows, reader.fieldnames


def read_programs(path):
    with open(path, newline="") as f:
        reader = csv.DictReader(f)
        if reader.fieldnames != ["id", "program"]:
            raise SystemExit(f"unexpected header in {path}: {reader.fieldnames}")
        out = {}
        for r in reader:
            if r["id"] in out:
                raise SystemExit(f"duplicate id {r['id']} in {path}")
            out[r["id"]] = json.loads(r["program"])
    return out


def write_programs(path, ids, programs):
    with open(path, "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["id", "program"])
        for pid in ids:
            w.writerow([pid, json.dumps(programs[pid], separators=(",", ":"))])


def q_of(row):
    return (json.loads(row["starting_values"]), json.loads(row["targets"]),
            int(row["value_limit"]), int(row["registers"]))


def prepare(ids_path, puzzles_path, baseline_path, lead_summary, lead_out):
    """Build the 200-puzzle subset and the input CSV; choose the input source."""
    ids = read_ids(ids_path)
    rows, fields = read_puzzles(puzzles_path)
    missing = [i for i in ids if i not in rows]
    if missing:
        raise SystemExit(f"{len(missing)} ids missing from puzzles: {missing[:5]}")
    if len(ids) != 200:
        raise SystemExit(f"expected 200 ids, got {len(ids)}")
    with open(SUBSET, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fields, lineterminator="\n")
        w.writeheader()
        for pid in ids:
            w.writerow(rows[pid])

    use_lead = lead_summary.exists()
    if use_lead:
        if not lead_out.exists():
            raise SystemExit("lead summary exists but lead out.csv is missing")
        source_path = lead_out
        source_name = "lead_pass1"
        note = "lead pass1 summary.json existed at pass start; newer best used"
    else:
        source_path = baseline_path
        source_name = "baseline-131503"
        note = "lead pass1 summary.json absent at pass start; 131,503 baseline used"
    progs = read_programs(source_path)
    missing = [i for i in ids if i not in progs]
    if missing:
        raise SystemExit(f"{len(missing)} ids missing from {source_path}")
    base = {pid: progs[pid] for pid in ids}
    write_programs(INPUT, ids, base)

    meta = dict(
        ids=dict(path=rel(ids_path), sha256=sha256(ids_path), n=len(ids)),
        puzzles=dict(path=rel(puzzles_path), sha256=sha256(puzzles_path), n=len(rows)),
        subset_puzzles=dict(path=rel(SUBSET), sha256=sha256(SUBSET), n=len(ids)),
        input=dict(source=source_name, path=rel(source_path), sha256=sha256(source_path),
                   n=len(ids), score=sum(len(v) for v in base.values()), note=note),
        lead_pass1=dict(summary_path=rel(lead_summary), summary_exists_at_start=bool(use_lead),
                        out_path=rel(lead_out), used=bool(use_lead)),
    )
    return ids, rows, base, meta


def child_cpu():
    r = resource.getrusage(resource.RUSAGE_CHILDREN)
    return r.ru_utime, r.ru_stime


def shard_ids(ids, n):
    return [ids[i::n] for i in range(n)]


def run_pass(ids, work, lead_summary, budget, seed, nshards, jobs_start, jobs_after,
             lead_present_at_start):
    """Launch the 8 single-thread shards; 4 at a time, 8 once lead pass1 is done."""
    shards = shard_ids(ids, nshards)
    work.mkdir(parents=True, exist_ok=True)
    env = dict(os.environ)
    env["DYLD_LIBRARY_PATH"] = str(TOOLS) + ":" + env.get("DYLD_LIBRARY_PATH", "")
    env["LD_LIBRARY_PATH"] = str(TOOLS) + ":" + env.get("LD_LIBRARY_PATH", "")
    env["OMP_NUM_THREADS"] = "1"
    for k, shard in enumerate(shards):
        (work / f"ids-{k:02d}.txt").write_text("\n".join(shard) + "\n")

    jobs_now = jobs_after if lead_present_at_start else jobs_start
    upgraded_at = None
    pending = list(range(nshards))
    active = {}
    info = {}
    timeout_s = budget * max(len(s) for s in shards) * (nshards // jobs_start + 1) + 1200
    u0, s0 = child_cpu()
    t0 = time.time()
    started_at = time.strftime("%Y-%m-%dT%H:%M:%S%z")

    def launch(k):
        idsf, outf, logf = work / f"ids-{k:02d}.txt", work / f"out-{k:02d}.csv", work / f"log-{k:02d}.txt"
        cmd = [str(BINARY), "--puzzles", str(DEFAULT_PUZZLES), "--in-csv", str(INPUT),
               "--ids-file", str(idsf), "--out-csv", str(outf), "--time", str(budget),
               "--seed", str(seed), "--threads", "1", "--cpu", "--multi-temp"]
        log = logf.open("w")
        p = subprocess.Popen(cmd, env=env, cwd=str(ROOT), stdout=log, stderr=subprocess.STDOUT)
        active[k] = (p, log, time.time())
        info[k] = dict(shard=k, n=len(shards[k]), jobs_at_launch=jobs_now, started_at=time.strftime("%H:%M:%S"))
        return cmd

    while pending or active:
        if jobs_after > jobs_now and lead_summary.exists():
            jobs_now = jobs_after
            upgraded_at = time.strftime("%Y-%m-%dT%H:%M:%S%z")
        while pending and len(active) < jobs_now:
            k = pending.pop(0)
            launch(k)
        for k in list(active):
            p, log, st = active[k]
            rc = p.poll()
            if rc is None:
                if time.time() - st > timeout_s:
                    p.kill()
                    raise SystemExit(f"shard {k} timed out after {timeout_s}s")
                continue
            log.close()
            info[k]["wall_seconds"] = round(time.time() - st, 1)
            info[k]["returncode"] = rc
            del active[k]
            if rc:
                tail = (work / f"log-{k:02d}.txt").read_text()[-2000:]
                raise SystemExit(f"shard {k} rc={rc}\n{tail}")
        time.sleep(1)
    u1, s1 = child_cpu()
    wall = time.time() - t0
    finished_at = time.strftime("%Y-%m-%dT%H:%M:%S%z")
    run = dict(
        binary=rel(BINARY), binary_sha256=sha256(BINARY), tools_dir=rel(TOOLS),
        argv_template=[rel(BINARY), "--puzzles", rel(DEFAULT_PUZZLES), "--in-csv", rel(INPUT),
                       "--ids-file", rel(work / "ids-{k:02d}.txt"), "--out-csv",
                       rel(work / "out-{k:02d}.csv"), "--time", str(budget), "--seed", str(seed),
                       "--threads", "1", "--cpu", "--multi-temp"],
        argv_example_shard00=[rel(BINARY), "--puzzles", rel(DEFAULT_PUZZLES), "--in-csv", rel(INPUT),
                              "--ids-file", rel(work / "ids-00.txt"), "--out-csv",
                              rel(work / "out-00.csv"), "--time", str(budget), "--seed", str(seed),
                              "--threads", "1", "--cpu", "--multi-temp"],
        flags=["--cpu", "--multi-temp", "--threads", "1"],
        time_cpu_seconds_per_puzzle=budget, seed=seed, threads=1, shards=nshards,
        jobs_start=jobs_start, jobs_after=jobs_after, jobs_used_at_end=jobs_now,
        jobs_upgraded=upgraded_at is not None, upgraded_at=upgraded_at,
        lead_summary_seen_during_run=upgraded_at is not None,
        shard_sizes=[len(s) for s in shards],
        started_at=started_at, finished_at=finished_at, wall_seconds=round(wall, 1),
        cpu_seconds=dict(user=round(u1 - u0, 1), sys=round(s1 - s0, 1),
                         total=round(u1 - u0 + s1 - s0, 1)),
        shard_wall_seconds={f"{k:02d}": info[k]["wall_seconds"] for k in sorted(info)},
    )
    run["cpu_seconds_per_puzzle"] = round(run["cpu_seconds"]["total"] / len(ids), 2)
    return shards, run


def merge(ids, base, shards, work, rows, input_source):
    """Strictly shorter + replay-legal candidates only; ties keep the input."""
    current = dict(base)
    source = {pid: None for pid in ids}
    candidate_len = {}
    shard_of = {}
    seen = []
    invalid = []
    not_shorter = 0
    accepted = 0
    dup = []
    for k, shard in enumerate(shards):
        path = work / f"out-{k:02d}.csv"
        progs = read_programs(path)
        got = list(progs)
        if set(got) != set(shard) or len(got) != len(shard):
            raise SystemExit(f"shard {k} output ids mismatch ({len(got)} vs {len(shard)})")
        for pid in shard:
            prog = progs[pid]
            seen.append(pid)
            candidate_len[pid] = len(prog)
            try:
                replay(q_of(rows[pid]), prog)
            except Exception as exc:  # noqa: BLE001
                invalid.append(dict(id=pid, error=str(exc), length=len(prog)))
                continue
            if len(prog) < len(current[pid]):
                current[pid] = prog
                source[pid] = f"v21.6:gap200-seed20261230-shard-{k:02d}"
                shard_of[pid] = k
                accepted += 1
            else:
                not_shorter += 1
    if len(seen) != len(set(seen)):
        dup = sorted({x for x in seen if seen.count(x) > 1})
    unexpected = [pid for pid in seen if pid not in base]
    missing = [pid for pid in ids if pid not in candidate_len]
    if unexpected or missing or dup:
        raise SystemExit(f"merge coverage error: unexpected={unexpected[:5]} missing={missing[:5]} dup={dup[:5]}")

    ledger = []
    for pid in ids:
        b, a = len(base[pid]), len(current[pid])
        ledger.append(dict(id=pid, before=b, after=a, delta=b - a,
                           source=(source[pid] or f"input:{input_source}"),
                           shard=shard_of.get(pid), candidate_len=candidate_len[pid]))
    return current, ledger, dict(candidate_rows=len(seen), unique_ids=len(set(seen)),
                                 invalid=invalid, not_shorter=not_shorter,
                                 accepted=accepted, duplicate_ids=dup, missing_ids=missing,
                                 unexpected_ids=unexpected)


def dual_validate(pz, csv_path, prefix, expected_score):
    """src/verify.py + BigInt replay receipts; both must agree on every field."""
    prefix = str(prefix)
    py = subprocess.run([sys.executable, str(ROOT / "src/verify.py"), str(pz), str(csv_path),
                         "--report", prefix + ".python.json"], cwd=str(ROOT),
                        capture_output=True, text=True, check=True)
    pyj = json.loads(py.stdout)
    js = subprocess.run(["node", str(ROOT / "research/joint-search/replay.cjs"), str(pz),
                         str(csv_path)], cwd=str(ROOT), capture_output=True, text=True, check=True)
    jsj = json.loads(js.stdout.strip().splitlines()[-1])
    Path(prefix + ".bigint.json").write_text(json.dumps(jsj, indent=2) + "\n")
    shared = [k for k in pyj if k in jsj]
    agree = bool(all(pyj[k] == jsj[k] for k in shared)
                 and pyj["puzzles"] == pyj["validated"] == jsj["puzzles"] == jsj["validated"] == 200
                 and pyj["score"] == jsj["score"] == expected_score
                 and pyj["submission_sha256"] == jsj["submission_sha256"] == sha256(csv_path)
                 and pyj["puzzles_sha256"] == jsj["puzzles_sha256"] == sha256(pz))
    return dict(python=pyj, bigint=jsj,
                python_report=rel(prefix + ".python.json"),
                bigint_report=rel(prefix + ".bigint.json"),
                agree=agree)


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--ids", default=str(DEFAULT_IDS))
    ap.add_argument("--puzzles", default=str(DEFAULT_PUZZLES))
    ap.add_argument("--input", default=str(DEFAULT_INPUT))
    ap.add_argument("--work", default=str(DEFAULT_WORK))
    ap.add_argument("--lead-summary", default=str(DEFAULT_LEAD_SUMMARY))
    ap.add_argument("--lead-out", default=str(DEFAULT_LEAD_OUT))
    ap.add_argument("--time", type=float, default=30.0)
    ap.add_argument("--seed", type=int, default=20261230)
    ap.add_argument("--shards", type=int, default=8)
    ap.add_argument("--jobs", type=int, default=4, help="concurrent shards while lead pass1 runs")
    ap.add_argument("--jobs-after", type=int, default=8, help="concurrent shards once lead pass1 is done")
    ap.add_argument("--skip-run", action="store_true", help="reuse existing shard outputs")
    a = ap.parse_args()

    work = Path(a.work)
    lead_summary = Path(a.lead_summary)
    lead_present_at_start = lead_summary.exists()
    ids, rows, base, meta = prepare(Path(a.ids), Path(a.puzzles), Path(a.input),
                                    lead_summary, Path(a.lead_out))

    if a.skip_run:
        shards = shard_ids(ids, a.shards)
        run = None
    else:
        shards, run = run_pass(ids, work, lead_summary, a.time, a.seed, a.shards,
                               a.jobs, a.jobs_after, lead_present_at_start)

    current, ledger, merge_stats = merge(ids, base, shards, work, rows, meta["input"]["source"])
    write_programs(OUT, ids, current)
    write_programs(work / "out.csv", ids, current)

    with open(HERE / "ledger.csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=["id", "before", "after", "delta", "source", "shard", "candidate_len"],
                           lineterminator="\n")
        w.writeheader()
        for row in ledger:
            w.writerow(row)
    (HERE / "ledger.json").write_text(json.dumps(ledger, indent=2) + "\n")

    in_score = sum(len(v) for v in base.values())
    out_score = sum(len(v) for v in current.values())
    max_before = max(len(v) for v in base.values())
    max_after = max(len(v) for v in current.values())

    # internal replay over all 200 (cone_graph) — lengths must equal verify's score
    lengths = []
    for pid in ids:
        replay(q_of(rows[pid]), current[pid])
        lengths.append(len(current[pid]))
    internal_ok = sum(lengths) == out_score and max(lengths) == max_after

    val_in = dual_validate(SUBSET, INPUT, HERE / "verify-input", in_score)
    val_out = dual_validate(SUBSET, OUT, HERE / "verify-output", out_score)

    summary = dict(
        task="task-1 v23 gap200: 200-puzzle 30 CPU-s v21.6 pass",
        date=time.strftime("%Y-%m-%d"),
        branch="research/santa-roadmap",
        scope="research only; no src/, main, default version, submissions/latest.json, commit or push",
        inputs=meta,
        run=run,
        score=dict(input=in_score, output=out_score, saved=in_score - out_score,
                   improved=merge_stats["accepted"], unchanged=200 - merge_stats["accepted"],
                   worse=sum(1 for r in ledger if r["after"] > r["before"]),
                   improved_fraction=round(merge_stats["accepted"] / 200, 4),
                   saved_fraction=round((in_score - out_score) / in_score, 6),
                   max_before=max_before, max_after=max_after),
        merge=merge_stats,
        replay=dict(
            subset_puzzles_sha256=sha256(SUBSET),
            input=val_in, output=val_out,
            input_agree=val_in["agree"], output_agree=val_out["agree"],
            internal_cone_graph_replay=internal_ok,
            both_200_of_200=bool(val_in["agree"] and val_out["agree"]),
        ),
        ledger=ledger,
        limitations=[
            "single fixed seed 20261230; one 30 CPU-s/puzzle pass, no repeats",
            "the 200 IDs are the previous round's gap-200 list (selection is not a blind holdout)",
            "wall time was measured while other v23 teammates ran on the same 10-core machine",
            "30 CPU s per puzzle is a per-puzzle CPU-time cap inside v21.6; actual use may fall short on some puzzles",
        ],
    )
    (HERE / "summary.json").write_text(json.dumps(summary, indent=2) + "\n")
    (work / "summary.json").write_text(json.dumps(summary, indent=2) + "\n")
    print(json.dumps({k: v for k, v in summary.items() if k not in ("ledger", "replay")}, indent=2))
    print(json.dumps({k: summary["replay"][k] for k in ("input_agree", "output_agree",
                                                       "internal_cone_graph_replay", "both_200_of_200")}))


if __name__ == "__main__":
    main()
