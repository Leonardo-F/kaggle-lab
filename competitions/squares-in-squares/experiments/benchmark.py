"""Fixed stratified evaluations, family ablations and paired comparisons."""
import argparse
from dataclasses import replace
from hashlib import sha256
import json
from pathlib import Path
import sys
from time import perf_counter

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from algorithms.config import FAMILIES
from algorithms.geometry.layout import MIN_SIDE_GAIN
from algorithms.solver import (add_work_arguments, budget_from_args, construction_arguments,
                               protect_paths, publish_search, run_search, write_report)


def split(name):
    """Choose one development and one holdout size in each 10-count stratum."""
    if name == 'full':
        return tuple(range(1, 1001))
    if name not in ('dev100', 'holdout100'):
        raise ValueError(f'Unknown split {name!r}')
    index = int(name == 'holdout100')
    return tuple(sorted(range(start, start + 10),
                        key=lambda n: sha256(f'squares-strata-2026-12:{n}'.encode()).digest())[index]
                 for start in range(1, 1001, 10))


def compare(baseline, current):
    if not (baseline['complete'] and current['complete']):
        raise ValueError('Comparisons require two completed runs')
    for field in ('mode', 'sizes', 'horizon', 'seed', 'input_sha256'):
        if baseline['run'][field] != current['run'][field]:
            raise ValueError(f'Incompatible comparison {field}')
    before = {row['n']: row for row in baseline['details']}
    after = {row['n']: row for row in current['details']}
    if before.keys() != after.keys():
        raise ValueError('Comparison reports cover different puzzles')
    rows = [
        {'n': n, 'baseline_side': left['side'], 'side': after[n]['side'],
         'baseline_score': left['score'], 'score': after[n]['score'],
         'delta': after[n]['score'] - left['score']}
        for n, left in sorted(before.items())
    ]
    saved = dict(baseline['run']['budget'])
    budget = dict(current['run']['budget'])
    shared_limits = all(saved[key] == budget[key] for key in
                        ('band_trials', 'optimize_candidates', 'lp_steps', 'pressure_attempts', 'pool_size'))
    return {
        'shared_work_limits_match': shared_limits,
        'baseline_budget': saved, 'budget': budget,
        'improved': sum(row['baseline_side'] - row['side'] > MIN_SIDE_GAIN for row in rows),
        'worse': sum(row['side'] - row['baseline_side'] > MIN_SIDE_GAIN for row in rows),
        'score_delta': sum(row['delta'] for row in rows), 'details': rows,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--split', choices=('dev100', 'holdout100', 'full'), default='dev100')
    parser.add_argument('--omit-family', choices=FAMILIES, action='append', default=[])
    parser.add_argument('--compare-to', type=Path)
    add_work_arguments(parser)
    construction_arguments(parser)
    args = parser.parse_args()
    protect_paths(args.output, args.report, args.checkpoint, args.compare_to)
    options = budget_from_args(args)
    options = replace(options, families=tuple(name for name in options.families if name not in args.omit_family))
    sizes = split(args.split)
    baseline = json.loads(args.compare_to.read_text()) if args.compare_to else None
    start = perf_counter()
    run, winners, details = run_search('independent', sizes=sizes, max_n=1000, seed=args.seed, budget=options,
                                       checkpoint=args.checkpoint, stop_after=args.stop_after)
    report = publish_search('independent', sizes, run, winners, details, args.output, args.report,
                            export=args.stop_after is None)
    report.update(split=args.split, invocation_seconds=perf_counter() - start)
    if baseline is not None and report['complete']:
        report['comparison'] = compare(baseline, report)
    write_report(args.report, report)
    print(json.dumps({key: report[key] for key in ('split', 'complete', 'completed', 'score_local',
                                                  'invocation_seconds')}))


if __name__ == '__main__':
    main()
