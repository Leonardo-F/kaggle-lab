"""Run V14 and Astra from the same puzzles, then optimize their per-puzzle best."""
import argparse
import fcntl
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

from merge_submissions import merge
from verify import verify

SRC = Path(__file__).resolve().parent
OPTIMIZER = ("--mode", "optimize", "--strategy", "exchange", "--trials", "28",
             "--pair-budget", "1600", "--seed", "20261210")


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def atomic_copy(source, output):
    with tempfile.NamedTemporaryFile(dir=output.parent) as stream:
        with source.open("rb") as original:
            shutil.copyfileobj(original, stream)
        stream.flush()
        os.link(stream.name, output)  # never replace a user's existing file


def run_portfolio(puzzles, families, output, work_dir, *, jobs=4, resume=False):
    puzzles, families, output, work_dir = (
        Path(path).resolve() for path in (puzzles, families, output, work_dir))
    if jobs < 1 or output.exists() or output.is_relative_to(work_dir):
        raise ValueError("use positive jobs and a fresh output outside the work directory")
    if work_dir.is_dir() != resume:
        raise ValueError("use --resume only with an existing portfolio work directory")
    if not resume:
        work_dir.mkdir(parents=True)
    with (work_dir / "portfolio.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        recipe = {"puzzles": sha(puzzles), "families": sha(families), "optimizer": list(OPTIMIZER),
                  "python": sys.version,
                  "sources": {str(path.relative_to(SRC)): sha(path) for path in sorted(SRC.rglob("*"))
                              if path.is_file() and path.suffix in {".py", ".cpp", ".h", ".hpp", ".json"}
                              and "__pycache__" not in path.parts}}
        marker = work_dir / "portfolio.json"
        if resume:
            state = json.loads(marker.read_text())
            if state["fingerprint"] != recipe:
                raise ValueError("portfolio fingerprint mismatch")
        else:
            state = {"fingerprint": recipe, "stages": {}}

        def save():
            temp = marker.with_suffix(".tmp")
            temp.write_text(json.dumps(state, sort_keys=True) + "\n")
            os.replace(temp, marker)

        def stage(name, invoke):
            path = work_dir / f"{name}.csv"
            if name in state["stages"]:
                if not path.exists() or state["stages"][name] != sha(path):
                    raise ValueError(f"saved portfolio stage changed: {name}")
                return path, verify(puzzles, path)
            if path.exists():
                raise ValueError(f"unrecorded output in portfolio directory: {name}")
            invoke(path)
            report = verify(puzzles, path)
            state["stages"][name] = report["submission_sha256"]
            save()
            return path, report

        def graph(name, path, flags):
            checkpoint = work_dir / f"{name}.sqlite"
            command = [sys.executable, str(SRC / "graph_solver.py"), str(puzzles),
                       "--jobs", str(jobs), "--checkpoint", str(checkpoint),
                       "--output", str(path), *flags]
            if checkpoint.exists():
                command.append("--resume")
            subprocess.run(command, check=True)

        save()
        v14, _ = stage("v14", lambda path: graph("v14", path, ("--version", "v14", "--families", str(families))))
        astra, _ = stage("astra", lambda path: graph("astra", path, ("--version", "v16")))
        combined, merged = stage("combined", lambda path: merge(puzzles, v14, astra, path))
        optimized, final = stage("optimized", lambda path: graph("optimized", path, (*OPTIMIZER, "--baseline", str(combined))))
        if final["score"] > merged["score"]:
            raise ValueError("portfolio optimization regressed")
        atomic_copy(optimized, output)
        return final


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("puzzles", type=Path)
    parser.add_argument("--families", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--work-dir", required=True, type=Path)
    parser.add_argument("--jobs", type=int, default=4)
    parser.add_argument("--resume", action="store_true")
    args = parser.parse_args()
    try:
        report = run_portfolio(args.puzzles, args.families, args.output, args.work_dir,
                               jobs=args.jobs, resume=args.resume)
    except (OSError, ValueError, subprocess.CalledProcessError) as exc:
        parser.exit(2, f"error: {exc}\n")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
