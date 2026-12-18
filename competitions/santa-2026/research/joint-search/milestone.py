"""Capture a fully replayable envelope between the ends of batch jobs.

Only complete lines of in-progress checkpoints participate. This export can
never seed another stage. Final credit is audited against completed runs.
"""
import argparse
from collections import Counter
import csv
import json
import os
from pathlib import Path
import tempfile

from audit import crosscheck, store, TARGET
from choose import rows
from inputs import PUZZLES
from ledger import FULL, Ledger, Line, metadata, programs, require
from plan import dependencies, load
from run import digest, encode, read_seed, sha, verify


def candidates(out, name):
    path = out / f"{name}.csv"
    if path.exists():
        with path.open(newline="") as fp:
            for row in csv.DictReader(fp):
                yield row["id"], json.loads(row["program"])
    elif path.with_suffix(".work").exists():
        with path.with_suffix(".work").open() as fp:
            for line in fp:
                if not line.endswith("\n"):
                    break
                _, (k, program, _) = json.loads(line)
                yield k, program


def collect(out, stages, frozen=None):
    puzzles = rows(FULL)
    require(sha(FULL) == PUZZLES, "unexpected puzzle input")
    archive = {k: v["final_root"] for k, v in rows(out / "astra-rows.csv").items()}
    results, selected, codes = {}, {}, {}
    for name, spec in stages.items():
        result = {}
        for k, program in candidates(out, name):
            require(k in puzzles and k not in result, f"{name}: bad ID")
            code, n = digest(program), len(program)
            parents = [results[p][k] for p in spec.get("inputs", []) if k in results[p]]
            if not spec.get("inputs"):
                line = Line(n, code, ((name, n),))
            else:
                require(parents, f"{name}: missing input for {k}")
                top = min(parents, key=lambda x: x.steps)
                if top.steps == n:
                    require(code == top.code, f"{name}/{k}: invalid tie")
                    line = top
                else:
                    require(n < top.steps and spec["tool"] not in ("select", "choose"),
                            f"{name}/{k}: not a valid improvement")
                    line = Line(n, code, top.path + ((name, n),))
            result[k] = line
            if frozen is not None and frozen.get(k) != code:
                continue
            if k not in selected or selected[k].steps > n:
                selected[k] = line
                codes[k] = program
        results[name] = result
    return describe(puzzles, archive, selected), codes


def describe(puzzles, archive, selected):
    require(selected.keys() == puzzles.keys(), "incomplete envelope")
    detail = []
    for k in puzzles:
        line = selected[k]
        root = line.root
        source = "history/" + archive[k] if root == "h142224" else root
        detail.append(dict(id=k, steps=line.steps, source=source, root=root, last=line.last,
                           lineage=line.compact(), program_sha256=line.code))
    return detail


def continuation(out, names):
    """Follow run.py exports from the two portable CSVs by their parent hashes."""
    report_dir = Path("docs/reports/joint-search")
    summary = json.loads((report_dir / "summary.json").read_text())
    table = rows(report_dir / "rows.csv")
    puzzles = rows(FULL)
    require(sha(FULL) == PUZZLES and sha(report_dir / "rows.csv") == summary["rows_sha256"]
            and table.keys() == puzzles.keys(), "changed handoff or puzzles")
    archive = {k: r["archive_root"] for k, r in table.items()}
    known, best, codes, used = {}, {}, {}, set(load())
    for role in ("best", "fresh"):
        ref = summary["artifacts"][role]
        path = Path("submissions") / ref["file"]
        answer, key = read_seed(path, puzzles)
        require(key == ref["replay"]["submission_sha256"] and answer.keys() == puzzles.keys(),
                f"incorrect seed: {role}")
        result = {}
        for k, p in answer.items():
            chain = tuple((name, int(cost)) for name, cost in
                          (s.split("=") for s in table[k][role + "_lineage"].split(">")))
            require(chain[-1][1] == len(p) and digest(p) == table[k][role + "_program_sha256"],
                    f"incorrect origin: {role}/{k}")
            result[k] = Line(len(p), digest(p), chain)
        known[key] = result
        if role == "best":
            best, codes = result.copy(), answer.copy()
    for name in names:
        require(name.isidentifier() and name not in used, f"invalid or repeated stage: {name}")
        used.add(name)
        path = out / (name + ".csv")
        replay = verify(FULL, path)
        conf = json.loads(path.with_suffix(".json").read_text())["fingerprint"]
        hashes = conf["inputs"]
        require(all(h in known for h in hashes), f"{name}: list all parent stages first")
        spec = dict(tool="native" if conf["binary"] else "select", take=conf["count"],
                    seed=conf["seed"], params=conf["params"])
        metadata(path, spec, replay, hashes)
        result = {}
        for k, p in candidates(out, name):
            prev = min((known[h][k] for h in hashes), key=lambda v: v.steps, default=None)
            if prev and prev.steps == len(p):
                require(digest(p) == prev.code, f"{name}/{k}: wrong tie")
                line = prev
            else:
                require(conf["binary"] and (prev is None or len(p) < prev.steps),
                        f"{name}/{k}: unaccounted change")
                chain = prev.path if prev else ()
                line = Line(len(p), digest(p), chain + ((name, len(p)),))
            result[k] = line
            if line.steps < best[k].steps:
                best[k], codes[k] = line, p
        require(sha(path) == replay["submission_sha256"] and result.keys() == puzzles.keys(),
                f"{name}: changed export")
        known.setdefault(replay["submission_sha256"], result)
    return describe(puzzles, archive, best), codes


