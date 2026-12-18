"""Benchmark / campaign: LNS + basin hopping on representative layouts.

Usage (from the competition directory):
    OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 ../../.venv/bin/python \
        -m research.frontier.campaign_local_lns --workers 4 --budget 60 \
        --seeds 1 2 --start baseline --out research/frontier/candidates/local/lns

Start layout can be the baseline CSV (``baseline``), an existing squeeze
candidate in ``candidates/squeeze_all`` when present (``squeeze``), or the
best currently known layout from baseline / squeeze / local candidates
(``best``).  Every improved layout is finalized, triage-checked, certified with
``core.certify_arrays`` and only then saved as ``<out>/n<nnnn>.npy`` (the best
over the requested seeds is kept).  A JSON report is written next to them.
"""
from __future__ import annotations

import argparse
import json
import math
import os
import time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np

from . import core, lns
from .squeeze import finalize

BASELINE = core.COMPETITION / 'submissions' / 'rectangular_core-score-22.793335259.csv'
SQUEEZE_DIR = core.COMPETITION / 'research' / 'frontier' / 'candidates' / 'squeeze_all'
OUT = core.COMPETITION / 'research' / 'frontier' / 'candidates' / 'local' / 'lns'

DEFAULT_NS = [304, 378, 414, 419, 545, 642, 757, 850, 962, 1000,
              108, 154, 105, 270, 267, 51, 17, 11, 54]

_BASE = None
_START = {}


def _init(args):
    global _BASE
    _BASE = core.load_submission(args['submission'])
    _START.clear()
    _START.update(args.get('start_arrays', {}))


def _load_start(n, start_mode, submission, out_dir=None):
    """Return (x, y, t, L, source) for one puzzle."""
    a = _BASE[n]
    x, y, t = a[:, 0].copy(), a[:, 1].copy(), a[:, 2].copy()
    L = core.side(x, y, t)
    src = 'baseline'
    cands = []
    if start_mode in ('squeeze', 'best', 'local'):
        p = SQUEEZE_DIR / f'n{n:04d}.npy'
        if p.exists():
            b = np.load(p)
            cands.append((float(core.side(b[:, 0], b[:, 1], b[:, 2])), b, 'squeeze'))
    if start_mode in ('best', 'local'):
        p = core.COMPETITION / 'research' / 'frontier' / 'candidates' / 'local' / 'slp' / f'n{n:04d}.npy'
        if p.exists():
            b = np.load(p)
            cands.append((float(core.side(b[:, 0], b[:, 1], b[:, 2])), b, 'local_slp'))
    if start_mode == 'local':
        dirs = [OUT]
        if out_dir is not None:
            dirs.insert(0, Path(out_dir))
        for d in dirs:
            for p in sorted(Path(d).glob(f'n{n:04d}*.npy')):
                b = np.load(p)
                cands.append((float(core.side(b[:, 0], b[:, 1], b[:, 2])), b, 'local_lns'))
    if cands:
        cands.sort(key=lambda z: z[0])
        L, b, src = cands[0]
        x, y, t = b[:, 0].copy(), b[:, 1].copy(), b[:, 2].copy()
    return x, y, t, float(L), src


