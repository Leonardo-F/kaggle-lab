"""Select the per-puzzle shortest program from several verified submission CSVs.

This is archive-time post-processing, not a solver.  Every input is fully
re-verified with the repository's single ``src/verify.py`` verifier before any
program is compared.  For every puzzle the shortest parsed JSON instruction
list wins; the last input wins ties, so callers can put the newest/best
candidate last.  The result is written to a temporary file in the output
directory, independently verified, and only then atomically published.

It never imports the default solver CLI and is not part of the solver
fingerprint.

Usage::

    python src/best_of_submissions.py <puzzles.csv> <old.csv> ... <latest.csv> \
        -o <output.csv> [--expect-score N]
"""

from __future__ import annotations

import argparse
import csv
import json
import os
import tempfile
from pathlib import Path

from verify import verify


def _puzzle_ids(path: Path) -> list[str]:
    with path.open(encoding="utf-8", newline="") as stream:
        rows = list(csv.DictReader(stream))
    ids = [row["id"] for row in rows]
    if not ids or len(ids) != len(set(ids)):
        raise ValueError(f"{path}: expected nonempty puzzles with unique IDs")
    return ids


def _programs(path: Path, puzzle_ids: set[str]) -> dict[str, list]:
    with path.open(encoding="utf-8", newline="") as stream:
        reader = csv.DictReader(stream)
        if reader.fieldnames != ["id", "program"]:
            raise ValueError(f"{path}: expected the submission header id,program")
        rows = list(reader)
    programs = {row["id"]: json.loads(row["program"]) for row in rows}
    if set(programs) != puzzle_ids:
        raise ValueError(f"{path}: puzzle IDs do not match the puzzle file")
    return programs


def best_of(puzzles_path, submission_paths, output_path, expect_score=None):
    """Select the per-puzzle shortest program across verified submissions.

    ``submission_paths`` is ordered oldest/worst to newest/best: an input that
    ties the current minimum replaces it only when it comes later.  Returns a
    JSON-serialisable summary; raises on any invalid input or output.
    """
    puzzles_path = Path(puzzles_path)
    output_path = Path(output_path)
    inputs = [Path(path) for path in submission_paths]
    if len(inputs) < 2:
        raise ValueError("need at least two submission CSVs to compare")
    if len(set(path.resolve() for path in inputs)) != len(inputs):
        raise ValueError("duplicate input submission path")
    if output_path.exists():
        raise FileExistsError(f"output already exists: {output_path}")

    puzzle_ids = _puzzle_ids(puzzles_path)
    id_set = set(puzzle_ids)
    reports = [verify(puzzles_path, path) for path in inputs]
    programs = [_programs(path, id_set) for path in inputs]

    chosen = {}
    chosen_source = {}
    for pid in puzzle_ids:
        best_index = 0
        for index in range(1, len(inputs)):
            if len(programs[index][pid]) <= len(programs[best_index][pid]):
                best_index = index
        chosen[pid] = programs[best_index][pid]
        chosen_source[pid] = best_index

    score = sum(len(program) for program in chosen.values())
    max_steps = max((len(program) for program in chosen.values()), default=0)
    if expect_score is not None and score != expect_score:
        raise ValueError(f"expected score {expect_score}, got {score}")

    descriptor, temp_name = tempfile.mkstemp(
        dir=output_path.parent, prefix=f".{output_path.name}.", suffix=".tmp"
    )
    temp_path = Path(temp_name)
    try:
        with os.fdopen(descriptor, "w", encoding="utf-8", newline="") as stream:
            writer = csv.writer(stream)
            writer.writerow(("id", "program"))
            for pid in puzzle_ids:
                writer.writerow((pid, json.dumps(chosen[pid], separators=(",", ":"))))
        output_report = verify(puzzles_path, temp_path)
        if (
            output_report["validated"] != len(puzzle_ids)
            or output_report["score"] != score
            or output_report["max_steps"] != max_steps
        ):
            raise ValueError("selected output failed independent verification")
        os.chmod(temp_path, 0o644)
        os.replace(temp_path, output_path)
    except BaseException:
        output_path.unlink(missing_ok=True)
        raise
    finally:
        temp_path.unlink(missing_ok=True)

    comparison = []
    winner_counts = {str(path): 0 for path in inputs}
    for index, path in enumerate(inputs):
        shortest = sole_shortest = longer = identical = 0
        for pid in puzzle_ids:
            length = len(programs[index][pid])
            minimum = len(chosen[pid])
            if length < minimum:
                raise AssertionError("selected program is not the shortest")
            if length == minimum:
                shortest += 1
                if chosen_source[pid] == index:
                    winner_counts[str(path)] += 1
                others = [len(programs[other][pid]) for other in range(len(inputs))
                          if other != index]
                if all(length < other for other in others):
                    sole_shortest += 1
            else:
                longer += 1
            if programs[index][pid] == chosen[pid]:
                identical += 1
        comparison.append({
            "path": str(path),
            "score": reports[index]["score"],
            "max_steps": reports[index]["max_steps"],
            "sha256": reports[index]["submission_sha256"],
            "shortest": shortest,
            "sole_shortest": sole_shortest,
            "longer": longer,
            "chosen": winner_counts[str(path)],
            "identical_to_output": identical,
        })

    return {
        "puzzles": len(puzzle_ids),
        "validated": output_report["validated"],
        "score": score,
        "max_steps": max_steps,
        "tie_break": "last input wins ties",
        "puzzles_sha256": output_report["puzzles_sha256"],
        "inputs": comparison,
        "winner_counts": winner_counts,
        "output": {
            "path": str(output_path),
            "sha256": output_report["submission_sha256"],
        },
        "expect_score": (
            {"expected": expect_score, "actual": score, "ok": True}
            if expect_score is not None else None
        ),
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("puzzles", type=Path)
    parser.add_argument("submissions", type=Path, nargs="+",
                        help="oldest/worst first; later inputs win length ties")
    parser.add_argument("-o", "--output", type=Path, required=True)
    parser.add_argument("--expect-score", type=int)
    args = parser.parse_args(argv)
    try:
        summary = best_of(
            args.puzzles, args.submissions, args.output, args.expect_score
        )
    except (OSError, ValueError) as error:
        parser.exit(1, f"error: {error}\n")
    print(json.dumps(summary, indent=2))
    return 0


if __name__ == "__main__":
    main()
