"""Re-schedule smaller graphs previously rejected by a frozen exchange run."""
import argparse
import csv
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor

from run import ROOT, digest, encode, read_seed, replay, schedule, sha, unpack, verify
from algorithms.answer_optimizer import SearchConfig
from algorithms.construct import parse_graph, synthesis_data
from algorithms.exchange import EXCHANGE, propose_exchange
from algorithms.native.build import ensure_built
from algorithms.optimizer_inputs import OptimizerPlan
from checkpoint import fingerprint, open_checkpoint


def main(args):
    ensure = ensure_built()
    config = SearchConfig(strategy=args.strategy, trials=args.trials, pair_budget=args.budget,
                          seed=args.seed)
    with args.puzzles.open(newline="") as f:
        rows = {row["id"]: row for row in csv.DictReader(f)}
    plan = OptimizerPlan.load("optimize", config, [args.input], rows, rows)
    meta = fingerprint(args.puzzles, "all", ensure, optimization=plan.fingerprint())
    with open_checkpoint(args.checkpoint, True, meta, rows, routes=("optimizer",)) as (results, _):
        tasks = []
        programs = {}
        source, _ = read_seed(args.parent, rows)
        for k in rows:
            obj = results[k, "optimizer"]
            p = obj["programs"]["winner"]
            if p != source[k]:
                raise ValueError(k + ": checkpoint winner differs from parent")
            programs[k] = p
            nodes = obj["optimization"].get("proposed_nodes", len(p))
            if nodes < len(p):
                tasks.append((k, nodes))

    def task(item):
        k, expected = item
        row = rows[k]
        q = unpack(row)
        candidate, _ = propose_exchange(row, plan.seeds(k)[0], config)
        if len(candidate) != expected:
            raise ValueError(k + ": rerun does not match recorded node count")
        command = [str(args.exe.resolve()), str(int(digest(k)[:8], 16)), str(q[3]),
                   str(args.iterations)]
        proc = subprocess.run(command, input=synthesis_data(row, candidate), text=True,
                              capture_output=True, timeout=120, check=True)
        g = parse_graph(proc.stdout)
        info = json.loads(proc.stderr)
        if g:
            p = schedule(q, g, {v: i for i, v in enumerate(g)})
            if p is None or replay(row, p) != len(g):
                raise ValueError(k + ": invalid scheduling result")
            info["saved"] = len(programs[k]) - len(p)
            programs[k] = p
        return k, info

    with ThreadPoolExecutor(max_workers=args.jobs) as pool:
        stats = dict(pool.map(task, tasks))
    with tempfile.TemporaryDirectory(dir=args.output.parent) as tmp:
        path = Path(tmp) / "out.csv"
        with path.open("w", newline="") as f:
            out = csv.writer(f)
            out.writerow(("id", "program"))
            out.writerows((k, encode(p)) for k, p in programs.items())
        report = verify(args.puzzles, path)
        report.update(attempts=len(stats), saved=sum(x.get("saved", 0) for x in stats.values()),
                      wins=sum(x["scheduled"] for x in stats.values()), parent=sha(args.parent),
                      exe=sha(args.exe), checkpoint_meta=digest(meta), iterations=args.iterations)
        print(encode(report), flush=True)
        os.link(path, args.output)
        with args.output.with_suffix(".json").open("x") as f:
            f.write(encode(dict(report=report, rows=stats)) + "\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("puzzles", "input", "parent", "checkpoint", "exe", "output"):
        parser.add_argument(name, type=Path)
    parser.add_argument("strategy", choices=EXCHANGE)
    for name in ("trials", "budget", "seed"):
        parser.add_argument(name, type=int)
    parser.add_argument("--iterations", type=int, default=100000)
    parser.add_argument("--jobs", type=int, default=2)
    main(parser.parse_args())
