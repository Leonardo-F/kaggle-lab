"""Second-stage L-BFGS squeeze on certified fault-DP winners.

The fault-DP composition is a rigid construction; a short adaptive squeeze of
``core.squeeze`` can shave a little more off some of the 239 candidates it
produced.  This is a post-processing pass only: every saved layout is again
accepted by ``core.certify_arrays`` and must beat the input candidate's side.

Usage (from ``competitions/squares-in-squares``)::

    OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 ../../.venv/bin/python \
        -m research.frontier.fault_dp_squeeze --workers 5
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

FRONTIER_DIR = Path(__file__).resolve().parent
DEFAULT_OUT = FRONTIER_DIR / 'candidates' / 'fault'

_STATE = {}


def _init(out):
    _STATE['out'] = Path(out)
    rep = json.loads((Path(out) / 'report.json').read_text())
    _STATE['ns'] = [int(k) for k, v in rep['per_n'].items() if v.get('improved')]


def work(n):
    out = _STATE['out']
    p = out / f'n{n:04d}.npy'
    a = np.load(p)
    x, y, t = a[:, 0].copy(), a[:, 1].copy(), a[:, 2].copy()
    L0 = core.side(x, y, t)
    t0 = time.time()
    S, x2, y2, t2 = squeeze(x, y, t, rel0=1e-3, rel_min=1e-9, max_iter=3000, max_tries=30)
    rec = dict(n=n, L0=L0, S=float(S), ok=False, saved=False, sec=0.0)
    if math.isfinite(S):
        L, fx, fy, ft, okf = finalize(x2, y2, t2)
        rec.update(L=float(L), ok=bool(okf))
        if okf and L < L0 - 1e-9 and core.triage_ok(fx, fy, ft):
            cok, cL, why = core.certify_arrays(fx, fy, ft)
            rec.update(certified=bool(cok), cert_L=(float(cL) if cok else None), why=str(why))
            if cok and cL < L0 - 1e-9:
                sub = out / 'squeezed'
                sub.mkdir(exist_ok=True)
                np.save(sub / f'n{n:04d}.npy', np.stack([fx, fy, ft], axis=1))
                rec['saved'] = True
                rec['gain_vs_dp'] = (L0 - cL) / math.sqrt(n)
    rec['sec'] = round(time.time() - t0, 1)
    return rec


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument('--out', type=Path, default=DEFAULT_OUT)
    ap.add_argument('--workers', type=int, default=4)
    ap.add_argument('--ns', default='', help='optional comma list to limit the pass')
    args = ap.parse_args(argv)
    os.environ.setdefault('OMP_NUM_THREADS', '1')
    os.environ.setdefault('OPENBLAS_NUM_THREADS', '1')
    rep = json.loads((args.out / 'report.json').read_text())
    ns = [int(k) for k, v in rep['per_n'].items() if v.get('improved')]
    if args.ns:
        ns = [int(s) for s in args.ns.split(',') if s.strip()]
    t_start = time.time()
    recs = []
    with ProcessPoolExecutor(max_workers=args.workers, initializer=_init, initargs=(str(args.out),)) as ex:
        for rec in ex.map(work, ns, chunksize=1):
            recs.append(rec)
            if rec.get('saved'):
                print(f"n={rec['n']:4d} {rec['L0']:.9f} -> {rec['cert_L']:.9f} gain={rec['gain_vs_dp']:.2e} ({rec['sec']}s)", flush=True)
    gained = [r for r in recs if r.get('saved')]
    summary = dict(
        n_attempted=len(ns), n_saved=len(gained),
        gain_vs_dp=round(float(sum(r['gain_vs_dp'] for r in gained)), 9),
        gain_vs_baseline=round(float(sum((r['L0'] - r['cert_L']) / math.sqrt(r['n']) for r in recs if r.get('certified'))), 9),
        elapsed=round(time.time() - t_start, 1), workers=args.workers,
        params=dict(rel0=1e-3, rel_min=1e-9, max_iter=3000, max_tries=30),
    )
    (args.out / 'report_squeeze.json').write_text(json.dumps({'summary': summary, 'records': recs}, indent=1))
    print('squeeze summary', json.dumps(summary))


if __name__ == '__main__':
    main()
