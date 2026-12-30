"""Merge verified from-scratch candidate CSVs by per-puzzle shortest program.

Candidates may cover a domain subset of the puzzles.  Every row is replayed
against the official puzzle before it can win; ties keep the earlier source
(the base CSV first), so the result is deterministic and no optimizer is used.
"""

import argparse
import csv
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))
from algorithms.common import replay  # noqa: E402


def load_puzzles(path):
    rows = list(csv.DictReader(open(path, newline="")))
    return {row["id"]: row for row in rows}


def load_candidate(path, puzzles):
    programs = {}
    for row in csv.DictReader(open(path, newline="")):
        pid = row["id"]
        if pid not in puzzles or pid in programs:
            raise ValueError(f"{path}: unknown or duplicate id {pid}")
        program = json.loads(row["program"])
        if len(program) != replay(puzzles[pid], program):
            raise ValueError(f"{path}: invalid program for {pid}")
        programs[pid] = program
    return programs


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("puzzles")
    parser.add_argument("base")
    parser.add_argument("candidates", nargs="+")
    parser.add_argument("--output", required=True)
    parser.add_argument("--report")
    args = parser.parse_args()

    puzzles = load_puzzles(args.puzzles)
    sources = [("base", load_candidate(args.base, puzzles))]
    for path in args.candidates:
        sources.append((Path(path).stem, load_candidate(path, puzzles)))

    current = {pid: list(sources[0][1][pid]) for pid in puzzles}
    origin = {pid: "base" for pid in puzzles}
    wins = {}
    for name, programs in sources[1:]:
        won = 0
        saved = 0
        for pid, program in programs.items():
            if pid not in current or len(program) >= len(current[pid]):
                continue
            saved += len(current[pid]) - len(program)
            current[pid] = program
            origin[pid] = name
            won += 1
        wins[name] = {"wins": won, "saved": saved}

    with open(args.output, "w", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow(("id", "program"))
        for pid in puzzles:
            writer.writerow((pid, json.dumps(current[pid], separators=(",", ":"))))

    report = {
        "puzzles": len(puzzles),
        "score": sum(len(p) for p in current.values()),
        "max_steps": max(map(len, current.values())),
        "sources": {name: len(programs) for name, programs in sources},
        "wins": wins,
        "origin_counts": {name: sum(v == name for v in origin.values())
                          for name in [s[0] for s in sources]},
    }
    if args.report:
        Path(args.report).write_text(json.dumps(report, indent=2, sort_keys=True) + "\n")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
