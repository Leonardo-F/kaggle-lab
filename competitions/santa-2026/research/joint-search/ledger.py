"""Reconstruct per-program ancestry from replayed files, never from log totals."""
import csv
from dataclasses import dataclass
import json
from pathlib import Path
import sqlite3

from choose import rows
from inputs import COMMIT, HISTORY, PUZZLES
from plan import dependencies, domain, load, PUZZLES as FULL
from run import digest, sha, verify
from checkpoint import digest as checkpoint_digest, validate_group
from algorithms.solver import choose as winner


@dataclass(frozen=True, slots=True)
class Line:
    steps: int
    code: str
    path: tuple

    @property
    def root(self):
        return self.path[0][0]

    @property
    def last(self):
        return self.path[-1][0]

    def compact(self):
        return ">".join(f"{name}={steps}" for name, steps in self.path)


def require(test, why):
    if not test:
        raise ValueError(why)


def programs(path):
    with path.open(newline="") as fp:
        for row in csv.DictReader(fp):
            code = json.loads(row["program"])
            yield row["id"], len(code), digest(code)


def production_meta(path, stage, inputs):
    db = path.with_suffix(".db").resolve()
    connection = sqlite3.connect(f"{db.as_uri()}?mode=ro", uri=True)
    try:
        [(metadata,)] = connection.execute("SELECT * FROM metadata").fetchall()
        meta = json.loads(metadata)
        puzzles = rows(FULL)
        expected = {k: code for k, _, code in programs(path)}
        if meta["version"] == "v14":
            require(meta.get("families") == {k: v["family"] for k, v in
                                              rows(path.parent / "fam.csv").items()},
                    f"{path}: family switch differs")
        # All production runs in this study have exactly one candidate group per ID.
        for k, route, raw, tag in connection.execute("SELECT id, route, payload, digest FROM groups"):
            require([route] == meta["routes"] and tag == checkpoint_digest(metadata, k, route, raw),
                    f"{path}/{k}: checkpoint identity")
            result = json.loads(raw)
            validate_group(puzzles[k], result, route)
            p = (result["programs"]["winner"] if route == "optimizer" else
                 winner(puzzles[k], {route: result}, meta["version"])[1])
            require(digest(p) == expected.pop(k), f"{path}/{k}: production winner mismatch")
        require(not expected, f"{path}: incomplete production checkpoint")
    finally:
        connection.close()
    require(meta["schema"] == 7 and meta["input"] == PUZZLES and meta["split"] == "all",
            f"{path}: bad production fingerprint")
    if stage["tool"] == "production":
        require(meta["version"] == stage["version"] and meta.get("optimization") is None,
                f"{path}: expected a fresh production run")
    else:
        strategy, trials, budget, seed = stage["params"]
        conf = dict(strategy=strategy, trials=trials, pair_budget=budget, seed=seed)
        expected = dict(mode="optimize", config=conf, baseline_sha256=inputs[0], candidate_sha256=[])
        require(meta["optimization"] == expected, f"{path}: production search differs")
    # recover.py hashes the canonical metadata string returned by fingerprint().
    return dict(checkpoint_sha256=digest(metadata), version=meta["version"],
                platform=meta["platform"], python=meta["python"], threads=meta["threads"])


