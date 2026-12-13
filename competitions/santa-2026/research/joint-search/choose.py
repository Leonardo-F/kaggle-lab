"""Select intact answers by length. Sources may cover explicit puzzle subsets."""
import argparse
import csv
import json
import os
from pathlib import Path
import tempfile

from run import encode, read_seed, sha, verify


def rows(path):
    with path.open(newline="") as f:
        raw = list(csv.DictReader(f))
    by_id = {r["id"]: r for r in raw}
    if not raw or len(raw) != len(by_id):
        raise ValueError(f"invalid IDs in {path}")
    return by_id


def choose(puzzles, output, sources):
    complete = rows(puzzles)
    selected = {}
    inputs = []
    record = {k: dict(choice=None, inputs=[]) for k in complete}
    for i, (subset, source) in enumerate(sources):
        domain = rows(subset)
        if any(complete.get(k) != row for k, row in domain.items()):
            raise ValueError(f"{subset}: changed or unknown puzzle")
        candidates, expected = read_seed(source, domain)
        info = verify(subset, source)
        if info["submission_sha256"] != expected:
            raise ValueError(f"{source}: changed during verification")
        saved = wins = added = 0
        for k in complete:
            p = candidates.get(k)
            record[k]["inputs"].append(None if p is None else len(p))
            if p is None:
                continue
            if k in selected:
                if len(selected[k]) <= len(p):
                    continue
                saved += len(selected[k]) - len(p)
                wins += 1
            else:
                added += 1
            selected[k] = p
            record[k].update(choice=i, steps=len(p))
        inputs.append(dict(validation=info, wins=wins, saved=saved, added=added))
    if selected.keys() != complete.keys():
        raise ValueError("incomplete combined coverage")
    output.parent.mkdir(parents=True, exist_ok=True)
    report_path = output.with_suffix(".json")
    if output.exists() or report_path.exists():
        raise FileExistsError(output)
    with tempfile.TemporaryDirectory(dir=output.parent) as work:
        work = Path(work)
        with (work / "out.csv").open("w", newline="") as f:
            w = csv.writer(f)
            w.writerow(["id", "program"])
            w.writerows((k, encode(selected[k])) for k in complete)
        result = verify(puzzles, work / "out.csv")
        report = dict(validation=result, inputs=inputs, rows=record, runner=sha(Path(__file__)))
        (work / "out.json").write_text(encode(report) + "\n")
        os.link(work / "out.csv", output)
        os.link(work / "out.json", report_path)
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("puzzles", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--source", type=Path, nargs=2, action="append", required=True,
                        metavar=("PUZZLES", "PROGRAMS"))
    args = parser.parse_args()
    result = choose(args.puzzles, args.output, args.source)
    print(json.dumps({k: v for k, v in result.items() if k != "rows"}, indent=2))
