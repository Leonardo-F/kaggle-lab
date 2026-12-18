"""Rebuild the study report from completed jobs, or verify the two archived CSVs."""
import argparse
from collections import Counter
import csv
import json
from pathlib import Path
import shutil
import subprocess
import tempfile

from choose import rows
from inputs import COMMIT, HISTORY, PUZZLES
from ledger import FULL, Ledger, programs, require, sha, verify
from plan import HERE, load

ARMS = ("archive", "solvers", "fresh", "historic", "best")
MARGINS = ("new_solver", "fresh_optimizer", "history_optimizer", "mixed_optimizer")
SNAPSHOTS = ("fresh", "best")
TARGET = 130000


def store(path, obj):
    with path.open("x") as fp:
        json.dump(obj, fp, indent=2, sort_keys=True)
        fp.write("\n")


def read(path):
    return json.loads(path.read_text())


def crosscheck(paths):
    command = ["node", HERE / "replay.cjs", FULL, *paths]
    outputs = subprocess.check_output(command, text=True).splitlines()
    require(len(outputs) == len(paths), "missing simulator report")
    result = []
    for path, line in zip(paths, outputs, strict=True):
        simulator = json.loads(line)
        python = verify(FULL, path)
        require(python["validated"] == 1000 and python["puzzles_sha256"] == PUZZLES
                and all(simulator[k] == v for k, v in python.items()),
                f"{path}: Python and BigInt disagree")
        result.append(simulator)
    return result


def marginal(before, solvers, fresh, historic, best):
    # Ordered counterfactuals. Charge only changes that beat the current
    # per-puzzle minimum. Branch-local savings must never be summed.
    require(fresh <= solvers and historic <= before and best <= min(historic, fresh),
            "inconsistent envelopes or regression")
    values = [before, min(before, solvers), min(before, fresh), min(historic, fresh), best]
    return dict(zip(MARGINS, [a-b for a, b in zip(values, values[1:])], strict=True))


def statistics(records):
    def col(name):
        return [int(r[name]) for r in records]

    def distrib(name):
        return dict(sorted(Counter(r[name] for r in records).items()))

    totals = {k: sum(col(k + "_steps")) for k in ARMS}
    deltas = {k: dict(steps=sum(col(k)), wins=sum(x > 0 for x in col(k))) for k in MARGINS}
    require(sum(g["steps"] for g in deltas.values()) == totals["archive"]-totals["best"],
            "stage credits do not add up")
    origins = {k: distrib(k) for k in ("archive_root", "solvers_root", "fresh_root", "fresh_last",
                                        "best_root", "best_source", "best_last")}
    difference = col("saved")
    mix = sum(min(a,b) for a,b in zip(col("archive_steps"), col("fresh_steps")))
    prior = sum(min(a,b) for a,b in zip(col("historic_steps"), col("fresh_steps")))
    return dict(totals=totals, marginal_from_history=deltas, origins=origins,
                saved=sum(difference), improved=sum(x > 0 for x in difference),
                ties=sum(x == 0 for x in difference),
                fresh_optimizer_saved=totals["solvers"]-totals["fresh"],
                history_optimizer_saved=totals["archive"]-totals["historic"],
                fresh_plus_original_history=mix, fresh_plus_optimized_history=prior,
                target_exclusive=TARGET, beats_target=totals["best"] < TARGET,
                shortfall_to_pass=max(0, totals["best"] - (TARGET - 1)),
                aggregate_reference_only=142153, difference_vs_reference=142153-totals["best"])


def build_rows(ledger, selected):
    previous = rows(ledger.out / "astra-rows.csv")
    require(previous.keys() == ledger.puzzles.keys(), "history lineage coverage")
    records = []
    for k in ledger.puzzles:
        source = previous[k]
        traces = {role: ledger.results[name][k] for role, name in selected.items()}
        require(traces["archive"].steps == int(source["final"]), f"{k}: history mismatch")
        row = dict(id=k, archive_root=source["final_root"], archive_last=source["final_last"])
        for role, line in traces.items():
            row[role + "_steps"] = line.steps
            if role != "archive":
                row[role + "_root"] = line.root
                row[role + "_last"] = line.last
                row[role + "_lineage"] = line.compact()
            row[role + "_program_sha256"] = line.code
        root = traces["best"].root
        row["best_source"] = ("history/" + row["archive_root"] if root == "h142224" else root)
        row.update(marginal(*(traces[k].steps for k in ARMS)))
        row["saved"] = traces["archive"].steps-traces["best"].steps
        records.append(row)
    return records


