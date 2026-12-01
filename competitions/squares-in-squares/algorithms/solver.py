"""Independent generation, official replay, and refinement of self-generated layouts."""
from dataclasses import replace
import argparse
import hashlib
import json
from pathlib import Path
from tempfile import NamedTemporaryFile, TemporaryDirectory

from algorithms.config import Budget, FAMILIES, OPTIMIZERS
from algorithms.constructive.generate import generate
from algorithms.continuous.refine import make_optimizers, refine_candidates
from algorithms.geometry.layout import MIN_SIDE_GAIN, Tile, extent, layout_score
from algorithms.portfolio.candidate import Candidate
from algorithms.portfolio.checkpoint import checkpoint_file, fingerprint
from algorithms.validation.csv_io import read_layouts, write_layouts
from algorithms.validation.official import certify_csv

ROOT = Path(__file__).resolve().parents[1]


def solve(n, seed=42, budget=None):
    """Return the best feasible layout with provenance for a single n."""
    return _solve_sizes((n,), n, seed, budget or Budget())[n]


def solve_all(max_n=1000, seed=42, budget=None):
    """Return a consecutive independently generated portfolio."""
    return _solve_sizes(range(1, max_n + 1), max_n, seed, budget or Budget())


def _solve_sizes(sizes, max_n, seed, budget):
    _, winners, _ = run_search('independent', sizes=sizes, max_n=max_n, seed=seed, budget=budget)
    return winners


def run_search(mode, *, sizes, max_n, seed, budget, checkpoint=None, input_path=None, stop_after=None):
    """Resume a reproducible search and return its in-memory or on-disk results."""
    if mode not in ('independent', 'refine') or (mode == 'refine') != (input_path is not None):
        raise ValueError('Only refine accepts a layout input')
    sizes = tuple(sorted(set(sizes)))
    if not sizes or not 1 <= sizes[0] <= sizes[-1] <= max_n <= 1000:
        raise ValueError('Choose puzzle sizes in 1..1000')
    if stop_after is not None and (checkpoint is None or stop_after < 1):
        raise ValueError('--stop-after requires a positive count and a checkpoint')

    input_sha256 = hashlib.sha256(input_path.read_bytes()).hexdigest() if input_path else None
    manifest = fingerprint(mode, sizes, max_n, seed, budget, input_sha256)
    with TemporaryDirectory(prefix='squares-') as temporary, checkpoint_file(
        checkpoint or Path(temporary) / 'run.sqlite', manifest,
    ) as state:
        directory = Path(temporary)
        finished = state.finished()
        missing = [n for n in sizes if n not in finished]
        if missing:
            if input_path is None:
                pool = generate(max_n, seed, budget, directory, state)
            else:
                # Bind the receipt to the exact certified bytes even if the source
                # file changes while the run is underway.
                snapshot = directory / 'input.csv'
                snapshot.write_bytes(input_path.read_bytes())
                if hashlib.sha256(snapshot.read_bytes()).hexdigest() != input_sha256:
                    raise ValueError('Refine input changed while starting the run')
                if state.get_meta('input-certified') != input_sha256:
                    receipt = certify_csv(snapshot, workers=4)
                    if not receipt['valid']:
                        raise ValueError('Refine input failed official v20 certification')
                    state.put_meta('input-certified', input_sha256)
                seeds = read_layouts(snapshot)
                if set(sizes) - seeds.keys():
                    raise ValueError('Refine input does not cover requested puzzle sizes')
            optimizers = make_optimizers(budget, directory)
            for n in missing[:stop_after]:
                if input_path is None:
                    candidates = pool.feasible(n)
                    initial_side = extent(candidates[0].tiles)
                else:
                    initial_side = extent(seeds[n])
                    candidates = [Candidate(seeds[n], 'refine-input', n, {'csv_sha256': input_sha256}, initial_side)]
                candidates, attempts = refine_candidates(n, candidates, budget.optimize_candidates, optimizers, seed)
                state.put_puzzle(n, candidates, {
                    'n': n, 'side_before_optimization': initial_side, 'optimization': attempts,
                    'retained': [{'method': c.method, 'side': c.side, 'source_n': c.source_n,
                                  'parameters': c.parameters} for c in candidates],
                })

        winners, details = {}, []
        for n, record in state.results():
            saved = record['candidates'][0]
            candidate = Candidate(**{**saved, 'tiles': [Tile(*pose) for pose in saved['tiles']]})
            winners[n] = candidate
            details.append({**record['details'], 'side': candidate.side, 'method': candidate.method,
                            'score': layout_score(n, candidate.side)})
    return manifest, winners, details


def replay(input_path=None, *, complete=False, workers=4):
    """Evaluate archived decimals through both official v20 routes."""
    archive = input_path is None
    expected = None
    if archive:
        submissions = ROOT / 'submissions'
        latest = json.loads((submissions / 'latest.json').read_text())
        input_path = submissions / latest['csv']
        expected = json.loads((submissions / latest['report']).read_text())
    report = certify_csv(input_path, complete=complete or archive, workers=workers)
    if archive:
        matches = (report['csv_sha256'] == expected['csv_sha256']
                   and all(round(report[key], 9) == round(expected[key], 9)
                           for key in ('score_literal', 'score_transport')))
        report['valid'] = report['valid'] and matches
        report['archive_matches'] = matches
    return {'mode': 'replay', **report}


def protect_paths(*paths):
    outputs = [path.resolve() for path in paths if path is not None]
    protected = {(ROOT / 'vendor/metric_v20.py').resolve()}
    archive = ROOT / 'submissions'
    if archive.is_dir():
        protected.update(path.resolve() for path in archive.iterdir() if path.is_file())
    if len(set(outputs)) != len(outputs) or protected.intersection(outputs):
        raise ValueError('Output, report and checkpoint must be distinct and outside the tracked archive files')