def metadata(path, stage, replay, inputs):
    tool = stage["tool"]
    if tool == "archive":
        require(replay["submission_sha256"] == HISTORY and replay["score"] == 142224,
                f"{path}: noncanonical archive")
        return dict(git=COMMIT)
    info = json.loads(path.with_suffix(".json").read_text())
    if tool in ("production", "optimize"):
        require(info == replay, f"{path}: failed to reproduce verification")
        return production_meta(path, stage, inputs)
    if tool == "recover":
        report = info["report"]
        require(all(report.get(k) == v for k, v in replay.items()), f"{path}: recovery hash")
        require(report["parent"] == inputs[0], f"{path}: wrong recovery parent")
        return dict(binary_sha256=report["exe"], iterations=report["iterations"],
                    checkpoint_sha256=report["checkpoint_meta"])
    require(info["validation"] == replay, f"{path}: replay disagrees with search report")
    if tool == "capture":
        from capture import records
        captured, meta = records(path.parent, stage, inputs)
        require(meta == info["execution"] and
                {k: digest(v) for k, v in captured.items()} == {k: c for k, _, c in programs(path)},
                f"{path}: invalid capture")
        return meta
    if tool == "choose":
        require(inputs == [q["validation"]["submission_sha256"] for q in info["inputs"]],
                f"{path}: different source order")
        return dict(runner_sha256=info["runner"])
    f = info["fingerprint"]
    require(f["inputs"] == inputs and f["puzzles"] == replay["puzzles_sha256"]
            and f["params"] == list(map(str, stage.get("params", [])))
            and f["seed"] == stage.get("seed", 20261214) and bool(f["binary"]) == (tool != "select"),
            f"{path}: wrong run fingerprint")
    require(f["count"] == stage.get("take", replay["puzzles"]), f"{path}: scope mismatch")
    wanted = {k: code for k, _, code in programs(path)}
    selected = sorted(wanted, key=digest)[:f["count"]]
    require(f["selected"] == digest(sorted(selected)), f"{path}: selection mismatch")
    stamp = digest(f)
    with path.with_suffix(".work").open() as fp:
        for line in fp:
            tag, record = json.loads(line)
            k, program, stats = record
            require(tag == digest([stamp, record]) and digest(program) == wanted.pop(k),
                    f"{path}/{k}: checkpoint differs from output")
            item = info["rows"][k]
            require(item["stats"] == stats and item["steps"] == len(program),
                    f"{path}/{k}: search report mismatch")
    require(not wanted, f"{path}: incomplete research checkpoint")
    return dict(runner_sha256=f["runner"], binary_sha256=f["binary"], fingerprint_sha256=stamp)


class Ledger:
    def __init__(self, out: Path, targets):
        require(sha(FULL) == PUZZLES, "expected the frozen official input")
        self.puzzles = rows(FULL)
        self.out = out
        self.stages = dependencies(load(), targets)
        self.results, self.entries, self.roots = {}, {}, {}
        for name in self.stages:
            self.read(name)

    def read(self, name):
        stage = self.stages[name]
        tool = stage["tool"]
        parents = stage.get("inputs", [])
        path = self.out / (name + ".csv")
        subset = domain(stage, self.out)
        if subset != FULL:
            require(all(self.puzzles.get(k) == v for k, v in rows(subset).items()),
                    f"{name}: altered puzzle subset")
        report = verify(subset, path)
        result = {}
        inputs = [self.results[n] for n in parents]
        hashes = [self.entries[n]["replay"]["submission_sha256"] for n in parents]
        meta = metadata(path, stage, report, hashes)
        if tool == "recover":
            require(meta["checkpoint_sha256"] == self.entries[parents[0]]["execution"]["checkpoint_sha256"],
                    f"{name}: wrong checkpoint")
        chosen = [0 for _ in parents]
        added = [0 for _ in parents]
        improved = [0 for _ in parents]
        saved = [0 for _ in parents]
        searched = wins = gain = 0
        for k, steps, code in programs(path):
            if not parents:
                result[k] = Line(steps, code, ((name, steps),))
                continue
            top, index = None, None
            for i, candidates in enumerate(inputs):
                line = candidates.get(k)
                if line is None:
                    continue
                if top is None:
                    added[i] += 1
                elif line.steps < top.steps:
                    improved[i] += 1
                    saved[i] += top.steps-line.steps
                else:
                    continue
                top, index = line, i
            require(top is not None, f"{name}/{k}: missing parent")
            chosen[index] += 1
            searched += top.steps
            require(steps <= top.steps, f"{name}/{k}: regressed")
            if steps == top.steps:
                require(code == top.code, f"{name}/{k}: tie did not retain the earlier program")
                result[k] = top
            else:
                require(tool not in ("select", "choose"), f"{name}/{k}: unaccounted optimization")
                result[k] = Line(steps, code, top.path + ((name, steps),))
                wins += 1
                gain += top.steps-steps
        require(sha(path) == report["submission_sha256"], f"{path}: changed during audit")
        ancestors = set().union(*(self.roots[n] for n in parents)) if parents else {name}
        arm = "fresh" if "h142224" not in ancestors else ("archive" if len(ancestors)==1 else "mixed")
        self.roots[name] = ancestors
        self.results[name] = result
        entry = dict(spec=stage, replay=report, execution=meta, arm=arm)
        if parents:
            entry["selection"] = [dict(input=parent, added=added[i], improvements=improved[i],
                                       saved=saved[i], selected=chosen[i])
                                  for i, parent in enumerate(parents)]
            entry["before_search"] = searched
            entry["optimizer_wins"] = wins
            entry["optimizer_saved"] = gain
            require(searched-gain == report["score"], f"{name}: wrong total")
        self.entries[name] = entry
        print(name, arm, report["validated"], report["score"], f"opt={gain}", flush=True)