def generate(args):
    names = dict(archive="h142224", solvers=args.solvers, fresh=args.fresh,
                 historic=args.historic, best=args.best)
    ledger = Ledger(args.runs, names.values())
    for role, name in names.items():
        expected_arm = ("fresh" if role in ("solvers", "fresh") else
                        "archive" if role in ("archive", "historic") else "mixed")
        require(ledger.entries[name]["arm"] == expected_arm and
                ledger.results[name].keys() == ledger.puzzles.keys(), f"{name}: invalid {role} arm")
    # A solver portfolio may only choose intact programs from fresh constructors.
    for name in ledger.roots[args.fresh] | ledger.roots[args.best]:
        if name == "h142224":
            continue
        require(name in ledger.roots[args.solvers], f"{name}: uncounted fresh constructor")
    require(all(len(r.path) == 1 for r in ledger.results[args.solvers].values()),
            "found an exported optimizer output in the constructor baseline")
    records = build_rows(ledger, names)
    report = statistics(records)
    report.update(roles=names, puzzles_sha256=PUZZLES, archive_git=COMMIT,
                  archive_sha256=HISTORY, archive_rows_sha256=sha(args.runs / "astra-rows.csv"))
    args.destination.parent.mkdir(parents=True, exist_ok=True)
    if args.destination.exists():
        raise FileExistsError(args.destination)
    with tempfile.TemporaryDirectory(dir=args.destination.parent) as temp:
        folder = Path(temp) / "export"
        folder.mkdir()
        store(folder / "stages.json", ledger.entries)
        with (folder / "rows.csv").open("x", newline="") as fp:
            writer = csv.DictWriter(fp, list(records[0]), lineterminator="\n")
            writer.writeheader()
            writer.writerows(records)
        report["stages_sha256"] = sha(folder / "stages.json")
        report["rows_sha256"] = sha(folder / "rows.csv")
        paths = []
        for role in SNAPSHOTS:
            label = "fresh" if role == "fresh" else "hybrid"
            target = folder / f"joint-{label}-score-{report['totals'][role]}.csv"
            shutil.copyfile(args.runs / (names[role]+".csv"), target)
            paths.append(target)
        report["artifacts"] = {
            role: dict(file=path.name, replay=summary)
            for role, path, summary in zip(SNAPSHOTS, paths, crosscheck(paths), strict=True)}
        store(folder / "summary.json", report)
        check(folder, folder)
        folder.rename(args.destination)


def check(folder, submissions):
    report = read(folder / "summary.json")
    require(sha(folder / "rows.csv") == report["rows_sha256"] and
            sha(folder / "stages.json") == report["stages_sha256"], "changed report files")
    require(report["archive_sha256"] == HISTORY and report["archive_git"] == COMMIT,
            "history archive reference")
    by_id = rows(folder / "rows.csv")
    require(by_id.keys() == rows(FULL).keys() and len(by_id) == 1000, "ID coverage")
    stages = read(folder / "stages.json")
    specs = load()
    for name, item in stages.items():
        require(specs[name] == item["spec"], f"{name}: changed parameters")
        if specs[name]["tool"] == "capture":
            require(item["execution"]["source"] == specs[specs[name]["source"]] and
                    item["execution"]["count"] == item["replay"]["validated"],
                    f"{name}: invalid source or capture size")
    for k, row in by_id.items():
        scores = [int(row[arm + "_steps"]) for arm in ARMS]
        require(all(int(row[m]) == d for m, d in marginal(*scores).items()) and
                int(row["saved"]) == scores[0]-scores[-1], f"{k}: marginal credits")
        for arm in ARMS[1:]:
            links = [x.split("=") for x in row[arm + "_lineage"].split(">")]
            require(links[0][0] == row[arm + "_root"] and links[-1][0] == row[arm + "_last"] and
                    int(links[-1][1]) == int(row[arm + "_steps"]), f"{k}/{arm}: invalid ancestry")
            require(not specs[links[0][0]].get("inputs"), f"{k}: invalid root")
            require(all(a in stages and b in stages and int(x)>int(y)
                        for (a,x),(b,y) in zip(links, links[1:])), f"{k}: invalid improvement")
            if arm in ("solvers", "fresh"):
                require(all(stages[name]["arm"] == "fresh" for name, _ in links),
                        f"{k}: history leak")
        require(len(row["solvers_lineage"].split(">")) == 1, f"{k}: solver origin")
        require(row["historic_root"] == "h142224", f"{k}: historical origin")
        expected = ("history/" + row["archive_root"] if row["best_root"] == "h142224"
                    else row["best_root"])
        require(row["best_source"] == expected, f"{k}: source")
    stats = statistics(list(by_id.values()))
    require(all(report[k] == v for k, v in stats.items()), "inconsistent summary")
    for role, name in report["roles"].items():
        require(stats["totals"][role] == stages[name]["replay"]["score"], f"{role}: stage total")
    paths = [submissions / report["artifacts"][k]["file"] for k in SNAPSHOTS]
    for role, path, replay in zip(SNAPSHOTS, paths, crosscheck(paths), strict=True):
        expected = report["artifacts"][role]["replay"]
        require(replay == expected, f"{role}: changed CSV or simulator")
        original = stages[report["roles"][role]]["replay"]
        require(all(replay[k] == v for k, v in original.items()), f"{role}: archived bytes")
        for k, steps, code in programs(path):
            row = by_id[k]
            require(steps == int(row[role+"_steps"]) and code == row[role+"_program_sha256"],
                    f"{role}/{k}: wrong program")
    print(json.dumps(stats, indent=2))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    build = sub.add_parser("build")
    build.add_argument("runs", type=Path)
    build.add_argument("destination", type=Path)
    for arg in ARMS[1:]:
        build.add_argument("--"+arg, required=True)
    test = sub.add_parser("check")
    test.add_argument("folder", type=Path)
    test.add_argument("--submissions", type=Path, default=Path("submissions"))
    args = parser.parse_args()
    if args.command == "build":
        generate(args)
    else:
        check(args.folder, args.submissions)


if __name__ == "__main__":
    main()
