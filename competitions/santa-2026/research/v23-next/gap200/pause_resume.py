#!/usr/bin/env python3
"""Lead-coordinated SIGSTOP/SIGCONT of the gap200 v21 runner subtree.

At 02:14 the machine was saturated (load ~268, 0% idle) and every v21 process
got ~1% CPU.  The lead asked gap200 to pause its runner subtree so lead pass1
could run alone.  `pause` stops the runner and its 4 active shards.  `resume`
must SIGCONT the shards *before* the runner: the shards finish their 25
puzzles and write out-XX.csv while the runner is still stopped, so the
runner's wall-clock timeout can never fire on a paused shard; once the shards
are gone the runner reaps them and (with lead pass1 done) launches shards
04-07 at 8-way concurrency.
"""
from __future__ import annotations

import ctypes
import json
import os
import signal
import struct
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
STATE = HERE / "pause_state.json"
LIB = ctypes.CDLL("/usr/lib/libproc.dylib")
LIB.proc_pid_rusage.argtypes = [ctypes.c_int, ctypes.c_int, ctypes.c_void_p]
LIB.proc_pid_rusage.restype = ctypes.c_int
LIB.proc_pidinfo.argtypes = [ctypes.c_int, ctypes.c_int, ctypes.c_uint64, ctypes.c_void_p, ctypes.c_int]
LIB.proc_pidinfo.restype = ctypes.c_int


def cpu_seconds(pid):
    buf = ctypes.create_string_buffer(2048)
    if LIB.proc_pid_rusage(int(pid), 0, ctypes.byref(buf)) != 0:
        return None
    u, s = struct.unpack_from("<2Q", buf.raw, 16)
    return round((u + s) / 1e9, 3)


def alive(pid):
    try:
        os.kill(int(pid), 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    # os.kill(pid, 0) still succeeds for a zombie whose parent is SIGSTOPped;
    # libproc cannot read a zombie's bsdinfo (n <= 0), so treat that as dead.
    buf = ctypes.create_string_buffer(136)
    n = LIB.proc_pidinfo(int(pid), 3, 0, buf, 136)
    return n > 0


def shard_pids():
    out = subprocess.run(["pgrep", "-lf", "v21_triwalk_pro"], capture_output=True, text=True).stdout
    pids = []
    for line in out.splitlines():
        parts = line.split(None, 1)
        if len(parts) == 2 and "gap200/pass1/ids-" in parts[1]:
            pids.append(int(parts[0]))
    return sorted(pids)


def runner_pid():
    out = subprocess.run(["pgrep", "-lf", "run_gap200.py"], capture_output=True, text=True).stdout
    for line in out.splitlines():
        parts = line.split(None, 1)
        if len(parts) == 2 and "python3" in parts[1] and "bash" not in parts[1]:
            return int(parts[0])
    return None


def loadavg():
    try:
        return list(os.getloadavg())
    except OSError:
        return None


def pause():
    if STATE.exists():
        raise SystemExit(f"state exists: {STATE}")
    shards = shard_pids()
    runner = runner_pid()
    if runner is None or len(shards) != 4:
        raise SystemExit(f"unexpected state: runner={runner} shards={shards}")
    state = dict(paused_at=time.strftime("%Y-%m-%dT%H:%M:%S%z"), runner=runner,
                 shards=shards, cpu_at_pause={str(p): cpu_seconds(p) for p in shards + [runner]},
                 loadavg_at_pause=loadavg(), why="lead-coordinated pause: machine saturated")
    STATE.write_text(json.dumps(state, indent=2) + "\n")
    for p in shards + [runner]:
        os.kill(p, signal.SIGSTOP)
    time.sleep(2)
    after = {str(p): cpu_seconds(p) for p in shards}
    time.sleep(3)
    after2 = {str(p): cpu_seconds(p) for p in shards}
    stopped = after == after2
    state["verified_stopped"] = stopped
    state["cpu_after_stop"] = after2
    STATE.write_text(json.dumps(state, indent=2) + "\n")
    print(json.dumps(dict(paused=state["paused_at"], runner=runner, shards=shards,
                          cpu_at_pause=state["cpu_at_pause"], stopped=stopped,
                          cpu_after_stop=after2, loadavg=loadavg()), indent=2))


def resume_shards():
    state = json.loads(STATE.read_text())
    if state.get("shards_resumed_at"):
        raise SystemExit("shards already resumed")
    live = [p for p in state["shards"] if alive(p)]
    for p in live:
        os.kill(p, signal.SIGCONT)
    state["shards_resumed_at"] = time.strftime("%Y-%m-%dT%H:%M:%S%z")
    STATE.write_text(json.dumps(state, indent=2) + "\n")
    print(json.dumps(dict(resumed_shards_at=state["shards_resumed_at"], pids=live,
                          loadavg=loadavg()), indent=2))


def resume_runner():
    state = json.loads(STATE.read_text())
    if not state.get("shards_resumed_at"):
        raise SystemExit("resume-shards first")
    still = [p for p in state["shards"] if alive(p)]
    if still:
        raise SystemExit(f"shards still alive: {still}")
    runner = state["runner"]
    if not alive(runner):
        raise SystemExit("runner is gone")
    os.kill(runner, signal.SIGCONT)
    state["runner_resumed_at"] = time.strftime("%Y-%m-%dT%H:%M:%S%z")
    state["cpu_at_resume"] = {str(p): cpu_seconds(p) for p in state["shards"] + [runner]}
    STATE.write_text(json.dumps(state, indent=2) + "\n")
    print(json.dumps(dict(runner_resumed_at=state["runner_resumed_at"], runner=runner,
                          loadavg=loadavg()), indent=2))


def status():
    state = json.loads(STATE.read_text()) if STATE.exists() else {}
    print(json.dumps(dict(state=state, shard_pids=shard_pids(), runner=runner_pid(),
                          cpu_now={str(p): cpu_seconds(p) for p in shard_pids()},
                          loadavg=loadavg(), now=time.strftime("%Y-%m-%dT%H:%M:%S%z")), indent=2))


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else "status"
    {"pause": pause, "resume-shards": resume_shards, "resume-runner": resume_runner,
     "status": status}[cmd]()
