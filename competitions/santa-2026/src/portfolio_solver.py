"""Run V14 and Astra from the same puzzles, then optimize their per-puzzle best."""
import argparse
import csv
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


def _puzzle_rows(puzzles):
    with puzzles.open(newline="", encoding="utf-8") as stream:
        reader = csv.DictReader(stream)
        fields = reader.fieldnames
        needed = {"id", "starting_values", "targets", "value_limit", "registers"}
        if not needed <= set(fields or ()):
            raise ValueError("expected an official puzzle CSV")
        rows = list(reader)
    indexed = {row["id"]: row for row in rows}
    if not rows or len(indexed) != len(rows):
        raise ValueError("expected nonempty input with unique puzzle IDs")
    return fields, indexed


def _write_programs(path, programs):
    with path.open("x", newline="", encoding="utf-8") as stream:
        out = csv.writer(stream)
        out.writerow(("id", "program"))
        for key, program in programs.items():
            out.writerow((key, json.dumps(program, separators=(",", ":"))))


def _read_programs(path):
    with path.open(newline="", encoding="utf-8") as stream:
        reader = csv.DictReader(stream)
        if reader.fieldnames != ["id", "program"]:
            raise ValueError("wrong program CSV header")
        out = {}
        for row in reader:
            key = row["id"]
            if key in out:
                raise ValueError("duplicate puzzle ID in program CSV")
            out[key] = json.loads(row["program"])
    return out


def _verify_coverage(puzzles, path):
    fields, rows = _puzzle_rows(puzzles)
    covered = _read_programs(path)
    if not covered.keys() <= rows.keys():
        raise ValueError("unknown puzzle ID in V14 coverage")
    with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", newline="") as subset:
        table = csv.DictWriter(subset, fields)
        table.writeheader()
        table.writerows(row for key, row in rows.items() if key in covered)
        subset.flush()
        return verify(Path(subset.name), path)


def _solve_v14_coverage(puzzles, families, checkpoint, output, jobs):
    from algorithms.native import build
    from algorithms.solver import choose
    from checkpoint import IncompleteGroups, fingerprint, open_checkpoint, run
    from graph_solver import read_families

    _, rows = _puzzle_rows(puzzles)
    labels = read_families(families, rows)
    manifest = build.ensure_built()
    try:
        run(puzzles, rows, output, manifest, checkpoint=checkpoint, resume=checkpoint.exists(),
            jobs=jobs, version="v14", families=labels)
        return
    except IncompleteGroups:
        # Read current-run candidates only, with the original solver's fingerprint,
        # digest checks and group replay. Unrelated exceptions are not recoverable here.
        metadata = fingerprint(puzzles, "all", manifest, version="v14", families=labels)
        with open_checkpoint(checkpoint, True, metadata, rows, version="v14") as (saved, _):
            winners = {key: choose(row, {"cone": saved[key, "cone"]}, "v14")[1]
                       for key, row in rows.items() if (key, "cone") in saved}
        _write_programs(output, winners)


def _merge_covered(puzzles, v14, astra, output):
    _verify_coverage(puzzles, v14)
    verify(puzzles, astra)
    left, right = _read_programs(v14), _read_programs(astra)
    _, rows = _puzzle_rows(puzzles)
    programs = {key: left[key] if key in left and len(left[key]) < len(right[key]) else right[key]
                for key in rows}
    _write_programs(output, programs)


def run_portfolio(puzzles, families, output, work_dir, *, jobs=4, resume=False,
                  allow_missing_v14=False):
    puzzles, families, output, work_dir = (
        Path(path).resolve() for path in (puzzles, families, output, work_dir))
    if jobs < 1 or output.exists() or output.is_relative_to(work_dir):
        raise ValueError("use positive jobs and a fresh output outside the work directory")
    if work_dir.is_dir() != resume:
        raise ValueError("use --resume only with an existing portfolio work directory")
    if not resume:
        work_dir.mkdir(parents=True)
    os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")
    os.environ.setdefault("OMP_NUM_THREADS", "1")
    with (work_dir / "portfolio.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        recipe = {"puzzles": sha(puzzles), "families": sha(families), "optimizer": list(OPTIMIZER),
                  "python": sys.version, "allow_missing_v14": allow_missing_v14,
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

        def stage(name, invoke, validator=verify):
            path = work_dir / f"{name}.csv"
            if name in state["stages"]:
                if not path.exists() or state["stages"][name] != sha(path):
                    raise ValueError(f"saved portfolio stage changed: {name}")
                return path, validator(puzzles, path)
            if path.exists():
                raise ValueError(f"unrecorded output in portfolio directory: {name}")
            invoke(path)
            report = validator(puzzles, path)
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
        if allow_missing_v14:
            v14, coverage = stage(
                "v14-covered",
                lambda path: _solve_v14_coverage(puzzles, families, work_dir / "v14.sqlite", path, jobs),
                _verify_coverage,
            )
        else:
            v14, coverage = stage(
                "v14", lambda path: graph("v14", path, ("--version", "v14", "--families", str(families)))
            )
        astra, _ = stage("astra", lambda path: graph("astra", path, ("--version", "v16")))
        combine = _merge_covered if allow_missing_v14 else merge
        combined, merged = stage("combined", lambda path: combine(puzzles, v14, astra, path))
        optimized, final = stage("optimized", lambda path: graph("optimized", path, (*OPTIMIZER, "--baseline", str(combined))))
        if final["score"] > merged["score"]:
            raise ValueError("portfolio optimization regressed")
        atomic_copy(optimized, output)
        return {**final, "v14_covered": coverage["validated"],
                "v14_missing": final["puzzles"] - coverage["validated"]}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("puzzles", type=Path)
    parser.add_argument("--families", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--work-dir", required=True, type=Path)
    parser.add_argument("--jobs", type=int, default=4)
    parser.add_argument("--resume", action="store_true")
    parser.add_argument("--allow-missing-v14", action="store_true",
                        help="use fresh Astra on IDs V14 could not solve")
    args = parser.parse_args()
    try:
        report = run_portfolio(args.puzzles, args.families, args.output, args.work_dir,
                               jobs=args.jobs, resume=args.resume,
                               allow_missing_v14=args.allow_missing_v14)
    except (OSError, ValueError, subprocess.CalledProcessError) as exc:
        parser.exit(2, f"error: {exc}\n")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
