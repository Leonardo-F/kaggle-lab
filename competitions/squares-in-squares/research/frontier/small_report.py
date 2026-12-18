"""Assemble the report for a small-n LNS campaign (task-5 / task-6).

Generic over the candidate directory and baseline CSV::

    ../../.venv/bin/python -m research.frontier.small_report \
        --out research/frontier/candidates/small2 \
        --baseline research/frontier/round2/merged_round2.csv \
        --task task-6

It reads ``report_lns_*.json`` (LNS sweeps), re-certifies every saved npy with
``core.certify_arrays``, computes the best per-n improvement against the given
baseline and the remaining target gap.
"""
from __future__ import annotations

import argparse
import json
import math
from pathlib import Path

import numpy as np

from . import core

FRONTIER = Path(__file__).resolve().parent
TARGETS_JSON = FRONTIER / 'reference' / 'small_targets_2026-12-19.json'
DEFAULT_OUT = FRONTIER / 'candidates' / 'small'
DEFAULT_BASE = FRONTIER / 'round1' / 'merged_round1.csv'


def _load(p, default=None):
    try:
        return json.loads(Path(p).read_text())
    except Exception:
        return default


def build(out_dir, baseline_csv, task='task-5'):
    CAND = Path(out_dir).resolve()
    BASE_CSV = Path(baseline_csv).resolve()
    base = core.load_submission(BASE_CSV)
    targets = json.loads(TARGETS_JSON.read_text())
    tgt = {int(n): float(L) for n, L in targets}
    bl = {n: core.side(*a.T) for n, a in base.items()}
    score = sum(bl[n] / math.sqrt(n) - 1.0 for n in bl)

    lns_reports = []
    for p in sorted(CAND.glob('report_lns_*.json')):
        r = _load(p, None)
        if isinstance(r, dict) and 'saved' in r:
            r['_file'] = p.name
            lns_reports.append(r)

    best = {}
    cert_log = []
    for r in lns_reports:
        for s in r.get('saved', []):
            p = s.get('path')
            if not p or not Path(p).exists():
                continue
            arr = np.load(p)
            ok, Lc, why = core.certify_arrays(arr[:, 0], arr[:, 1], arr[:, 2])
            cert_log.append(dict(n=int(s['n']), path=p, ok=bool(ok),
                                 L=float(Lc), why=why, source=r.get('_file')))
            if ok and Lc < bl[int(s['n'])] - 1e-10:
                prev = best.get(int(s['n']))
                if prev is None or Lc < prev[0]:
                    best[int(s['n'])] = (float(Lc), p, r.get('_file'),
                                         int(s.get('seed', 0)))

    improvements = []
    for n, (Lc, p, src, seed) in sorted(best.items()):
        improvements.append(dict(
            n=n, L_old=bl[n], L_new=Lc,
            target=tgt.get(n),
            gap_to_target_after=(Lc - tgt[n]) if n in tgt else None,
            gain=(bl[n] - Lc) / math.sqrt(n),
            weighted_gain=(bl[n] - Lc) / math.sqrt(n),
            path=p, source=src, seed=seed,
            certified=dict(ok=True, L=Lc, why='ok')))
    improvements.sort(key=lambda x: -x['gain'])

    gap_before = sum((bl[n] - tgt[n]) / math.sqrt(n) for n in tgt)
    newL = {n: bl[n] for n in tgt}
    for it in improvements:
        if it['n'] in newL:
            newL[it['n']] = min(newL[it['n']], it['L_new'])
    gap_after = sum((newL[n] - tgt[n]) / math.sqrt(n) for n in tgt)
    tgt_imp = [x for x in improvements if x['n'] in tgt]
    twisted_imp = [x for x in improvements if x['n'] not in tgt]

    # candidates from the previous round (candidates/small) that are STILL
    # better than this baseline (the round2 merge did not absorb all of them)
    carried = []
    prev_rep = _load(FRONTIER / 'candidates' / 'small' / 'report.json', {}) or {}
    for it in prev_rep.get('improvements', []):
        n = int(it['n'])
        if n in bl and it['L_new'] < bl[n] - 1e-10 and it.get('path') and Path(it['path']).exists():
            carried.append(dict(n=n, L_now=bl[n], L_carried=it['L_new'],
                                gain=(bl[n] - it['L_new']) / math.sqrt(n),
                                path=it['path']))
    carried.sort(key=lambda x: -x['gain'])

    lns_runs = [dict(file=r.get('_file'), ns_len=len(r.get('ns', [])),
                     n_min=min(r.get('ns', [0])), n_max=max(r.get('ns', [0])),
                     seeds=r.get('seeds'), budget=r.get('budget_s'),
                     elapsed=r.get('elapsed'), n_jobs=r.get('n_jobs'),
                     n_improved=r.get('n_improved'),
                     weighted_gain=r.get('weighted_gain'))
                for r in lns_reports]

    report = dict(
        task=task,
        baseline_csv=str(BASE_CSV),
        baseline_score=score,
        targets_json=str(TARGETS_JSON),
        target_gap_before=gap_before,
        target_gap_after=gap_after,
        target_gap_closed=gap_before - gap_after,
        n_targets=len(tgt),
        n_improved=len(improvements),
        weighted_gain_total=sum(x['gain'] for x in improvements),
        n_improved_target=len(tgt_imp),
        weighted_gain_target=sum(x['gain'] for x in tgt_imp),
        n_improved_twisted=len(twisted_imp),
        weighted_gain_twisted=sum(x['gain'] for x in twisted_imp),
        improvements=improvements,
        certification=cert_log,
        carried_from_task5=carried,
        lns_runs=lns_runs,
        totals=dict(
            lns_jobs=sum(r.get('n_jobs', 0) for r in lns_reports),
            lns_seconds=round(sum(r.get('elapsed', 0.0) for r in lns_reports), 1),
            attempts_total=sum(sum(x.get('trials', 0) for x in r.get('records', []))
                               for r in lns_reports),
        ),
        notes=[
            'LNS/basin-hopping (probe quench) seeded from the given baseline at '
            'its own side; every saved candidate is certified by '
            'core.certify_arrays and strictly shorter than the baseline.',
            'candidates/small2 is separate from candidates/small (task-5).',
            'carried_from_task5 lists task-5 candidates still better than this '
            'baseline (their npy stay in candidates/small/).',
        ],
    )
    (CAND / 'report.json').write_text(json.dumps(report, indent=1))
    return report


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--out', default=str(DEFAULT_OUT))
    ap.add_argument('--baseline', default=str(DEFAULT_BASE))
    ap.add_argument('--task', default='task-5')
    a = ap.parse_args(argv)
    r = build(a.out, a.baseline, a.task)
    print(f"n_improved={r['n_improved']} gain={r['weighted_gain_total']:.9f} "
          f"[target {r['n_improved_target']}/{r['weighted_gain_target']:.9f}, "
          f"twisted {r['n_improved_twisted']}/{r['weighted_gain_twisted']:.9f}] "
          f"gap {r['target_gap_before']:.6f} -> {r['target_gap_after']:.6f} "
          f"(closed {r['target_gap_closed']:.6f})")
    for x in r['improvements']:
        tt = f"{x['target']:.9f}" if x['target'] is not None else 'twisted'
        print(f"  n={x['n']:4d} {x['L_old']:.9f} -> {x['L_new']:.9f} "
              f"target={tt} gain={x['gain']:.6f}")
    if r.get('carried_from_task5'):
        print('carried (task5 still better than this baseline):',
              [(c['n'], round(c['gain'], 6)) for c in r['carried_from_task5']])


if __name__ == '__main__':
    main()
