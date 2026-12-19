"""Durable group checkpoints for independent solving and explicit answer optimization."""
import csv
import fcntl
import hashlib
import json
import os
import platform
import sqlite3
import sys
import tempfile
from concurrent.futures import ProcessPoolExecutor, as_completed
from contextlib import contextmanager
from pathlib import Path

import numpy
import scipy
from algorithms.common import replay
from algorithms.optimizer_inputs import optimize_group
from algorithms.solver import OPTIONAL_ROUTE, POSTPROCESS_VERSION, SOLVER_VERSION, choose, routes_for, solve_group
from verify import verify

SRC = Path(__file__).resolve().parent
SCHEMA = 7
BOUND_SOURCES = ("checkpoint.py", "graph_solver.py", "verify.py") + tuple(sorted(
    p.relative_to(SRC).as_posix() for p in (SRC / "algorithms").rglob("*")
    if p.is_file() and p.suffix in {".py", ".cpp", ".h", ".hpp", ".json"}
    and "__pycache__" not in p.parts))


class IncompleteGroups(ValueError):
    """The search finished, but some requested groups produced no legal result."""


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def canon(obj):
    return json.dumps(obj, sort_keys=True, separators=(",", ":"))


def fingerprint(puzzles, split, manifest, version=SOLVER_VERSION, families=None, optimization=None):
    manifest = manifest or {"compiler": None, "flags": [], "compat_include": None, "binaries": {}}
    return canon({
                  **({"families": families} if version == POSTPROCESS_VERSION else {}),
                  "schema": SCHEMA, "version": version,
                  "routes": ["optimizer"] if optimization else list(routes_for(version)),
                  "optimization": optimization, "input": sha(puzzles),
                  "split": split, "python": sys.version, "platform": platform.platform(),
                  "numpy": numpy.__version__, "scipy": scipy.__version__,
                  "threads": {k: os.environ.get(k) for k in ("OPENBLAS_NUM_THREADS", "OMP_NUM_THREADS", "MKL_NUM_THREADS", "PYTHONHASHSEED")},
                  "sources": {name: sha(SRC / name) for name in BOUND_SOURCES},
                  "compiler": manifest["compiler"], "flags": manifest["flags"],
                  "adaptive_flags": manifest.get("adaptive_flags", {}),
                  "compat_include": manifest["compat_include"],
                  "binaries": {k: v["sha256"] for k, v in manifest["binaries"].items()}})


def validate_group(row, result, group=None):
    programs, scores = result["programs"], result["scores"]
    if result["id"] != row["id"] or (not programs and group != OPTIONAL_ROUTE) or programs.keys() != scores.keys():
        raise ValueError("checkpoint group identity or candidate inventory mismatch")
    for name, program in programs.items():
        if type(scores[name]) is not int or replay(row, program) != scores[name]:
            raise ValueError("checkpoint candidate score mismatch")


def digest(meta, pid, group, payload):
    return hashlib.sha256(canon([meta, pid, group, payload]).encode()).hexdigest()


@contextmanager
def open_checkpoint(path, resume, meta, rows, version=SOLVER_VERSION, routes=None):
    routes = routes_for(version) if routes is None else routes
    if path is None:
        yield {}, lambda *args: None
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(str(path) + ".lock", "a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        if path.exists() != resume:
            raise ValueError("use --resume only with an existing checkpoint; otherwise choose a fresh path")
        db = sqlite3.connect(path)
        try:
            if resume:
                try:
                    old = db.execute("SELECT value FROM metadata").fetchone()
                except sqlite3.Error as exc:
                    raise ValueError("legacy or invalid checkpoint; start a new database") from exc
                if old != (meta,):
                    raise ValueError("checkpoint fingerprint changed; start a new database")
            else:
                with db:
                    db.execute("CREATE TABLE metadata (value TEXT NOT NULL)")
                    db.execute("INSERT INTO metadata VALUES (?)", (meta,))
                    db.execute("CREATE TABLE groups (id TEXT, route TEXT, payload TEXT, digest TEXT, PRIMARY KEY(id, route))")
            saved = {}
            for pid, group, raw, checksum in db.execute("SELECT id, route, payload, digest FROM groups"):
                if pid not in rows or group not in routes or checksum != digest(meta, pid, group, raw):
                    raise ValueError("checkpoint record identity or digest mismatch")
                result = json.loads(raw)
                validate_group(rows[pid], result, group)
                saved[pid, group] = result

            def commit(pid, group, result):
                # Do not sort program keys: frozen tie-breaking depends on insertion order.
                raw = json.dumps(result, separators=(",", ":"))
                with db:
                    db.execute("INSERT INTO groups VALUES (?, ?, ?, ?)", (pid, group, raw, digest(meta, pid, group, raw)))
            yield saved, commit
        finally:
            db.close()


def export(puzzles, rows, saved, output, version=SOLVER_VERSION, optimizer=False):
    routes = routes_for(version)
    output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=output.parent) as tmp:
        tmp = Path(tmp)
        candidate = tmp / "submission.csv"
        with candidate.open("w", newline="", encoding="utf-8") as f:
            writer = csv.writer(f)
            writer.writerow(("id", "program"))
            for pid, row in rows.items():
                if optimizer:
                    program = saved[pid, "optimizer"]["programs"]["winner"]
                else:
                    _, program, _ = choose(row, {g: saved[pid, g] for g in routes}, version)
                writer.writerow((pid, json.dumps(program, separators=(",", ":"))))
        subset = tmp / "puzzles.csv"
        with subset.open("w", newline="", encoding="utf-8") as f:
            writer = csv.DictWriter(f, fieldnames=list(next(iter(rows.values()))))
            writer.writeheader()
            writer.writerows(rows.values())
        report = verify(subset, candidate)
        # The independent validator hashes the actual input for full runs.
        with puzzles.open(newline="", encoding="utf-8") as f:
            if list(csv.DictReader(f)) == list(rows.values()):
                report = verify(puzzles, candidate)
        os.link(candidate, output)  # atomic publication; never overwrite a result
        return report


