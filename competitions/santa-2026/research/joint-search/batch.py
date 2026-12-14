"""Run a finite, resumable research plan. No daemon, timer or remote actions."""
import argparse
from concurrent.futures import FIRST_COMPLETED, ThreadPoolExecutor, wait
import fcntl
import os
from pathlib import Path
import shlex
import subprocess
import sys

from inputs import main as prepare
from ledger import Ledger
from plan import commands, dependencies, domain, load, PUZZLES
from run import verify


def launch(stages, out, name):
    """Join a running native job if it already owns the same checkpoint."""
    spec = stages[name]
    output = out / (name + ".csv")
    progress = output.with_suffix(".work")
    if progress.exists():
        with progress.open() as f:
            fcntl.flock(f, fcntl.LOCK_SH)
    if not output.exists():
        db = output.with_suffix(".db")
        with output.with_suffix(".log").open("a") as log:
            for argv in commands(stages, name, out):
                if db.exists() and "src/graph_solver.py" in argv:
                    argv.append("--resume")
                cmd = [sys.executable if i == 0 else str(v) for i, v in enumerate(argv)]
                print(shlex.join(cmd), file=log, flush=True)
                subprocess.run(cmd, stdout=log, stderr=subprocess.STDOUT, check=True)
    report = verify(domain(spec, out), output)
    print(f"replayed {name} {report['validated']} rows, {report['score']} steps", flush=True)


def job_cost(spec):
    if spec["tool"] in ("select", "choose", "archive"):
        return 1
    return spec["jobs"]


def run(out, stages, capacity):
    ready = {k for k in stages if (out / (k + ".csv")).is_file()
             and (stages[k]["tool"] == "archive" or (out / (k + ".json")).is_file())}
    if ready:
        # Fail closed on changed inputs, checkpoint digests, stage parameters,
        # coverage or lineage. Never trust presence of an output file alone.
        Ledger(out, ready)
    todo = {k: spec for k, spec in stages.items() if k not in ready}
    if any(job_cost(s) > capacity for s in todo.values()):
        raise ValueError("requested capacity below a configured stage's job count")
    running = {}
    with ThreadPoolExecutor(max_workers=capacity) as pool:
        while todo or running:
            for name, spec in list(todo.items()):
                cost = job_cost(spec)
                if cost <= capacity and set(spec.get("inputs", ())) <= ready:
                    print("starting or joining", name, flush=True)
                    running[pool.submit(launch, stages, out, name)] = (name, cost)
                    del todo[name]
                    capacity -= cost
            if not running:
                raise ValueError(f"unsatisfied dependencies: {list(todo)}")
            finished, _ = wait(running, return_when=FIRST_COMPLETED)
            for future in finished:
                name, cost = running.pop(future)
                future.result()
                ready.add(name)
                capacity += cost


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("out", type=Path)
    parser.add_argument("targets", nargs="+")
    parser.add_argument("--jobs", type=int, default=8, help="concurrent worker budget")
    args = parser.parse_args()
    os.environ.update(OPENBLAS_NUM_THREADS="1", OMP_NUM_THREADS="1", PYTHONHASHSEED="0")
    stages = dependencies(load(), args.targets)
    prepare(PUZZLES, args.out, "h142224" not in stages)
    # Build from plan.py before the first batch. Keep executables fixed while
    # native jobs are running, including when joining an existing work file.
    with (args.out / ".batch.lock").open("a+") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        run(args.out, stages, args.jobs)
        Ledger(args.out, args.targets)


if __name__ == "__main__":
    main()