def atomic_write(path, write):
    path.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile(dir=path.parent, prefix=path.name + '.', delete=False) as stream:
        temporary = Path(stream.name)
    try:
        write(temporary)
        temporary.replace(path)
    finally:
        temporary.unlink(missing_ok=True)


def write_report(path, report):
    atomic_write(path, lambda tmp: tmp.write_text(json.dumps(report, indent=2, allow_nan=False) + '\n',
                                                  encoding='utf-8'))


def publish_search(mode, requested, manifest, winners, details, output, report_path, *, export=True):
    requested = set(requested)
    complete = set(winners) == requested
    output_sha256 = None
    if complete and export:
        atomic_write(output, lambda tmp: write_layouts(tmp, ((n, c.tiles) for n, c in winners.items())))
        output_sha256 = hashlib.sha256(output.read_bytes()).hexdigest()
    report = {
        'mode': mode, 'complete': complete, 'requested': len(requested),
        'completed': len(winners), 'csv_sha256': output_sha256, 'run': manifest,
        'score_local': sum(row['score'] for row in details),
        'improved_by_optimization': sum(row['side_before_optimization'] - row['side'] > MIN_SIDE_GAIN
                                        for row in details),
        'details': details,
    }
    write_report(report_path, report)
    return report


def add_work_arguments(parser):
    parser.add_argument('--seed', type=int, default=42)
    parser.add_argument('--checkpoint', type=Path)
    parser.add_argument('--stop-after', type=int, help='Save at most this many new puzzles without exporting')
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--report', type=Path, required=True)
    parser.add_argument('--pool-size', type=int, default=Budget.pool_size)
    parser.add_argument('--optimizer', choices=OPTIMIZERS, action='append')
    parser.add_argument('--optimize-candidates', type=int, default=Budget.optimize_candidates)
    parser.add_argument('--lp-steps', type=int, default=Budget.lp_steps)
    parser.add_argument('--pressure-attempts', type=int, default=Budget.pressure_attempts)


def construction_arguments(parser):
    parser.add_argument('--family', choices=FAMILIES, action='append')
    parser.add_argument('--band-trials', type=int, default=Budget.band_trials)
    parser.add_argument('--max-drop', type=int, default=Budget.max_drop)
    parser.add_argument('--no-borders', action='store_true')
    parser.add_argument('--crop', action='store_true')


def budget_from_args(args):
    options = Budget(pool_size=args.pool_size, optimizers=tuple(dict.fromkeys(args.optimizer or [])),
                     optimize_candidates=args.optimize_candidates, lp_steps=args.lp_steps,
                     pressure_attempts=args.pressure_attempts)
    if hasattr(args, 'family'):
        return replace(options, families=tuple(dict.fromkeys(args.family or FAMILIES)), band_trials=args.band_trials,
                       max_drop=args.max_drop, borders=not args.no_borders, crop=args.crop)
    return replace(options, families=(), band_trials=0, max_drop=0, borders=False,
                   optimizers=options.optimizers or ('contact',))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='mode', required=True)
    independent = sub.add_parser('independent')
    add_work_arguments(independent)
    construction_arguments(independent)
    target = independent.add_mutually_exclusive_group()
    target.add_argument('--n', type=int)
    target.add_argument('--max-n', type=int)
    refine = sub.add_parser('refine')
    add_work_arguments(refine)
    refine.add_argument('--input', type=Path, required=True, help='Self-generated CSV only')
    refine.add_argument('--sizes', type=int, nargs='+')
    replay_parser = sub.add_parser('replay')
    replay_parser.add_argument('--input', type=Path)
    replay_parser.add_argument('--complete', action='store_true')
    replay_parser.add_argument('--workers', type=int, default=4)
    replay_parser.add_argument('--report', type=Path, required=True)
    args = parser.parse_args()

    if args.mode == 'replay':
        protect_paths(args.report)
        if args.input and args.input.resolve() == args.report.resolve():
            parser.error('--input must differ from --report')
        write_report(args.report, {'mode': 'replay', 'valid': False, 'status': 'running'})
        try:
            report = replay(args.input, complete=args.complete, workers=args.workers)
        except (OSError, RuntimeError, ValueError) as error:
            report = {'mode': 'replay', 'valid': False, 'error': str(error)}
        write_report(args.report, report)
    else:
        protect_paths(args.output, args.report, args.checkpoint)
        if args.mode == 'independent':
            max_n = args.n if args.n is not None else (1000 if args.max_n is None else args.max_n)
            sizes = [args.n] if args.n is not None else range(1, max_n + 1)
            input_path = None
        else:
            input_path = args.input
            if input_path.resolve() in {p.resolve() for p in (args.output, args.report, args.checkpoint) if p}:
                parser.error('Refine input must differ from all output paths')
            sizes = args.sizes or sorted(read_layouts(input_path))
            max_n = max(sizes)
        manifest, winners, details = run_search(args.mode, sizes=sizes, max_n=max_n, seed=args.seed,
                                                 budget=budget_from_args(args), checkpoint=args.checkpoint,
                                                 input_path=input_path, stop_after=args.stop_after)
        report = publish_search(args.mode, sizes, manifest, winners, details, args.output, args.report,
                                export=args.stop_after is None)
    print(json.dumps({k: v for k, v in report.items() if k not in ('details', 'run')}))
    return 1 if args.mode == 'replay' and not report['valid'] else 0


if __name__ == '__main__':
    raise SystemExit(main())
