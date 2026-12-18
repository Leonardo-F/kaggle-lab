"""Run the adaptive L-BFGS squeeze on every baseline layout and archive gains.

Usage (from the competition directory):
    OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 ../../.venv/bin/python \
        -m research.frontier.campaign_squeeze --workers 8 --out research/frontier/candidates/squeeze_all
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

from . import core
from .squeeze import finalize, squeeze

BASELINE = core.COMPETITION / 'submissions' / 'rectangular_core-score-22.793335259.csv'
OUT = core.COMPETITION / 'research' / 'frontier' / 'candidates' / 'squeeze_all'

_BASE = None


def _init(path):
    global _BASE
    _BASE = core.load_submission(path)


def work(n):
    a = _BASE[n]
    x, y, t = a[:, 0].copy(), a[:, 1].copy(), a[:, 2].copy()
    L0 = core.side(x, y, t)
    t0 = time.time()
    S, x2, y2, t2 = squeeze(x, y, t, rel0=1e-3, rel_min=1e-9, max_iter=3000, max_tries=30)
    L, fx, fy, ft, ok = finalize(x2, y2, t2)
    rec = dict(n=n, L0=L0, L=L, S=S, ok=ok, sec=time.time() - t0)
    if ok and L < L0 - 1e-9 and core.triage_ok(fx, fy, ft):
        cok, cL, why = core.certify_arrays(fx, fy, ft)
        rec.update(certified=cok, cert_L=cL, why=why)
        if cok and cL < L0 - 1e-9:
            arr = np.stack([fx, fy, ft], axis=1)
            np.save(OUT / f'n{n:04d}.npy', arr)
            rec['saved'] = True
            rec['gain'] = (L0 - cL) / math.sqrt(n)
    return rec


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--workers', type=int, default=8)
    ap.add_argument('--input', type=Path, default=BASELINE)
    ap.add_argument('--out', type=Path, default=OUT)
    ap.add_argument('--min-n', type=int, default=1)
    ap.add_argument('--max-n', type=int, default=1000)
    args = ap.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    os.environ.setdefault('OMP_NUM_THREADS', '1')
    os.environ.setdefault('OPENBLAS_NUM_THREADS', '1')
    ns = list(range(args.min_n, args.max_n + 1))
    recs = []
    t0 = time.time()
    with ProcessPoolExecutor(max_workers=args.workers, initializer=_init, initargs=(str(args.input),)) as ex:
        for rec in ex.map(work, ns, chunksize=4):
            recs.append(rec)
            if rec.get('saved'):
                print(f"n={rec['n']:4d} {rec['L0']:.9f} -> {rec['cert_L']:.9f} gain={rec['gain']:.2e}", flush=True)
    (args.out / 'report.json').write_text(json.dumps(
        {'input': str(args.input), 'elapsed': time.time() - t0, 'workers': args.workers,
         'n_attempted': len(ns),
         'n_saved': sum(bool(r.get('saved')) for r in recs),
         'gain': sum(r.get('gain', 0.0) for r in recs),
         'records': recs}, indent=1))
    print('done', time.time() - t0, 'saved', sum(bool(r.get('saved')) for r in recs),
          'gain', sum(r.get('gain', 0.0) for r in recs))


if __name__ == '__main__':
    main()