def enough(previous, score):
    return previous - score >= 1000 or previous >= TARGET > score


def save(args):
    stages = load()
    if args.targets:
        stages = dependencies(stages, args.targets)
    frozen = None
    if args.existing:
        frozen = {k: code for k, _, code in programs(args.existing)}
    if args.continuation:
        require(not args.targets and not args.existing, "choose one source mode")
        detail, codes = continuation(args.out, args.continuation)
    else:
        detail, codes = collect(args.out, stages, frozen)
    score = sum(r["steps"] for r in detail)
    print(f"Envelope {score}, previous {args.previous}, saved {args.previous-score}", flush=True)
    if not enough(args.previous, score):
        return
    dest = args.destination
    dest.mkdir(parents=True, exist_ok=True)
    name = f"joint-hybrid-score-{score}"
    with tempfile.TemporaryDirectory(dir=dest) as work:
        tmp = Path(work)
        answer = tmp / f"{name}.csv"
        source = tmp / f"{name}-rows.csv"
        with answer.open("x", newline="") as fp:
            writer = csv.writer(fp)
            writer.writerow(("id", "program"))
            writer.writerows((row["id"], encode(codes[row["id"]])) for row in detail)
        with source.open("x", newline="") as fp:
            writer = csv.DictWriter(fp, list(detail[0]), lineterminator="\n")
            writer.writeheader()
            writer.writerows(detail)
        if args.existing:
            require(answer.read_bytes() == args.existing.read_bytes(), "existing CSV mismatch")
        [report] = crosscheck([answer])
        require(report["score"] == score and report["validated"] == len(detail), "replay failed")
        summary = dict(file=answer.name, replay=report, previous=args.previous, rows=source.name,
                       rows_sha256=sha(source), saved=args.previous-score,
                       sources=dict(Counter(r["source"] for r in detail)))
        if args.continuation:
            summary["continuation"] = args.continuation
            summary["run_reports"] = {s: sha(args.out / (s + ".json")) for s in args.continuation}
        record = tmp / f"{name}.json"
        store(record, summary)
        for path in (source, answer, record):
            target = dest / path.name
            if target.exists():
                require(target.read_bytes() == path.read_bytes(), f"refuse to replace {target}")
            else:
                os.link(path, target)
        print(json.dumps(summary, sort_keys=True))


def check(args):
    report = json.loads(args.record.read_text())
    answer = args.record.parent / report["file"]
    details = args.record.parent / report["rows"]
    require(crosscheck([answer])[0] == report["replay"], "invalid milestone")
    require(sha(details) == report["rows_sha256"], "changed attribution")
    table = rows(details)
    require(table.keys() == rows(FULL).keys(), "incomplete attribution")
    require(report["previous"]-report["replay"]["score"] == report["saved"] and
            enough(report["previous"], report["replay"]["score"]), "invalid threshold")
    require(dict(Counter(r["source"] for r in table.values())) == report["sources"],
            "source totals differ")
    if "continuation" in report:
        names = report["continuation"]
        require({s: sha(args.out / (s + ".json")) for s in names} == report["run_reports"],
                "changed run reports")
        expected, codes = continuation(args.out, names)
        require([{k: str(v) for k, v in row.items()} for row in expected] == list(table.values())
                and all(digest(codes[k]) == tag for k, _, tag in programs(answer)),
                "continuation differs from delivered milestone")
        print(f"Verified {answer}: {len(table)} complete lineages")
        return
    # A previously delivered milestone can include a finished row from a
    # then-unfinished stage. Reconcile its original name with the audited
    # subset export without requiring a fabricated full-domain output.
    aliases = {spec["source"]: name for name, spec in load().items()
               if spec["tool"] == "capture" and (args.out / (name + ".csv")).exists()
               and not (args.out / (spec["source"] + ".csv")).exists()}
    requested = {aliases.get(row["last"], row["last"]) for row in table.values()}
    ledger = Ledger(args.out, requested)
    original = {v: k for k, v in aliases.items()}
    archive = rows(args.out / "astra-rows.csv")
    for k, steps, code in programs(answer):
        row = table[k]
        line = ledger.results[aliases.get(row["last"], row["last"])][k]
        line = Line(line.steps, line.code, tuple((original.get(s, s), n) for s, n in line.path))
        origin = "history/" + archive[k]["final_root"] if line.root == "h142224" else line.root
        require(line.code == code == row["program_sha256"] and line.steps == steps == int(row["steps"])
                and row["root"] == line.root and row["lineage"] == line.compact()
                and row["source"] == origin, f"unverified milestone source for {k}")
    print(f"Verified {answer}: {len(table)} complete lineages")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="action", required=True)
    export = sub.add_parser("save")
    export.add_argument("out", type=Path)
    export.add_argument("destination", type=Path)
    export.add_argument("--previous", type=int, required=True)
    export.add_argument("--targets", nargs="+")
    export.add_argument("--existing", type=Path)
    export.add_argument("--continuation", nargs="+", metavar="NAME",
                        help="ordered full run.py stages continuing the two archived CSVs")
    audit = sub.add_parser("check")
    audit.add_argument("out", type=Path)
    audit.add_argument("record", type=Path)
    args = parser.parse_args()
    (save if args.action == "save" else check)(args)
