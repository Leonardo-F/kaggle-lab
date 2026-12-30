"""Run single-threaded, CPU-capped trials. Save one immutable receipt per puzzle."""
from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor
import csv
import json
import os
from pathlib import Path
import subprocess
import time

from archive import (PUZZLES, OFFICIAL, INITIAL, RECEIPTS, V56, rows, as_csv, length, sha, put, dual)


def run(args):
    group = json.loads(args.groups.read_text())[args.split]
    if len(group) != len(set(group)) or not group:
        raise ValueError("empty or duplicate IDs")
    root = args.out
    root.mkdir(parents=True, exist_ok=True)
    base = rows(args.parent)
    tools = Path('experiments/v58-tools')
    binary = tools / args.arm
    if sha(PUZZLES) != OFFICIAL or (args.parent == INITIAL and sha(args.parent) != V56):
        raise ValueError("input hash mismatch")
    with PUZZLES.open(newline='') as f:
        reader = csv.DictReader(f)
        header = reader.fieldnames
        puzzles = {r["id"]: [r[k] for k in header] for r in reader}
    freeze = dict(parent=str(args.parent), parent_sha256=sha(args.parent),
                  puzzles_sha256=OFFICIAL, ids=group, seed=args.seed, seconds=args.time,
                  arm=args.arm, binary=sha(binary), library=sha(tools/'libreg_compiler.so'),
                  policy=args.policy)
    put(root/'run.json', json.dumps(freeze,indent=2)+'\n')
    put(root/'puzzles.csv', as_csv([puzzles[k] for k in group], header))
    put(root/'input.csv', as_csv([(k, base[k]) for k in group]))
    env = dict(os.environ, OMP_NUM_THREADS="1", DYLD_LIBRARY_PATH=str(tools.absolute()),
               LD_LIBRARY_PATH=str(tools.absolute()))

    def one(k):
        d = root / k
        d.mkdir(exist_ok=True)
        marker = d/'done.json'
        if not marker.exists():
            put(d/'id', k+'\n')
            cmd = [binary, '--puzzles', root/'puzzles.csv', '--in-csv', root/'input.csv',
                   '--ids-file', d/'id', '--out-csv', d/'out.csv', '--time', str(args.time),
                   '--threads', '1', '--seed', str(args.seed), '--cpu', '--multi-temp']
            if args.policy:
                cmd += ['--policy', args.policy]
            t0 = time.monotonic()
            with (d/'log').open('w') as f:
                # Use wait4 instead of cumulative RUSAGE_CHILDREN across concurrent tasks.
                with subprocess.Popen(cmd, stdout=f, stderr=f, env=env) as child:
                    _, status, usage = os.wait4(child.pid, 0)
                    child.returncode = os.waitstatus_to_exitcode(status)
                    if child.returncode:
                        raise RuntimeError((k, child.returncode, (d/'log').read_text()[-500:]))
            cand = rows(d/'out.csv')
            if set(cand) != {k}:
                raise RuntimeError(k)
            info = dict(id=k, before=length(base[k]), after=length(cand[k]),
                        cpu=round(usage.ru_utime+usage.ru_stime, 5), wall=round(time.monotonic()-t0, 3),
                        sha256=sha(d/'out.csv'))
            put(marker, json.dumps(info)+'\n')
        info = json.loads(marker.read_text())
        if sha(d/'out.csv') != info["sha256"]:
            raise ValueError(k)
        if info['before'] > info['after']:
            print(k, info['before'], '->', info['after'], flush=True)
        return info

    t0 = time.monotonic()
    with ThreadPoolExecutor(args.jobs) as pool:
        stats = list(pool.map(one, group))
    solution = {k: rows(root/k/'out.csv')[k] for k in group}
    put(root/'output.csv', as_csv(solution.items()))
    py, js = dual(root/'output.csv', root/'puzzles.csv')
    improved = [(k,s) for k,s in solution.items() if length(s)<length(base[k])]
    put(root/'delta.csv', as_csv(improved))
    put(root/'ledger.csv', as_csv((r.values() for r in stats), stats[0].keys()))
    summary = dict(python=py,bigint=js,baseline=sum(length(base[k]) for k in group),
                   wins=len(improved), saved=sum(length(base[k])-length(s) for k,s in improved),
                   cpu=round(sum(r['cpu'] for r in stats), 4))
    put(root/'summary.json', json.dumps(summary,indent=2)+'\n')
    print(root,summary, "elapsed", round(time.monotonic()-t0, 2))


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--out', type=Path, required=True)
    p.add_argument('--parent', type=Path, default=INITIAL)
    p.add_argument('--groups', type=Path, default=RECEIPTS/'cohorts.json')
    p.add_argument('--split', default='dev')
    p.add_argument('--arm', default='exchange')
    p.add_argument('--policy', default='')
    p.add_argument('--jobs', type=int, default=8)
    p.add_argument('--time', type=float, default=5.0)
    p.add_argument('--seed', type=int, default=20261270)
    run(p.parse_args())
