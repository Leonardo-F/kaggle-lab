"""Aggregate the local-search run reports into ``candidates/local/report.json``.

Reads every ``report*.json`` under ``candidates/local`` (SLP benchmark, LNS
campaigns, recovery runs) and every candidate ``.npy`` saved under that
directory, re-measures the saved layouts, and writes one combined report:

  * per-run configuration / seeds / elapsed time / summary;
  * ``best_by_n``: round-1 baseline side, best saved side, gain, source path,
    and whether the saved array re-certifies with ``core.certify_arrays``;
  * totals: L gain, score gain ``(L_base - L) / sqrt(n)``, count > 1e-5.

The default baseline is the round-1 merged CSV
(``research/frontier/round1/merged_round1.csv``); the original baseline is
kept as a reference column so both views are available.

Usage (from the competition directory):
    OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 ../../.venv/bin/python \
        -m research.frontier.campaign_local_report --certify
"""
from __future__ import annotations

import argparse
import json
import math
import time
from pathlib import Path

import numpy as np

from . import core

OLD_BASELINE = core.COMPETITION / 'submissions' / 'rectangular_core-score-22.793335259.csv'
ROUND1 = core.COMPETITION / 'research' / 'frontier' / 'round1' / 'merged_round1.csv'
LOCAL = core.COMPETITION / 'research' / 'frontier' / 'candidates' / 'local'


def _report_files(root):
    out = []
    for p in sorted(Path(root).rglob('report*.json')):
        if p.name == 'report.json':
            continue
        try:
            d = json.loads(p.read_text())
        except Exception:
            continue
        if isinstance(d, dict):
            out.append((p, d))
    return out


def _load(path):
    try:
        return core.load_submission(path)
    except Exception:
        return None


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument('--baseline', default=str(ROUND1))
    ap.add_argument('--old-baseline', default=str(OLD_BASELINE))
    ap.add_argument('--local', type=Path, default=LOCAL)
    ap.add_argument('--out', type=Path, default=None)
    ap.add_argument('--certify', action='store_true',
                    help='re-certify every best saved candidate (slow but safe)')
    args = ap.parse_args(argv)
    base = _load(args.baseline)
    old = _load(args.old_baseline)
    if base is None:
        base = old
    Lbase = {n: float(core.side(*a.T)) for n, a in base.items()}
    Lold = {n: float(core.side(*a.T)) for n, a in old.items()} if old is not None else {}

    runs = []
    for p, d in _report_files(args.local):
        runs.append(dict(report=str(p), kind=d.get('kind'),
                         config=d.get('config'), elapsed=d.get('elapsed'),
                         summary=d.get('summary')))

    cands = {}
    for p in sorted(Path(args.local).rglob('*.npy')):
        try:
            a = np.load(p, allow_pickle=False)
        except Exception:
            continue
        if a.ndim != 2 or a.shape[1] != 3 or not (1 <= a.shape[0] <= 1000):
            continue
        n = int(a.shape[0])
        if n not in Lbase or not np.isfinite(a).all():
            continue
        L = float(core.side(*a.T))
        cands.setdefault(n, []).append((L, str(p), a))

    best = {}
    t0 = time.time()
    for n in sorted(cands):
        L, p, a = min(cands[n], key=lambda z: z[0])
        rec = dict(n=n, L_baseline=Lbase[n], L=L,
                   gain=Lbase[n] - L,
                   score_gain=(Lbase[n] - L) / math.sqrt(n),
                   path=p, n_candidates=len(cands[n]))
        if n in Lold:
            rec['L_old_baseline'] = Lold[n]
            rec['gain_vs_old'] = Lold[n] - L
            rec['score_gain_vs_old'] = (Lold[n] - L) / math.sqrt(n)
        if L >= Lbase[n] - 1e-12:
            rec['improves_baseline'] = False
        else:
            rec['improves_baseline'] = True
        if args.certify:
            t1 = time.time()
            ok, cL, why = core.certify_arrays(a[:, 0], a[:, 1], a[:, 2])
            rec.update(certified=bool(ok), L_certified=float(cL) if ok else None,
                       certify_reason=why, cert_time=time.time() - t1)
            if ok:
                rec['certified_gain'] = Lbase[n] - float(cL)
                rec['certified_score_gain'] = (Lbase[n] - float(cL)) / math.sqrt(n)
        best[str(n)] = rec

    improved = {k: v for k, v in best.items() if v.get('improves_baseline', v['gain'] > 1e-12)}
    summ = dict(
        n_improved=len(improved),
        n_gt_1e5=sum(1 for r in improved.values() if r['gain'] > 1e-5),
        total_L_gain=sum(r['gain'] for r in improved.values()),
        total_score_gain=sum(r['score_gain'] for r in improved.values()),
        max_gain=max((r['gain'] for r in improved.values()), default=0.0),
        baseline_score=sum(Lbase[n] / math.sqrt(n) - 1 for n in Lbase),
    )
    summ['projected_score'] = summ['baseline_score'] - summ['total_score_gain']
    summary = dict(round1=summ)
    if Lold:
        improved_old = {k: v for k, v in best.items() if v['gain_vs_old'] > 1e-12}
        so = dict(
            n_improved=len(improved_old),
            n_gt_1e5=sum(1 for r in improved_old.values() if r['gain_vs_old'] > 1e-5),
            total_L_gain=sum(r['gain_vs_old'] for r in improved_old.values()),
            total_score_gain=sum(r['score_gain_vs_old'] for r in improved_old.values()),
            old_score=sum(Lold[n] / math.sqrt(n) - 1 for n in Lold),
        )
        so['projected_score'] = so['old_score'] - so['total_score_gain']
        summary['old_baseline'] = so

    out = dict(generated_local_time=time.strftime('%Y-%m-%d %H:%M:%S'),
               baseline=args.baseline, old_baseline=args.old_baseline,
               local=str(args.local), runs=runs,
               summary=summary, best_by_n=best)
    rp = args.out if args.out else Path(args.local) / 'report.json'
    rp.write_text(json.dumps(out, indent=1))
    print(json.dumps(summary, indent=1), '->', rp,
          'elapsed', round(time.time() - t0, 1))
    return out


if __name__ == '__main__':
    main()