def work(job):
    n, seed, start_mode, cfg = job
    x, y, t, Lstart, src = _load_start(n, start_mode, cfg['submission'], cfg['out'])
    Lbase = core.side(*_BASE[n].T)
    t0 = time.time()
    rec, bx, by, bt = lns.run(
        n, x, y, t, cfg['budget'], seed, mode=cfg['mode'],
        kinds=tuple(cfg['kinds']) if cfg['kinds'] else None,
        polish_on_improve=cfg['polish'], polish_time=cfg['polish_time'],
        T0=cfg['T0'], T1=cfg['T1'], log=None,
        quench_mode=cfg['quench_mode'], rel_probe=cfg['rel_probe'],
        probe_max_iter=cfg['probe_max_iter'])
    rec['start_source'] = src
    rec['L_start'] = float(Lstart)
    rec['L_baseline'] = float(Lbase)
    rec['gain_vs_start'] = float(Lstart - rec['Lbest'])
    rec['gain_vs_baseline'] = float(Lbase - rec['Lbest'])
    rec['score_gain_vs_baseline'] = float((Lbase - rec['Lbest']) / math.sqrt(n))
    rec['elapsed_total'] = float(time.time() - t0)
    rec['certified'] = False
    rec['saved'] = False
    if rec['Lbest'] < Lstart - 1e-12:
        Lf, fx, fy, ft, ok = finalize(bx, by, bt, tol=2e-12)
        rec['L_final'] = float(Lf)
        rec['finalize_ok'] = bool(ok)
        if ok and Lbase - Lf > 1e-12 and core.triage_ok(fx, fy, ft):
            cok, cL, why = core.certify_arrays(fx, fy, ft)
            rec['certified'] = bool(cok)
            rec['L_certified'] = float(cL) if cok else None
            rec['certify_reason'] = why
            if cok and Lbase - cL > 1e-12:
                out = Path(cfg['out'])
                arr = np.stack([fx, fy, ft], axis=1)
                np.save(out / f'n{n:04d}__s{seed}.npy', arr)
                rec['saved'] = True
                rec['hash'] = core.array_hash(arr)
                rec['L_saved'] = float(cL)
    return rec


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument('--n', type=int, nargs='+', default=None)
    ap.add_argument('--workers', type=int, default=1)
    ap.add_argument('--out', type=Path, default=OUT)
    ap.add_argument('--submission', default=str(BASELINE))
    ap.add_argument('--budget', type=float, default=60.0)
    ap.add_argument('--seeds', type=int, nargs='+', default=[1])
    ap.add_argument('--mode', default='lns', choices=['lns', 'bh'])
    ap.add_argument('--kinds', nargs='+', default=None)
    ap.add_argument('--start', default='baseline',
                    choices=['baseline', 'squeeze', 'best', 'local'])
    ap.add_argument('--polish', action='store_true')
    ap.add_argument('--polish-time', type=float, default=8.0)
    ap.add_argument('--T0', type=float, default=None)
    ap.add_argument('--T1', type=float, default=None)
    ap.add_argument('--quench-mode', default='full', choices=['full', 'probe'])
    ap.add_argument('--rel-probe', type=float, default=2e-6)
    ap.add_argument('--probe-max-iter', type=int, default=2000)
    ap.add_argument('--report', type=Path, default=None)
    args = ap.parse_args(argv)
    ns = args.n if args.n else list(DEFAULT_NS)
    args.out.mkdir(parents=True, exist_ok=True)
    os.environ.setdefault('OMP_NUM_THREADS', '1')
    os.environ.setdefault('OPENBLAS_NUM_THREADS', '1')
    cfg = dict(submission=args.submission, out=str(args.out), budget=args.budget,
               mode=args.mode, kinds=args.kinds, polish=args.polish,
               polish_time=args.polish_time, T0=args.T0, T1=args.T1,
               quench_mode=args.quench_mode, rel_probe=args.rel_probe,
               probe_max_iter=args.probe_max_iter)
    jobs = [(n, s, args.start, cfg) for n in ns for s in args.seeds]
    t0 = time.time()
    recs = []
    rp = args.report if args.report else args.out / 'report.json'

    def _snapshot():
        summary = dict(
            n_jobs=len(jobs), n_done=len(recs),
            n_saved=sum(bool(r.get('saved')) for r in recs),
            n_improved=sum(1 for r in recs if r['gain_vs_start'] > 1e-12),
            n_gt_1e5=sum(1 for r in recs if r.get('saved') and r['gain_vs_baseline'] > 1e-5),
            total_gain_vs_baseline=sum(r.get('gain_vs_baseline', 0.0) for r in recs if r.get('saved')),
            total_score_gain=sum(r.get('score_gain_vs_baseline', 0.0) for r in recs if r.get('saved')),
            best_gain=max((r['gain_vs_baseline'] for r in recs), default=0.0),
        )
        report = dict(kind='lns', config={**cfg, 'seeds': args.seeds, 'start': args.start,
                                          'ns': ns},
                      elapsed=time.time() - t0, summary=summary,
                      records=sorted(recs, key=lambda r: (r['n'], r['seed'])))
        rp.write_text(json.dumps(report, indent=1))
        return report

    def _rec(rec):
        recs.append(rec)
        print(f"n={rec['n']:4d} s={rec['seed']} start={rec['start_source']:9s} "
              f"L0={rec['L_start']:.9f} best={rec['Lbest']:.9f} "
              f"dBaseline={rec['gain_vs_baseline']:.3e} dStart={rec['gain_vs_start']:.3e} "
              f"trials={rec['trials']} rel={rec['relaxed']} acc={rec['accepted']} "
              f"saved={rec['saved']}", flush=True)
        _snapshot()

    if args.workers <= 1:
        _init(cfg)
        for job in jobs:
            _rec(work(job))
    else:
        with ProcessPoolExecutor(max_workers=args.workers, initializer=_init,
                                 initargs=(cfg,)) as ex:
            for rec in ex.map(work, jobs, chunksize=1):
                _rec(rec)
    report = _snapshot()
    print('summary', json.dumps(report['summary']), 'elapsed',
          round(time.time() - t0, 1), '->', rp, flush=True)
    return report


if __name__ == '__main__':
    main()
