"""Explicit verified seed inputs for the optimizer and hybrid command modes."""

import csv
from dataclasses import asdict, dataclass
from hashlib import sha256
from io import StringIO
import json

from .answer_optimizer import SearchConfig, search_answers
from .common import replay
from .solver import solve


def read_seed(path, puzzles):
    """Validate one source and hash the exact bytes read by the optimizer."""
    raw = path.read_bytes()
    reader = csv.DictReader(StringIO(raw.decode("utf-8"), newline=""))
    if reader.fieldnames != ["id", "program"]:
        raise ValueError(f"{path}: expected id,program header")
    programs = {}
    for entry in reader:
        identifier, cell = entry["id"], entry["program"]
        if identifier not in puzzles or identifier in programs:
            raise ValueError(f"{path}: unknown or duplicate seed ID {identifier!r}")
        if not isinstance(cell, str) or None in entry or len(cell.encode("utf-8")) > 131072:
            raise ValueError(f"{path}: malformed or oversized seed for {identifier}")
        program = json.loads(cell)
        if type(program) is not list or any(type(step) is not list for step in program):
            raise ValueError(f"{path}: expected instruction arrays for {identifier}")
        replay(puzzles[identifier],program)
        programs[identifier] = program
    if not programs:
        raise ValueError(f"{path}: empty input programs")
    return programs, sha256(raw).hexdigest()


@dataclass(frozen=True)
class OptimizerPlan:
    mode: str
    config: SearchConfig
    sources: tuple
    digests: tuple

    @classmethod
    def load(cls, mode, config, paths, rows, selected):
        loaded = tuple(read_seed(path, rows) for path in paths)
        sources, digests = zip(*loaded, strict=True)
        if missing := selected.keys() - sources[0].keys():
            raise ValueError(f"baseline missing selected puzzle {min(missing)}")
        return cls(mode,config,sources,digests)

    def fingerprint(self):
        return {"mode":self.mode,"config":asdict(self.config),
                "baseline_sha256":self.digests[0],"candidate_sha256":self.digests[1:]}

    def seeds(self, identifier):
        return [source[identifier] for source in self.sources if identifier in source]


def optimize_group(row, seeds, config, version=None, family=None):
    """Keep source-choice and actual search gains separate in the checkpoint."""
    seed_winner = min(range(len(seeds)), key=lambda i: len(seeds[i]))
    uploaded_best = len(seeds[seed_winner])
    seed_origin = "baseline" if seed_winner == 0 else "imported_candidate"
    fresh_score = None
    if version is not None:
        _, fresh, _ = solve(row,version=version,family=family)
        fresh_score = len(fresh)
        seeds = [*seeds,fresh]
    program, stats = search_answers(row,seeds,config)
    if stats["origin"] == "input":
        stats["origin"] = "fresh" if fresh_score is not None and fresh_score < uploaded_best else seed_origin
    result = len(program)
    pre_search = min(uploaded_best,fresh_score) if fresh_score is not None else uploaded_best
    if result > pre_search:
        raise ValueError("optimization regressed against a legal input")
    return {"id":row["id"],"programs":{"winner":program},"scores":{"winner":result},
            "optimization":{**stats,"baseline":len(seeds[0]),"fused":uploaded_best,"fresh":fresh_score}}
