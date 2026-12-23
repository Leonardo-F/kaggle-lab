#!/usr/bin/env python3
"""Annotate summary.json with the lead-coordinated SIGSTOP pause and active wall.

The 02:14:30 pause was ordered after an external ``proc_pid_rusage`` reading
suggested every v21 process got ~1% CPU.  That reading was wrong: a busy Python
child showed ``time.process_time()`` 10.68 s over 12.0 s wall (89% CPU) while
``proc_pid_rusage`` reported 0.24 s (2.2%) for it; the v21 ``--time 20`` probe
used its full 20 CPU s in 22.1 s wall.  The pause is kept in the audit trail,
and wall is reported both with and without it.
"""
from __future__ import annotations

import json
import re
from datetime import datetime
from pathlib import Path

HERE = Path(__file__).resolve().parent
FMT = "%Y-%m-%dT%H:%M:%S%z"


def main():
    S = json.loads((HERE / "summary.json").read_text())
    P = json.loads((HERE / "pause_state.json").read_text())
    R = S["run"]
    paused = datetime.strptime(P["paused_at"], FMT)
    shards_resumed = datetime.strptime(P["shards_resumed_at"], FMT)
    runner_resumed = datetime.strptime(P["runner_resumed_at"], FMT) if P.get("runner_resumed_at") else shards_resumed
    pause_shards = round((shards_resumed - paused).total_seconds(), 1)
    pause_runner = round((runner_resumed - paused).total_seconds(), 1)
    active_wall = round(R["wall_seconds"] - pause_shards, 1)
    S["pause"] = dict(
        reason="lead-coordinated SIGSTOP (loadavg ~268); external proc_pid_rusage underreported CPU ~40x, "
               "verified by time.process_time (10.68 s / 12.0 s wall = 89%) and v21 --time 20 probe (20 CPU s in 22.1 s wall)",
        paused_at=P["paused_at"], shards_resumed_at=P["shards_resumed_at"],
        runner_resumed_at=P.get("runner_resumed_at"),
        pause_seconds_shards=pause_shards, pause_seconds_runner=pause_runner,
        state_file="research/v23-next/gap200/pause_state.json",
        measurement_note="proc_pid_rusage underreported v21 CPU by ~40x; pause decision was based on that bad reading",
    )
    R["wall_seconds_including_pause"] = R["wall_seconds"]
    R["pause_seconds"] = pause_shards
    R["active_wall_seconds"] = active_wall
    R["cpu_seconds_per_active_wall"] = round(R["cpu_seconds"]["total"] / active_wall, 2) if active_wall > 0 else None
    R["pause_seconds_shards"] = pause_shards
    R["pause_seconds_runner"] = pause_runner

    # --- per-shard: binary's own CPU clock and per-puzzle wins from log-XX.txt ---
    work = HERE.parents[2] / "experiments/v23-next/gap200/pass1"
    started = datetime.strptime(R["started_at"], FMT)
    shard_log, shard_active_wall = {}, {}
    for k in range(R["shards"]):
        txt = (work / f"log-{k:02d}.txt").read_text()
        ds = [int(m) for m in re.findall(r"\(d=(-?\d+)\)", txt)]
        cpu_bin = round(sum(float(m) for m in re.findall(r"/([0-9.]+)s\]", txt)), 1)
        sm = re.search(r"SUMMARY\] n=(\d+) start=(\d+) best=(\d+) delta=(-?\d+) wins=(\d+)/", txt)
        shard_log[f"{k:02d}"] = dict(
            n=int(sm.group(1)), start=int(sm.group(2)), best=int(sm.group(3)),
            saved=-int(sm.group(4)), wins=int(sm.group(5)), cpu_seconds_binary=cpu_bin,
            improved_ids=[ln.split(":")[0].strip() for ln in txt.splitlines() if "(d=-" in ln],
        )
        out = work / f"out-{k:02d}.csv"
        if out.exists():
            fin = datetime.fromtimestamp(out.stat().st_mtime).astimezone(started.tzinfo)
            if k < 4:
                w = (fin - started).total_seconds() - pause_shards
            else:
                w = (fin - runner_resumed).total_seconds()
            shard_active_wall[f"{k:02d}"] = round(w, 1)
    R["shard_log"] = shard_log
    R["shard_active_wall_seconds"] = shard_active_wall
    R["binary_clock_cpu_seconds"] = round(sum(v["cpu_seconds_binary"] for v in shard_log.values()), 1)

    (HERE / "summary.json").write_text(json.dumps(S, indent=2) + "\n")
    w = HERE.parents[2] / "experiments/v23-next/gap200/pass1/summary.json"
    if w.exists():
        w.write_text(json.dumps(S, indent=2) + "\n")
    print(json.dumps(S["pause"], indent=2))
    print(json.dumps({k: R[k] for k in ("wall_seconds", "pause_seconds", "active_wall_seconds",
                                        "cpu_seconds_per_active_wall")}, indent=2))


if __name__ == "__main__":
    main()
