"""Combine the round-2 fault-DP variants (THR7 + THR9) with their squeeze passes.

Reads:
  candidates/fault2/report_thr7.json                 (THR7 DP compose/certify)
  candidates/fault2/v_thr9/report.json               (THR9 DP compose/certify)
  candidates/fault2/report_squeeze.json              (THR7 squeeze pass, optional)
  candidates/fault2/v_thr9/report_squeeze.json       (THR9 squeeze pass, optional)

Writes:
  candidates/fault2/report.json                      combined best-per-n report
  candidates/fault2/n{n:04d}.npy                     best DP candidate of the two variants
  candidates/fault2/combine_summary.json             short machine-readable summary

All records are official-v20 certified (`core.certify_arrays` ok); the
combined L for an n is the minimum certified L over the four sources.
"""
from __future__ import annotations

import argparse
import json
import math
import shutil
from collections import Counter
from pathlib import Path

FRONTIER_DIR = Path(__file__).resolve().parent
DEFAULT_ROOT = FRONTIER_DIR / 'candidates' / 'fault2'
SNAPSHOT = FRONTIER_DIR.parents[4] / '_research' / 'lb_snapshot_rows.json'


def _load(p):
    p = Path(p)
    if not p.exists():
        return None
    return json.loads(p.read_text())


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument('--root', default=str(DEFAULT_ROOT))
    ap.add_argument('--snapshot', default=str(SNAPSHOT))
    args = ap.parse_args(argv)
    root = Path(args.root)

    r7 = _load(root / 'report_thr7.json')
    r9 = _load(root / 'v_thr9' / 'report.json')
    sq7 = _load(root / 'report_squeeze.json')
    sq9 = _load(root / 'v_thr9' / 'report_squeeze.json')
    assert r7 is not None and r9 is not None

    # certified L per (n, source)
    Ls = {}
    src = {}
    recs = {}
    for tag, rep in (('thr7', r7), ('thr9', r9)):
        for k, v in rep['per_n'].items():
            if v.get('improved'):
                n = int(k)
                Ls.setdefault(n, {})[tag] = float(v['L'])
                src[(n, tag)] = v
    for tag, sq in (('thr7_sq', sq7), ('thr9_sq', sq9)):
        if not sq:
            continue
        for rec in sq['records']:
            if rec.get('saved'):
                n = int(rec['n'])
                Ls.setdefault(n, {})[tag] = float(rec['cert_L'])
                recs[(n, tag)] = rec

    # best DP candidate of the two variants goes to the top level
    n_copied = 0
    for n in sorted(Ls):
        d7 = Ls[n].get('thr7')
        d9 = Ls[n].get('thr9')
        if d9 is not None and (d7 is None or d9 < d7 - 1e-15):
            srcp = root / 'v_thr9' / f'n{n:04d}.npy'
            if srcp.exists():
                shutil.copyfile(srcp, root / f'n{n:04d}.npy')
                n_copied += 1

    snap = {}
    try:
        snap = {int(r['n']): float(r['L_full']) for r in json.loads(Path(args.snapshot).read_text())}
    except Exception:
        pass

    per_n = {}
    for n in sorted(Ls):
        K = math.isqrt(n)
        D = n - K * K
        # L0: baseline (merged_round1) side from any variant record
        L0 = None
        for tag in ('thr7', 'thr9'):
            if (n, tag) in src:
                L0 = float(src[(n, tag)]['L0'])
                break
        if L0 is None:
            L0 = float(Ls[n].get('thr7_sq', Ls[n].get('thr9_sq', float('nan'))))
        best_tag = min(Ls[n], key=lambda t: Ls[n][t])
        bestL = Ls[n][best_tag]
        dp_tags = [t for t in ('thr7', 'thr9') if t in Ls[n]]
        dprec = src[(n, dp_tags[0])] if dp_tags else {}
        rec = dict(n=n, K=K, D=D, L0=L0, L=bestL,
                   gain=round((L0 - bestL) / math.sqrt(n), 9),
                   source=best_tag,
                   dp={t: Ls[n].get(t) for t in ('thr7', 'thr9')},
                   squeeze={t: Ls[n].get(t) for t in ('thr7_sq', 'thr9_sq')},
                   f=dprec.get('f_best'), modes=dprec.get('modes'),
                   n_gadgets=dprec.get('n_gadgets'))
        if n in snap:
            rec['target_L'] = snap[n]
            rec['vs_target'] = round(bestL - snap[n], 9)
        per_n[str(n)] = rec

    gains = [per_n[k]['gain'] for k in per_n]
    best_src = Counter(per_n[k]['source'] for k in per_n)
    tgt_rows = [per_n[k] for k in per_n if 'target_L' in per_n[k]]
    out = dict(
        method='fault-DP round 2 (baseline=merged_round1.csv; donors=best self-produced layout per n)',
        variants=dict(
            thr7=dict(summary=r7['summary'], gadgets=r7['gadgets'], timing=r7['timing'], config=r7['config']),
            thr9=dict(summary=r9['summary'], gadgets=r9['gadgets'], timing=r9['timing'], config=r9['config']),
            squeeze_thr7=(sq7['summary'] if sq7 else None),
            squeeze_thr9=(sq9['summary'] if sq9 else None),
        ),
        summary=dict(
            improved=len(per_n),
            weighted_gain=round(float(sum(gains)), 9),
            baseline_score=round(float(r7['summary']['baseline_score_nmin_nmax']), 9),
            score_after_merge_estimate=round(float(r7['summary']['baseline_score_nmin_nmax']) - float(sum(gains)), 9),
            best_source=dict(best_src),
            dp_only_improved=len([1 for k in per_n if per_n[k]['source'] in ('thr7', 'thr9')]),
            squeeze_improved=len([1 for k in per_n if per_n[k]['source'].endswith('_sq')]),
            clear_1e5=sum(1 for k in per_n if per_n[k]['gain'] * math.sqrt(per_n[k]['n']) > 1e-5),
            target_rows=len(tgt_rows),
            vs_target_beats=sum(1 for r in tgt_rows if r['vs_target'] < -1e-9),
            vs_target_within_1e6=sum(1 for r in tgt_rows if abs(r['vs_target']) <= 1e-6),
            n_top_level_npy_copied_from_thr9=n_copied,
        ),
        per_n=per_n,
    )
    (root / 'report.json').write_text(json.dumps(out, indent=1))
    (root / 'combine_summary.json').write_text(json.dumps(out['summary'], indent=1))
    print(json.dumps(out['summary'], indent=1))
    print('best source histogram:', dict(best_src))
    print('wrote', root / 'report.json')


if __name__ == '__main__':
    main()
