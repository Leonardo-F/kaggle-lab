"""V5 gate: validate the three default-budget receipts and recompute the score.

Usage::

    python -m v5.gate

With no arguments it reads the recorded v1 receipts.  Pass ``--invsqrt``,
``--dqi`` and ``--dfthcsos`` to check a new candidate triple.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from v5.common.cost import overall_score
from v5.spec import DEFAULT_SHOTS, V4_BEST_OVERALL, V37_OVERALL


ROOT = Path(__file__).resolve().parent
DEFAULT_RECEIPTS = {
    'invsqrt': ROOT / 'invsqrt' / 'results' / 'invsqrt_v4_64shot.json',
    'dqi': ROOT / 'dqi' / 'results' / 'full_old_verify102400.json',
    'dfthcsos': ROOT / 'dfthcsos' / 'results' / 'baseline_loader_j3_64shot.json',
}


def evaluate(paths: dict[str, Path]) -> dict:
    costs: dict[str, float] = {}
    tasks: dict[str, dict] = {}
    failures: list[str] = []
    for task in ('invsqrt', 'dqi', 'dfthcsos'):
        path = Path(paths[task])
        if not path.is_file():
            failures.append(f'{task}: missing receipt {path}')
            continue
        receipt = json.loads(path.read_text(encoding='utf-8'))
        status = receipt.get('status')
        shots = receipt.get('verified_shots')
        cost = receipt.get('score')
        if status != 'PASS':
            failures.append(f'{task}: status {status!r}')
        expected = DEFAULT_SHOTS[task]
        if shots != expected:
            failures.append(f'{task}: verified_shots {shots} != default {expected}')
        if not isinstance(cost, (int, float)) or cost <= 0:
            failures.append(f'{task}: invalid score {cost!r}')
            continue
        costs[task] = float(cost)
        tasks[task] = {
            'score': float(cost), 'verified_shots': shots,
            'receipt': str(path), 'status': status,
        }
    result = {
        'schema': 1, 'tasks': tasks, 'failures': failures,
        'overall_score': None,
        'above_v37': None, 'above_v4_best': None, 'gate_passed': False,
    }
    if not failures and len(costs) == 3:
        value = overall_score(costs)
        result['overall_score'] = value
        result['above_v37'] = value > V37_OVERALL
        result['above_v4_best'] = value > V4_BEST_OVERALL
        result['gate_passed'] = value > V4_BEST_OVERALL
    return result


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--invsqrt', type=Path)
    parser.add_argument('--dqi', type=Path)
    parser.add_argument('--dfthcsos', type=Path)
    parser.add_argument('--output', type=Path)
    args = parser.parse_args()
    paths = {
        'invsqrt': args.invsqrt or DEFAULT_RECEIPTS['invsqrt'],
        'dqi': args.dqi or DEFAULT_RECEIPTS['dqi'],
        'dfthcsos': args.dfthcsos or DEFAULT_RECEIPTS['dfthcsos'],
    }
    report = evaluate(paths)
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(json.dumps(report, indent=2) + '\n', encoding='utf-8')
    print(json.dumps(report, indent=2))
    return 0 if report['gate_passed'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
