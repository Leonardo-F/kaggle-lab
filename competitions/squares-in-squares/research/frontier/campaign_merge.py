"""Merge archived candidate layouts into a certified submission CSV.

- Candidate ``.npy`` files (shape ``(n, 3)``) are discovered anywhere under the
  ``candidates`` directories given on the command line.
- A candidate is accepted only if (a) its side improves the certified baseline
  and (b) the unchanged official v20 metric accepts its exact ``repr(float)``
  decimal text.
- Rows for puzzles that do not change are copied byte-for-byte from the
  baseline CSV, so the previous certification margins survive.
- The written file is then certified in full by the repository's official
  v20 gate (``scripts`` in ``docs`` / README give the exact command).
"""
from __future__ import annotations

import argparse
import csv
import json
import math
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np

from . import core

BASE_CSV = core.COMPETITION / 'submissions' / 'rectangular_core-score-22.793335259.csv'
BASE_CERT = core.COMPETITION / 'submissions' / 'rectangular_core-score-22.793335259-certification.json'


def load_baseline_rows(path=BASE_CSV):
    """Return (header, {n: [raw row strings]}, {n: L})."""
    with Path(path).open(newline='', encoding='utf-8') as fh:
        r = csv.reader(fh)
        header = next(r)
        groups = {}
        for row in r:
            groups.setdefault(int(row[1]), []).append(row)
    cert = json.loads(Path(BASE_CERT).read_text())
    L = {}
    for d in cert['details']:
        lit = d['literal']
        if lit.get('reason') == 'ok' and lit.get('L') is not None:
            L[d['n']] = float(lit['L'])
    return header, groups, L


def discover_candidates(roots):
    out = {}
    for root in roots:
        for p in sorted(Path(root).rglob('*.npy')):
            try:
                a = np.load(p, allow_pickle=False)
            except Exception:
                continue
            if a.ndim != 2 or a.shape[1] != 3 or not 1 <= a.shape[0] <= 1000:
                continue
            n = int(a.shape[0])
            if np.isfinite(a).all():
                out.setdefault(n, []).append((core.side(*a.T), str(p), a))
    return out


def _pick(task):
    n, L0, items = task
    for L, p, a in items:
        ok, cL, why = core.certify_arrays(*a.T)
        if ok and cL < L0 - 1e-9:
            return n, cL, p
    return None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--baseline', type=Path, default=BASE_CSV)
    ap.add_argument('--candidates', nargs='*', default=['research/frontier/work/candidates'])
    ap.add_argument('--output', type=Path, required=True)
    ap.add_argument('--report', type=Path, default=None)
    ap.add_argument('--dry', action='store_true')
    ap.add_argument('--workers', type=int, default=8)
    args = ap.parse_args()

    header, groups, baseL = load_baseline_rows(args.baseline)
    cands = discover_candidates([Path(p) for p in args.candidates])
    tasks = []
    for n in sorted(cands):
        if n not in baseL:
            continue
        items = [(L, p, a) for L, p, a in sorted(cands[n], key=lambda t: t[0])
                 if L < baseL[n] - 1e-9]
        if items:
            tasks.append((n, baseL[n], items))

    chosen = {}
    report = []
    if args.workers > 1:
        with ProcessPoolExecutor(max_workers=args.workers) as ex:
            results = list(ex.map(_pick, tasks, chunksize=1))
    else:
        results = [_pick(t) for t in tasks]
    for res in results:
        if res is None:
            continue
        n, cL, path = res
        a = np.load(path)
        chosen[n] = (cL, path, a)
        report.append(dict(n=n, L0=baseL[n], L=cL, gain=(baseL[n] - cL) / math.sqrt(n), path=path))
    report.sort(key=lambda r: r['n'])
    total_gain = sum(r['gain'] for r in report)
    print(f'chosen {len(chosen)} improvements, gain {total_gain:.9f}')
    for r in report[:50]:
        print(f"  n={r['n']:4d} {r['L0']:.9f} -> {r['L']:.9f} gain {r['gain']:.2e} [{Path(r['path']).name}]")
    rep = dict(n_improved=len(chosen), gain=total_gain, records=report)
    if args.report:
        args.report.write_text(json.dumps(rep, indent=1))
    if args.dry:
        return

    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open('w', newline='', encoding='utf-8') as fh:
        w = csv.writer(fh)
        w.writerow(header)
        rid = 0
        for n in range(1, 1001):
            if n in chosen:
                a = chosen[n][2]
                for i in range(n):
                    w.writerow((rid, n, i, repr(float(a[i, 0])), repr(float(a[i, 1])), repr(float(a[i, 2]))))
                    rid += 1
            else:
                rows = groups[n]
                for row in rows:
                    row = list(row)
                    row[0] = str(rid)
                    w.writerow(row)
                    rid += 1
    print('wrote', args.output)


if __name__ == '__main__':
    main()
