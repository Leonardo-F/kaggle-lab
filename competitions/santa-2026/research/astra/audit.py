"""Replay every Astra stage and audit provenance against its declared parents.

Run after reproduce.sh with the same two paths. Uses the repository verifier.
The CSV records lengths, the cold/seed lineage, and the last successful pass.
"""
import argparse
from collections import Counter
import csv
import hashlib
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))
from verify import verify

# No parents: a frozen input or a cold solver. One parent: keep all ties.
# Two parents: repository merge_submissions, second wins ties.
STAGES = {
    "base": (), "independent": (),
    "bfull": ("base",), "strong": ("base",), "trial1": ("strong", "bfull"),
    "strong2": ("trial1",), "wfull": ("base",), "trial2": ("wfull", "strong2"),
    "beam": ("trial2",), "own0": ("independent", "beam"), "own1": ("own0",),
    "own2": ("own1",), "own3": ("own2",), "own4": ("own3",), "own5": ("own4",),
    "wang": ("base",), "raw": (), "whansen": ("raw",),
    "coldpair": ("whansen", "independent"), "coldboost": ("coldpair",),
    "coldres": ("coldboost",), "coldfinal": ("coldres",),
    "ext1": ("whansen", "own0"), "frontier0": ("wang", "ext1"),
    "frontier1": ("frontier0",), "frontier2": ("own2", "frontier1"),
    "frontier3": ("frontier2",), "no_weave": ("frontier3",), "weave": ("frontier3",),
    "wang2": ("frontier3",), "f4": ("own4", "wang2"), "f5": ("weave", "f4"),
    "f6": ("own5", "f5"), "f7": ("coldfinal", "f6"), "final": ("f7",),
}


def rows(path):
    with path.open(newline="") as f:
        for row in csv.DictReader(f):
            tape = json.loads(row["program"])
            canon = json.dumps(tape, separators=(",", ":")).encode()
            yield row["id"], (len(tape), hashlib.sha256(canon).digest())


def audit(puzzles, folder, own_only):
    history = {}
    lineage = {}
    summary = {}
    for name, parents in STAGES.items():
        if name == "wang" and own_only:
            break
        path = (ROOT / "submissions/v16-r06-history-score-144697.csv"
                if name == "base" else folder / (name + ".csv"))
        report = verify(puzzles, path)
        current = history[name] = dict(rows(path))
        origins = lineage[name] = {}
        selected = Counter()
        for pid, (count, digest) in current.items():
            if not parents:
                origins[pid] = (name, name)
                continue
            parent = parents[-1]
            if len(parents) == 2:
                if history[parents[0]][pid][0] < history[parent][pid][0]:
                    parent = parents[0]
                if current[pid] != history[parent][pid]:
                    raise ValueError(f"{name}/{pid}: incorrect merge or tie")
            previous, old = history[parent][pid]
            if count > previous or (count == previous and digest != old):
                raise ValueError(f"{name}/{pid}: regression or unexpected tie rewrite")
            source, last = lineage[parent][pid]
            origins[pid] = (source, name if count < previous else last)
            selected[parent] += 1
        report["parents"] = parents
        if parents:
            ref = history[parents[-1]]
            report["wins_vs_last_parent"] = sum(row[0] < ref[i][0] for i, row in current.items())
            report["savings_vs_last_parent"] = summary[parents[-1]]["score"] - report["score"]
            if len(parents) == 2:
                report["chosen"] = selected
        report["roots"] = Counter(source for source, _ in origins.values())
        summary[name] = report
        print(name, report["validated"], report["score"], flush=True)
    outputs = ["own5"] if own_only else ["own5", "coldfinal", "final"]
    for name in outputs:
        base = history["base"]
        delta = [base[i][0] - r[0] for i, r in history[name].items()]
        summary[name]["vs_r06"] = {
            "steps_saved": sum(delta), "wins": sum(x > 0 for x in delta),
            "ties": delta.count(0), "losses": sum(x < 0 for x in delta), "max_saving": max(delta)}
    with (folder / "astra-rows.csv").open("w", newline="") as f:
        writer = csv.writer(f, lineterminator="\n")
        writer.writerow(["id", *history, *(n + suffix for n in outputs for suffix in ("_root", "_last"))])
        for pid in sorted(history["base"]):
            writer.writerow([pid, *(h[pid][0] for h in history.values()),
                             *(tag for n in outputs for tag in lineage[n][pid])])
    (folder / "astra-runs.json").write_text(json.dumps(summary, indent=2) + "\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("puzzles", type=Path)
    parser.add_argument("folder", type=Path)
    parser.add_argument("--own-only", action="store_true")
    args = parser.parse_args()
    audit(args.puzzles, args.folder, args.own_only)
