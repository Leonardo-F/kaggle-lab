"""Run a research DAG constructor or optimizer. Every seed and output is replayed."""
import argparse
import csv
import fcntl
import hashlib
import json
import os
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
import subprocess
import sys
import tempfile
import time

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))

from algorithms.common import replay, unpack
from algorithms.cone_graph import graph, schedule
from algorithms.construct import synthesis_data, parse_graph
from algorithms.optimizer_inputs import read_seed
from verify import verify


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def encode(obj):
    return json.dumps(obj, separators=(",", ":"), sort_keys=True)


def digest(obj):
    return hashlib.sha256(encode(obj).encode()).hexdigest()


def compute(row, program, binary, seed, params, timeout):
    q = unpack(row)
    before = graph(q, program)[0] if program is not None else {}
    child_seed = (seed + int(digest(row["id"])[:8], 16)) & 0xffffffff
    command = [str(binary.resolve()), str(child_seed), str(q[3]), *params]
    response = subprocess.run(command, input=synthesis_data(row, before), text=True,
                              capture_output=True, timeout=timeout)
    if response.returncode:
        raise RuntimeError(f'{row["id"]} exit {response.returncode}: {response.stderr[-1000:]}')
    proposed = parse_graph(response.stdout)
    stats = json.loads(response.stderr)
    if program is not None and not proposed and set(q[1]) - set(q[0]):
        return program, stats
    # C++ chooses a topological order, Python assigns physical registers.
    p = schedule(q, proposed, {v: i for i, v in enumerate(proposed)})
    if p is None:
        raise ValueError(f'{row["id"]}: invalid or unschedulable native graph')
    replay(row, p)
    if program is not None and len(program) <= len(p):
        return program, stats
    return p, stats


def main(args):
    with args.puzzles.open(newline="") as f:
        raw = list(csv.DictReader(f))
    rows = {r["id"]: r for r in raw}
    if len(rows) != len(raw) or not rows:
        raise ValueError("invalid puzzle IDs")
    sources = [read_seed(path, rows) for path in args.input]
    if sources and any(set(s) != rows.keys() for s, _ in sources):
        raise ValueError("expected complete seed coverage")
    if not args.exe and not sources:
        raise ValueError("a constructor or input programs are required")
    selected = set(rows)
    if args.ids:
        selected = set(args.ids.read_text().split())
        if not selected or not selected <= rows.keys():
            raise ValueError("invalid selection")
    if args.take:
        selected = set(sorted(selected, key=digest)[:args.take])
    if not sources and selected != rows.keys():
        raise ValueError("use a subset puzzle CSV for a smaller construction")
    runner = Path(__file__)
    deps = [ROOT / "src" / mod for mod in
            ("verify.py", "algorithms/common.py", "algorithms/cone_graph.py",
             "algorithms/optimizer_inputs.py", "algorithms/construct.py")]
    stamp = dict(puzzles=sha(args.puzzles), inputs=[h for _, h in sources],
                 binary=sha(args.exe) if args.exe else None, seed=args.seed, params=args.params,
                 selected=digest(sorted(selected)), count=len(selected), runner=sha(runner),
                 modules={p.name: sha(p) for p in deps}, python=sys.version)
    key = digest(stamp)
    base, metrics = {}, {}
    for k in rows:
        lengths = [len(s[k]) for s, _ in sources]
        choice = min(range(len(sources)), key=lengths.__getitem__) if sources else None
        base[k] = sources[choice][0][k] if sources else None
        metrics[k] = dict(choice=choice, inputs=lengths)
    output = args.output
    output.parent.mkdir(parents=True, exist_ok=True)
    log = output.with_suffix(".work")
    records = {}
    with log.open("a+") as progress:
        fcntl.flock(progress, fcntl.LOCK_EX | fcntl.LOCK_NB)
        if output.exists() or output.with_suffix(".json").exists():
            raise FileExistsError(output)
        progress.seek(0)
        for line in progress:
            signature, obj = json.loads(line)
            k, program, stats = obj
            if k not in rows or k in records or digest([key, obj]) != signature:
                raise ValueError("changed inputs or corrupt research record")
            replay(rows[k], program)
            if base[k] is not None and len(program) > len(base[k]):
                raise ValueError("regression on resume")
            records[k] = program
            metrics[k].update(stats=stats, steps=len(program))

        def solve(k):
            if args.exe and k in selected:
                return compute(rows[k], base[k], args.exe, args.seed, args.params, args.timeout)
            return base[k], {}

        start = time.monotonic()
        gain = wins = 0
        with ThreadPoolExecutor(max_workers=args.jobs) as pool:
            pending = {pool.submit(solve, k): k for k in rows if k not in records}
            for future in as_completed(pending):
                k = pending[future]
                program, stats = future.result()
                replay(rows[k], program)
                record = [k, program, stats]
                progress.write(encode([digest([key, record]), record]) + "\n")
                progress.flush()
                records[k] = program
                metrics[k].update(stats=stats, steps=len(program))
                saved = len(base[k]) - len(program) if sources else 0
                gain += saved
                wins += int(saved > 0)
                if saved or len(records) % 20 == 0 or len(records) == len(rows):
                    print(f'{len(records)}/{len(rows)} {k} {len(program)} -{saved} '
                          f'new {wins} wins {gain} saved {time.monotonic()-start:.1f}s', flush=True)
        with tempfile.TemporaryDirectory(dir=output.parent) as temp:
            temp = Path(temp)
            with (temp / "out.csv").open("w", newline="") as f:
                writer = csv.writer(f)
                writer.writerow(["id", "program"])
                for k in rows:
                    writer.writerow([k, encode(records[k])])
            result = verify(args.puzzles, temp / "out.csv")
            pre = sum(len(p) for p in base.values()) if sources else None
            report = dict(validation=result, fingerprint=stamp, pre_search=pre, rows=metrics)
            if sources:
                report.update(optimizer_saved=pre - result["score"],
                              optimizer_wins=sum(len(records[k]) < len(base[k]) for k in rows))
            (temp / "out.json").write_text(encode(report) + "\n")
            os.link(temp / "out.csv", output)
            os.link(temp / "out.json", output.with_suffix(".json"))
            print(encode({k: v for k, v in report.items() if k not in ("rows", "fingerprint")}))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("puzzles", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--input", type=Path, action="append", default=[],
                        help="complete verified source, first wins ties, repeatable")
    parser.add_argument("--exe", type=Path, help="omit for per-row selection only")
    parser.add_argument("--seed", type=int, default=20261214)
    parser.add_argument("--jobs", type=int, default=4)
    parser.add_argument("--ids", type=Path, help="optimize selected IDs, keep others")
    parser.add_argument("--take", type=int, help="sample by hashed ID")
    parser.add_argument("--timeout", type=int, default=1800)
    parser.add_argument("--params", nargs="*", default=[])
    main(parser.parse_args())
