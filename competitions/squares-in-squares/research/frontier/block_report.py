"""Assemble report.json for the general-angle tilted-block campaign.

Reads the artefacts written by block_sweep / block_highf and writes
``candidates/block/report.json`` with the scan parameters, every certified
candidate (L, baseline L, target L, certification), runtimes and weighted gains.

Run from ``competitions/squares-in-squares``::

    ../../.venv/bin/python -m research.frontier.block_report
"""
from __future__ import annotations

import json
import math
import time
from pathlib import Path

from . import block_build as BB
from . import block_sweep as SW
from . import core

CAND = Path(__file__).resolve().parent / 'candidates' / 'block'
REPORT = CAND / 'report.json'


def _load(path, default=None):
    try:
        return json.loads(Path(path).read_text())
    except Exception:
        return default


def _all_build_records():
    recs = []
    for p in sorted(CAND.glob('build_*.json')):
        r = _load(p, None)
        if isinstance(r, list):
            recs.extend(r)
        elif isinstance(r, dict) and 'n' in r:
            recs.append(r)
    return recs


def build_report():
    bl, tgt = SW._baselines()
    sp = _load(CAND / 'screen_params.json', {})
    summary = _load(CAND / 'summary.json', [])
    refined = _load(CAND / 'refined.json', {})
    ref_best = _load(CAND / 'refined_best.json', [])
    highf = _load(CAND / 'highf_summary.json', [])
    beat = _load(CAND / 'beat_probe.json', {})
    timing = _load(CAND / 'screen_timing.json', {}) or {}
    recs = _all_build_records()

    # best certified record per n
    best = {}
    for r in recs:
        if r.get('ok') and r.get('path'):
            n = int(r['n'])
            if n not in best or r['L'] < best[n]['L']:
                best[n] = r

    improved = []
    per_n = []
    for n, r in sorted(best.items()):
        Lb = bl.get(n)
        Lt = tgt.get(n)
        wg = (Lb - r['L']) / math.sqrt(n) if Lb is not None else None
        item = dict(
            n=int(n), K=int(r['K']), d=int(r['d']),
            L=float(r['L']), L_certified=float(r['Lc']),
            base_L=Lb, target_L=Lt,
            improvement_L=(Lb - r['L']) if Lb is not None else None,
            improvement_vs_target=(Lt - r['L']) if Lt is not None else None,
            weighted_gain=wg,
            certified=dict(ok=bool(r['ok']), L=float(r['Lc']), why=r['why']),
            params=dict(a=int(r['a']), b=int(r['b']), theta=float(r['theta']),
                        cols=int(r['cols']), S=float(r['S']), f=float(r['f']),
                        steps=int(r['steps']), E=int(r['E']),
                        px=float(r['px']), py=float(r['py'])),
            path=r['path'], elapsed=float(r.get('elapsed', 0.0)),
            tag=r.get('tag'),
        )
        per_n.append(item)
        if Lb is not None and r['L'] < Lb:
            improved.append(item)
    improved.sort(key=lambda x: -x['weighted_gain'])
    per_n.sort(key=lambda x: -x['weighted_gain'] if x['weighted_gain'] is not None else 0)

    failed = [dict(n=r.get('n'), K=r.get('K'), d=r.get('d'), why=r.get('why'),
                   params=dict(a=r.get('a'), b=r.get('b'), theta=r.get('theta'),
                               cols=r.get('cols')))
              for r in recs if not r.get('ok')]

    refine_seconds = refined.get('elapsed') if isinstance(refined, dict) else None
    build_seconds = sum(float(r.get('elapsed', 0.0)) for r in recs)
    beat_rows = beat.get('rows', []) if isinstance(beat, dict) else []

    report = dict(
        family='general-angle tilted a x b block + non-decreasing row-offset DP '
               '+ 0/1/2 right columns, n = K^2 + d',
        baseline_csv=str(BB.BASELINE_CSV),
        baseline_score=22.793335259,
        target_snapshot='_research/lb_snapshot_rows.json (498 rows, L only; not coordinates)',
        scan=dict(
            K_range=[min(sp.get('ks', [8])), max(sp.get('ks', [31]))],
            d_range=[1, 30],
            angles_deg=sp.get('angles'),
            cols=sp.get('cols'),
            anchors_f=sp.get('anchors'),
            grid_steps=int(sp.get('steps', 10)),
            row_dp_E=int(sp.get('E', 4)),
            designs=int(sum(len(s.get('designs', [])) for s in
                            [_load(q, {}) for q in sorted((CAND / 'screen').glob('screen_K*.json'))])),
            refine_jobs=len(refined.get('rows', [])) if isinstance(refined, dict) else None,
            refine_seconds=refine_seconds,
            refined_kd=len(ref_best),
            refined_close_to_baseline=int(sum(1 for r in ref_best if r.get('gap', -1) > -0.001)),
            highf_anchors=[0.995, 0.999, 0.9999],
            highf_new_kd=len(highf),
            highf_summary=highf,
            beat_probe=dict(
                eps=beat.get('eps'), steps=beat.get('steps'), E=beat.get('E'),
                kd=len(beat_rows),
                reached_below_baseline=int(sum(1 for r in beat_rows if r.get('reached'))),
                min_shortfall=min((r['shortfall'] for r in beat_rows), default=None),
                seconds=beat.get('seconds'),
            ),
            timing=timing,
        ),
        build=dict(
            finalists=len(recs),
            certified=len(best),
            failed=len(failed),
            improved=len(improved),
            non_improved=len(per_n) - len(improved),
            squeeze_max_iter=8000,
            squeeze_rel0=1e-4,
            refine_steps=28,
            refine_E=8,
            build_seconds_sum=build_seconds,
            build_wall_seconds=timing.get('build_wall_seconds'),
        ),
        n_improved=len(improved),
        weighted_gain_total=sum(x['weighted_gain'] for x in improved),
        improvement=improved,
        per_n_candidates=per_n,
        failures=failed,
        notes=[
            'All L values are from core.certify_arrays (unchanged official v20 metric) '
            'on the exact repr(float) text; ok=True is required for a candidate.',
            'The block family reproduces the baseline (45-degree square diamond core) '
            'for the refined equal cases; the certified improvements are tiny '
            '(L lower by ~1e-6) and come from the L-BFGS squeeze step.',
            'beat_probe: for all 77 equal (K,d) we evaluated all 195k screened designs '
            'at f=base_f-0.001; none reached n (min shortfall 1).',
            'No candidate built from a design whose analytic capacity was short of n '
            'is claimed as certified.',
            'highf probe: all designs at f=0.995/0.999/0.9999 found only one extra '
            '(K,d) reachable below f=1, and its baseline is already much better; no gain.',
        ],
    )
    REPORT.write_text(json.dumps(report, indent=1))
    return report


def main():
    r = build_report()
    print(f"report: {REPORT}")
    print(f"  certified={r['build']['certified']} improved={r['n_improved']} "
          f"weighted_gain={r['weighted_gain_total']:.9f}")
    for x in r['improvement'][:20]:
        print(f"  n={x['n']:4d} L={x['L']:.9f} base={x['base_L']:.9f} "
              f"gain={x['weighted_gain']:+.3e}")


if __name__ == '__main__':
    main()
