"""Recreate research input views locally. No official puzzle rows belong in Git."""
import argparse
import csv
import json
from pathlib import Path
import subprocess

from run import sha, verify

PUZZLES = "b0c70d849eca078a0e1cf9a4f7b47fd40b7435663f6f84de6725f84724500428"
HISTORY = "590a5a2beae2da824b06940ea4eac7b3e1d514cd2f1e1846af9170796488a080"
COMMIT = "1e561ac8f5786839622d5e88d283fc207ee24539"
SANTA = "competitions/santa-2026/"


def starts(row):
    return max(json.loads(row["starting_values"]))


def has_band(row):
    # Identify a concentration by digit count, without solver outputs.
    target = json.loads(row["targets"])
    return any(sum(len(str(x)) == d for x in target) >= 14 for d in (12, 15, 18))


def put(path, raw):
    if path.exists():
        if path.read_bytes() != raw:
            raise ValueError(f"refuse to overwrite {path}")
    else:
        with path.open("xb") as f:
            f.write(raw)


def table(path, rows):
    from io import StringIO
    stream = StringIO(newline="")
    writer = csv.DictWriter(stream, list(rows[0]))
    writer.writeheader()
    writer.writerows(rows)
    put(path, stream.getvalue().encode())


def main(puzzles, folder, puzzles_only=False):
    if sha(puzzles) != PUZZLES:
        raise ValueError("the frozen runs require the official 1,000 puzzle input")
    folder.mkdir(parents=True, exist_ok=True)
    with puzzles.open(newline="") as f:
        rows = list(csv.DictReader(f))
    # This is a switch for V14's optional short greedy pass. It is not a
    # claim about the unobserved family or the original R06 labels.
    table(folder / "fam.csv", [dict(id=r["id"], family="independent" if starts(r) > 32
                                   else "mixed") for r in rows])
    table(folder / "independent.csv", [row for row in rows if starts(row) > 40])
    table(folder / "structured.csv", [row for row in rows if starts(row) <= 40])
    small = [row for row in rows if starts(row) <= 40]
    table(folder / "bands.csv", [row for row in small if has_band(row)])
    table(folder / "compact.csv", [row for row in small if not has_band(row)])
    # Fixed views of the rows actually finished at the local handoff.
    # hconnect1 completed row 196 before row 183 on its other worker.
    table(folder / "view-rich230.csv", [r for r in rows if starts(r) > 40][:230])
    table(folder / "view-bands61.csv", [r for r in small if has_band(r)][:61])
    table(folder / "view-f216.csv", rows[:216])
    table(folder / "view-h195.csv", [r for r in rows[:196] if r["id"] != "scored_0183"])
    if puzzles_only:
        return
    for dest, source in (
        ("h142224.csv", "submissions/v16-astra-local-portfolio-score-142224.csv"),
        ("astra-rows.csv", "docs/reports/astra-rows.csv"),
    ):
        raw = subprocess.check_output(["git", "show", f"{COMMIT}:{SANTA}{source}"])
        put(folder / dest, raw)
    baseline = verify(puzzles, folder / "h142224.csv")
    if baseline["submission_sha256"] != HISTORY or baseline["score"] != 142224:
        raise ValueError("unexpected history seed")
    print(json.dumps(baseline, indent=2))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("puzzles", type=Path)
    parser.add_argument("folder", type=Path)
    parser.add_argument("--puzzles-only", action="store_true",
                        help="prepare fresh runs without reading any historical answer")
    args = parser.parse_args()
    main(args.puzzles, args.folder, args.puzzles_only)
