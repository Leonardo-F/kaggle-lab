"""S3 pass 0: re-run the shared squeeze/finalize/v20 check over all 1000 layouts.

The S1/S2 work only touched n=131/155 and returned no certified improvement.
This sweep looks for residual, purely numeric improvements of the current best
CSV (``submissions/rectangular_core-score-22.691862509.csv``) under the same
shared postprocessing used by S1 (``common.shared_polish``): adaptive L-BFGS
squeeze (rel0=1e-5, rel_min=1e-9), isotropic finalize (tol=2e-12), then the
unchanged official v20 literal-text check via ``core.certify_arrays``.

Only certified ``L_certified < L0`` rows are treated as improvements; arrays
are saved to ``work/squeeze_improved.npz`` and the full table goes to
``results/squeeze_sweep.json``.
"""
from __future__ import annotations

import argparse
import json
import math
import os
import time
from concurrent.futures import ProcessPoolExecutor, as_completed
from pathlib import Path

import numpy as np

from research.frontier import core
from research.s1 import common

HERE = Path(__file__).resolve().parent
SUBS = None


def _init():
    global SUBS
    SUBS = core.load_submission(str(common.BASELINE))


def work(n):
    a = SUBS[n]
    x, y, t = a[:, 0], a[:, 1], a[:, 2]
    L0 = float(core.side(x, y, t))
    t0 = time.time()
    rec = common.shared_polish(x, y, t)
    rec['n'] = int(n)
    rec['L0'] = L0
    rec['elapsed_s'] = round(time.time() - t0, 3)
    rec['improved'] = bool(rec.get('certified') and rec.get('L_certified') is not None
                          and rec['L_certified'] < L0 - 1e-9)
    arr = rec.pop('_final_arr', None)
    if not rec.get('improved'):
        arr = None
    return rec, (np.asarray(arr) if arr is not None else None)


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument('--workers', type=int, default=8)
    ap.add_argument('--out', type=Path, default=HERE / 'results' / 'squeeze_sweep.json')
    ap.add_argument('--npz', type=Path, default=HERE / 'work' / 'squeeze_improved.npz')
    ap.add_argument('--start', type=int, default=1)
    ap.add_argument('--end', type=int, default=1000)
    args = ap.parse_args(argv)

    t0 = time.time()
    recs = []
    improved = {}
    with ProcessPoolExecutor(max_workers=args.workers, initializer=_init) as ex:
        futs = {ex.submit(work, n): n for n in range(args.start, args.end + 1)}
        done = 0
        for fut in as_completed(futs):
            rec, arr = fut.result()
            recs.append(rec)
            done += 1
            if rec['improved']:
                improved[rec['n']] = arr
                print(f"IMPROVED n={rec['n']:4d} L0={rec['L0']:.12f} -> "
                      f"L={rec['L_certified']:.12f} gain={rec['L0']-rec['L_certified']:.3e}",
                      flush=True)
            if done % 100 == 0:
                print(f"progress {done}/{len(futs)} elapsed {time.time()-t0:.0f}s",
                      flush=True)

    recs.sort(key=lambda r: r['n'])
    payload = dict(
        source=str(common.BASELINE),
        source_sha256=common.sha256_file(common.BASELINE),
        polish_kw=dict(common.POLISH_KW),
        finalize_tol=common.FINALIZE_TOL,
        workers=args.workers,
        elapsed_s=round(time.time() - t0, 1),
        n_checked=len(recs),
        n_improved=len(improved),
        total_gain=float(sum(r['L0'] - r['L_certified'] for r in recs if r['improved'])),
        total_score_gain=float(sum((r['L0'] - r['L_certified']) / math.sqrt(r['n'])
                                   for r in recs if r['improved'])),
        improved_n=sorted(improved),
        records=recs,
    )
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(payload, indent=1) + '\n')
    args.npz.parent.mkdir(parents=True, exist_ok=True)
    if improved:
        np.savez(args.npz, **{f'n{n:04d}': improved[n] for n in sorted(improved)})
    print(f"done checked={len(recs)} improved={len(improved)} "
          f"score_gain={payload['total_score_gain']:.3e} elapsed={payload['elapsed_s']}s",
          flush=True)
    return payload


if __name__ == '__main__':
    main()
