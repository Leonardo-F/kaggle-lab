"""Benchmark / campaign: SLP contact polish on baseline layouts.

Usage (from the competition directory):
    OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 ../../.venv/bin/python \
        -m research.frontier.campaign_local_slp --workers 4 --time-limit 45 \
        --out research/frontier/candidates/local/slp

Every improved layout is finalized (tiny isotropic dilation to clear 2e-12),
triage-checked, certified with ``core.certify_arrays`` and only then saved as
``<out>/n<nnnn>.npy``.  A JSON report is written next to the candidates.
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

from . import core, slp
from .squeeze import finalize

BASELINE = core.COMPETITION / 'submissions' / 'rectangular_core-score-22.793335259.csv'
OUT = core.COMPETITION / 'research' / 'frontier' / 'candidates' / 'local' / 'slp'

# Representative set from task-3 + a handful of the largest public-gap targets
# (rotated ones only) + small rotated layouts.
DEFAULT_NS = [304, 378, 414, 419, 545, 642, 757, 850, 962, 1000,
              108, 154, 105, 270, 267, 51, 17, 11, 54]

_BASE = None


def _init(path):
    global _BASE
    _BASE = core.load_submission(path)


def work(args):
    n, cfg = args
    a = _BASE[n]
    x, y, t = a[:, 0].copy(), a[:, 1].copy(), a[:, 2].copy()
    L0 = core.side(x, y, t)
    ms0 = core.min_sep(x, y, t) if n > 1 else 1.0
    stats = {}
    t0 = time.time()
    nx, ny, nt, Lp = slp.polish(
        x, y, t, iters=cfg['iters'], r0=cfg['r0'], rmin=cfg['rmin'],
        tol_sep=cfg['tol_sep'], time_limit=cfg['time_limit'],
        margin_mode=cfg['margin_mode'], tie_tol=cfg['tie_tol'],
        kappa=cfg['kappa'], stall_limit=cfg['stall_limit'],
        options={'time_limit': cfg['lp_time_limit']} if cfg['lp_time_limit'] else None,
        stats=stats)
    Lf, fx, fy, ft, ok = finalize(nx, ny, nt, tol=cfg['final_tol'])
    rec = dict(n=int(n), L0=float(L0), ms0=float(ms0),
               L_polish=float(Lp), L_final=float(Lf),
               gain=float(L0 - Lf), rel_gain=float((L0 - Lf) / L0),
               score_gain=float((L0 - Lf) / math.sqrt(n)),
               elapsed=float(time.time() - t0), stats=stats,
               finalize_ok=bool(ok))
    saved = False
    rec['cert_gain'] = 0.0
    if ok and L0 - Lf > 1e-12 and core.triage_ok(fx, fy, ft):
        cok, cL, why = core.certify_arrays(fx, fy, ft)
        rec.update(certified=bool(cok),
                   L_certified=float(cL) if cok else None,
                   certify_reason=why,
                   cert_gain=float(L0 - cL) if cok else 0.0)
        if cok and L0 - cL > 1e-12:
            out = Path(cfg['out'])
            arr = np.stack([fx, fy, ft], axis=1)
            path = out / f'n{n:04d}.npy'
            np.save(path, arr)
            rec['saved'] = True
            rec['path'] = str(path)
            rec['hash'] = core.array_hash(arr)
            saved = True
    rec['saved'] = saved
    return rec


def make_cfg(args):
    return dict(iters=args.iters, r0=args.r0, rmin=args.rmin,
                tol_sep=args.tol_sep, time_limit=args.time_limit,
                margin_mode=args.margin_mode, tie_tol=args.tie_tol,
                kappa=args.kappa, stall_limit=args.stall_limit,
                lp_time_limit=args.lp_time_limit, final_tol=args.final_tol,
                out=str(args.out))


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument('--n', type=int, nargs='+', default=None)
    ap.add_argument('--workers', type=int, default=1)
    ap.add_argument('--out', type=Path, default=OUT)
    ap.add_argument('--submission', default=str(BASELINE))
    ap.add_argument('--iters', type=int, default=200)
    ap.add_argument('--r0', type=float, default=1e-2)
    ap.add_argument('--rmin', type=float, default=1e-10)
    ap.add_argument('--tol-sep', type=float, default=1e-12)
    ap.add_argument('--time-limit', type=float, default=45.0)
    ap.add_argument('--lp-time-limit', type=float, default=10.0)
    ap.add_argument('--margin-mode', default='quad')
    ap.add_argument('--tie-tol', type=float, default=0.0)
    ap.add_argument('--kappa', type=float, default=0.3)
    ap.add_argument('--stall-limit', type=int, default=6)
    ap.add_argument('--final-tol', type=float, default=2e-12)
    ap.add_argument('--report', type=Path, default=None)
    args = ap.parse_args(argv)
    ns = args.n if args.n else list(DEFAULT_NS)
    args.out.mkdir(parents=True, exist_ok=True)
    os.environ.setdefault('OMP_NUM_THREADS', '1')
    os.environ.setdefault('OPENBLAS_NUM_THREADS', '1')
    cfg = make_cfg(args)
    t0 = time.time()
    recs = []
    rp = args.report if args.report else args.out / 'report.json'

    def _snapshot():
        summary = dict(
            n_done=len(recs),
            n_attempted=len(ns),
            n_saved=sum(bool(r['saved']) for r in recs),
            n_gt_1e5=sum(bool(r['saved']) and r['gain'] > 1e-5 for r in recs),
            total_gain=sum(r.get('cert_gain', 0.0) for r in recs),
            total_score_gain=sum(r.get('cert_gain', 0.0) / math.sqrt(r['n']) for r in recs),
            max_gain=max((r['gain'] for r in recs), default=0.0),
        )
        report = dict(kind='slp', config=cfg, ns=ns, elapsed=time.time() - t0,
                      summary=summary, records=sorted(recs, key=lambda r: r['n']))
        rp.write_text(json.dumps(report, indent=1))
        return report

    def _rec(rec):
        recs.append(rec)
        print(f"n={rec['n']:4d} L {rec['L0']:.9f} -> {rec['L_final']:.9f} "
              f"gain={rec['gain']:.3e} rel={rec['rel_gain']:.2e} "
              f"t={rec['elapsed']:.1f}s saved={rec['saved']}", flush=True)
        _snapshot()

    if args.workers <= 1:
        _init(args.submission)
        for n in ns:
            _rec(work((n, cfg)))
    else:
        with ProcessPoolExecutor(max_workers=args.workers, initializer=_init,
                                 initargs=(args.submission,)) as ex:
            for rec in ex.map(work, [(n, cfg) for n in ns], chunksize=1):
                _rec(rec)
    report = _snapshot()
    print('summary', json.dumps(report['summary']), 'elapsed', round(time.time() - t0, 1),
          '->', rp, flush=True)
    return report


if __name__ == '__main__':
    main()
