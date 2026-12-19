"""Collect S1 arm records into the protocol comparison table.

Reads ``research/s1/work/*_n*.json`` records written by the arm runners and
writes ``research/s1/results/summary.json`` plus a plain-text table.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from . import common


def _get(rec, *names, default=None):
    for name in names:
        if name in rec and rec[name] is not None:
            return rec[name]
    return default


def normalize(arm, n, rec):
    """Accept the slightly different record shapes written by each arm."""
    out = dict(arm=arm, n=int(n))
    out['donor_sha256'] = _get(rec, 'donor_sha256', 'donor_hash', default='')
    out['donor_hash'] = _get(rec, 'donor_hash', 'donor_array_hash', default='')
    out['L0'] = _get(rec, 'L0', 'L_start', 'L_donor')
    out['L_raw'] = _get(rec, 'L_raw', 'L_best_raw', 'Lbest')
    out['L_polished'] = _get(rec, 'L_polished', 'L_final')
    out['L_certified'] = _get(rec, 'L_certified', 'L_cert')
    out['certified'] = _get(rec, 'certified', default=False)
    out['improved_certified'] = _get(rec, 'improved_certified', default=False)
    out['certify_reason'] = _get(rec, 'certify_reason')
    out['raw_hash'] = _get(rec, 'raw_hash', 'initial_hash', 'raw_array_hash')
    out['final_hash'] = _get(rec, 'final_hash')
    out['elapsed_s'] = _get(rec, 'elapsed_s', 'elapsed', 'total_elapsed_s')
    out['search_budget_s'] = _get(rec, 'budget_s', 'budget')
    out['gain'] = _get(rec, 'gain')
    out['score_gain'] = _get(rec, 'score_gain')
    out['record'] = rec
    return out


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument('--work', type=Path, default=common.WORK_DIR)
    ap.add_argument('--out', type=Path, default=common.S1_DIR / 'results' / 'summary.json')
    args = ap.parse_args(argv)

    rows = []
    for path in sorted(args.work.glob('*_n*.json')):
        name = path.stem
        # pattern: <arm>_n<digits>
        if '_n' not in name:
            continue
        arm, nstr = name.split('_n', 1)
        if not nstr.isdigit():
            continue
        rec = json.loads(path.read_text())
        rows.append(normalize(arm, int(nstr), rec))
    rows.sort(key=lambda r: (r['n'], r['arm']))
    payload = dict(protocol='research/s1/PROTOCOL.md', rows=rows)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(payload, indent=1, ensure_ascii=False) + '\n')

    print(f"{'n':>4} {'arm':<18} {'L0':>10} {'L_raw':>12} {'L_pol':>12} "
          f"{'L_cert':>12} {'cert':>5} {'improved':>8} {'gain':>10} {'score_gain':>11}")
    for r in rows:
        def f(v, fmt='.9f'):
            return format(v, fmt) if isinstance(v, (int, float)) else '-'
        print(f"{r['n']:>4} {r['arm']:<18} {f(r['L0'])} {f(r['L_raw']):>12} "
              f"{f(r['L_polished']):>12} {f(r['L_certified']):>12} "
              f"{str(r['certified']):>5} {str(r['improved_certified']):>8} "
              f"{f(r['gain'], '.3e'):>10} {f(r['score_gain'], '.3e'):>11}")
    return rows


if __name__ == '__main__':
    main()
