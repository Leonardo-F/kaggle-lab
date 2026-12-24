"""Solve Santa puzzles independently with the current graph-search portfolio."""
import argparse
import csv
import json
import os
from pathlib import Path

# Match the frozen research runner's recommended single-threaded numerical libraries.
os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")
os.environ.setdefault("OMP_NUM_THREADS", "1")

from algorithms.answer_optimizer import SearchConfig
from algorithms.exchange import EXCHANGE, RESIDUE
from algorithms.optimizer_inputs import OptimizerPlan
from algorithms.reconnect import STRATEGY as RECONNECT
from algorithms.v17f import STRATEGY as V17_F
from algorithms.postprocess import FAMILIES
from algorithms.solver import POSTPROCESS_VERSION, SOLVER_VERSION, VERSIONS
from algorithms.native import build as native_build
from checkpoint import run, sha

DEFAULT_VERSION = SOLVER_VERSION
SPLITS = Path(__file__).resolve().parent / "algorithms" / "splits.json"


def read_families(path, rows):
    with path.open(newline="", encoding="utf-8") as stream:
        reader = csv.DictReader(stream)
        if not {"id", "family"} <= set(reader.fieldnames or []):
            raise ValueError("expected a puzzle family CSV with id and family columns")
        families = {}
        for entry in reader:
            identifier = entry["id"]
            if not identifier or identifier in families or entry["family"] not in FAMILIES:
                raise ValueError(f"invalid or duplicate family label for {identifier!r}")
            families[identifier] = entry["family"]
    if missing := rows.keys() - families.keys():
        raise ValueError(f"missing V14 family for {min(missing)}")
    return {identifier: families[identifier] for identifier in rows}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("puzzles", type=Path)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--version", default=DEFAULT_VERSION, choices=VERSIONS,
                        help=f"{DEFAULT_VERSION} is the default. v11 runs two baseline groups. "
                             "v13 runs the experimental R08 portfolio. "
                             "v14 refines fresh R08 programs with R09. v16 tests Bloom and value exchange.")
    parser.add_argument("--families", type=Path, help="V14 only: CSV with id and family columns")
    parser.add_argument("--mode", choices=("solve", "optimize", "hybrid"), default="solve",
                        help="solve independently, optimize imported programs, or combine the two")
    parser.add_argument("--baseline", type=Path, help="required id,program CSV for optimize and hybrid")
    parser.add_argument("--candidate", type=Path, action="append", default=[],
                        help="optional additional legal program CSV, repeatable")
    parser.add_argument("--strategy", choices=("r22", "rewrite", "joint", *RESIDUE, *EXCHANGE,
                                               RECONNECT, V17_F))
    parser.add_argument("--seed", type=int)
    parser.add_argument("--trials", type=int, help="exchange epochs, residue cuts or reconnect trials")
    parser.add_argument("--pair-budget", type=int,
                        help="exchange moves per epoch or residue beam width (capped at 128)")
    parser.add_argument("--jobs", type=int, default=4)
    parser.add_argument("--checkpoint", type=Path)
    parser.add_argument("--resume", action="store_true")
    parser.add_argument("--stop-after", type=int, help="maximum new candidate groups; do not export")
    parser.add_argument("--split", choices=("dev", "holdout", "all"), default="all")
    args = parser.parse_args()
    knobs = {name: getattr(args, name) for name in ("strategy", "seed", "trials", "pair_budget")
             if getattr(args, name) is not None}
    if args.mode == "solve" and (args.baseline or args.candidate or knobs):
        parser.error("optimizer inputs and budgets require --mode optimize or hybrid")
    if args.mode != "solve" and args.baseline is None:
        parser.error("--baseline is required for optimize and hybrid")
    if args.strategy == RECONNECT:
        if args.mode != "optimize":
            parser.error("reconnect-multi requires --mode optimize")
        if args.pair_budget is not None:
            parser.error("reconnect-multi has a fixed width; --pair-budget does not apply")
    if args.strategy == V17_F:
        if args.mode != "optimize":
            parser.error("v17-f requires --mode optimize")
        if any(name != "strategy" for name in knobs):
            parser.error("v17-f has a frozen schedule; seed/trials/pair-budget do not apply")
    if args.mode == "optimize" and args.version != DEFAULT_VERSION:
        parser.error("--version selects the independent or hybrid solver only")
    seed_paths = [args.baseline, *args.candidate] if args.baseline else []
    if args.checkpoint is not None and args.checkpoint.resolve() in {path.resolve() for path in seed_paths}:
        parser.error("checkpoint and optimizer inputs must be different files")
    if (args.version == POSTPROCESS_VERSION) != (args.families is not None):
        parser.error("--families is required with --version v14 and only applies to V14")
    if args.families is not None and args.checkpoint is not None and args.families.resolve() == args.checkpoint.resolve():
        parser.error("checkpoint and family input must be different files")
    if args.jobs < 1 or (args.stop_after is not None and args.stop_after < 0):
        parser.error("jobs must be positive and stop-after nonnegative")
    if (args.resume or args.stop_after is not None) and args.checkpoint is None:
        parser.error("--resume and --stop-after require --checkpoint")
    if args.output.exists():
        parser.error(f"output already exists: {args.output}")
    if args.checkpoint is not None and args.checkpoint.exists() != args.resume:
        parser.error("use --resume with an existing checkpoint only")
    if args.checkpoint is not None and args.checkpoint.resolve() in (args.puzzles.resolve(), args.output.resolve()):
        parser.error("checkpoint, puzzle input and output must be different files")
    try:
        with args.puzzles.open(newline="", encoding="utf-8") as f:
            reader = csv.DictReader(f)
            if not {"id", "starting_values", "targets", "value_limit", "registers"} <= set(reader.fieldnames or []):
                raise ValueError("expected an official puzzle CSV")
            raw = list(reader)
        rows = {row["id"]: row for row in raw}
        if not raw or len(raw) != len(rows):
            raise ValueError("expected nonempty input with unique puzzle IDs")
        full_rows = rows
        if args.split != "all":
            splits = json.loads(SPLITS.read_text())
            if sha(args.puzzles) != splits["sha256"]:
                raise ValueError("dev/holdout require the exact official puzzle CSV")
            rows = {pid: rows[pid] for pid in splits[args.split]}
        families = read_families(args.families, rows) if args.families is not None else None
        optimizer = (OptimizerPlan.load(args.mode, SearchConfig(**knobs), seed_paths, full_rows, rows)
                     if seed_paths else None)
        needs_native = args.mode != "optimize" or args.strategy in {*EXCHANGE, *RESIDUE, RECONNECT, V17_F}
        manifest = native_build.ensure_built() if needs_native else None
        report = run(args.puzzles, rows, args.output, manifest, checkpoint=args.checkpoint,
                     resume=args.resume, jobs=args.jobs, split=args.split, limit=args.stop_after,
                     version=args.version, families=families, optimizer=optimizer)
        if report is not None:
            print(json.dumps(report, indent=2))
    except (ValueError, OSError, RuntimeError) as exc:
        parser.exit(2, f"error: {exc}\n")


if __name__ == "__main__":
    main()