def run(puzzles, rows, output, manifest, *, checkpoint=None, resume=False, jobs=4, split="all", limit=None,
        version=SOLVER_VERSION, families=None, optimizer=None):
    routes = ("optimizer",) if optimizer else routes_for(version)
    if version == POSTPROCESS_VERSION and (families is None or set(rows) != set(families)):
        raise ValueError("V14 requires one family for each selected puzzle")
    optimization = optimizer.fingerprint() if optimizer else None
    meta = fingerprint(puzzles, split, manifest, version, families, optimization)
    with open_checkpoint(checkpoint, resume, meta, rows, version, routes) as (saved, commit):
        ordered = sorted(rows, key=lambda pid: -sum((pid, g) in saved for g in routes))
        tasks = [(pid, g) for pid in ordered for g in routes if (pid, g) not in saved]
        if limit is not None:
            tasks = tasks[:limit]
        failures = []
        if tasks:
            with ProcessPoolExecutor(max_workers=jobs) as pool:
                futures = {}
                for pid, group in tasks:
                    options = {"family": families[pid]} if version == POSTPROCESS_VERSION else {}
                    if optimizer:
                        fresh_version = version if optimizer.mode == "hybrid" else None
                        future = pool.submit(optimize_group, rows[pid], optimizer.seeds(pid),
                                             optimizer.config, fresh_version, options.get("family"))
                    else:
                        future = pool.submit(solve_group, group, rows[pid], version, **options)
                    futures[future] = (pid, group)
                for future in as_completed(futures):
                    pid, group = futures[future]
                    try:
                        result = future.result()
                        validate_group(rows[pid], result, group)
                    except Exception as exc:
                        failures.append((pid, group, repr(exc)))
                        print(f"FAIL {pid} {group}: {exc!r}", flush=True)
                        continue
                    commit(pid, group, result)
                    saved[pid, group] = result
                    print(pid, group, min(result["scores"].values(), default="no candidate"), flush=True)
        complete = [pid for pid in rows if all((pid, g) in saved for g in routes)]
        score = sum(min(len(p) for g in routes for p in saved[pid, g]["programs"].values()) for pid in complete)
        print(f"SUMMARY {len(complete)}/{len(rows)} puzzles · {score} instructions", flush=True)
        if failures:
            raise IncompleteGroups(f"{len(failures)} group(s) failed; no output exported")
        if len(complete) != len(rows):
            if checkpoint is None or limit is None:
                raise ValueError("refuse to export incomplete submission")
            return None
        if limit is not None:  # preserve frozen runner's bounded-run semantics
            return None
        report = export(puzzles, rows, saved, output, version, optimizer is not None)
        if optimizer:
            stats = [saved[pid, "optimizer"]["optimization"] for pid in rows]
            optional = ("accepted", "neutral", "uphill", "downhill", "proposed_nodes",
                        "linked", "eligible_cuts", "shorter_cones", "beam_rescued", "weave_rescued",
                        "cuts", "multi", "proposals", "wins", "native_timeouts", "native_failures",
                        "replay_failures", "reconnect_fallbacks", "reconnect_skipped")
            report["optimization"] = {**optimization,
                **{name: sum(item.get(name, 0) for item in stats)
                   for name in optional if any(name in item for item in stats)},
                **{name: sum(item[name] for item in stats)
                   for name in ("baseline", "fused", "pre_search", "compiled",
                                "invalid_graphs", "schedule_failures", "new_recipes", "new_helpers")},
                "fresh": sum(item["fresh"] for item in stats) if optimizer.mode == "hybrid" else None,
                "fusion_savings": sum(item["baseline"] - item["fused"] for item in stats),
                "fresh_savings": sum(item["fused"] - item["pre_search"] for item in stats),
                "search_savings": sum(item["pre_search"] for item in stats) - report["score"],
                "improved": sum(saved[pid,"optimizer"]["scores"]["winner"] <
                                saved[pid,"optimizer"]["optimization"]["pre_search"] for pid in rows)}
        return report
