"""S3: iterate the shared squeeze/finalize/v20 loop until no further certified gain.

Starts from the pass-1 improved arrays (``squeeze_improved.npz``), re-runs
``common.shared_polish`` on those layouts only (the other 931 layouts already
failed pass 1 and are unchanged), keeps every certified ``L < L_before`` and
repeats.  Each pass archive: ``results/squeeze_iter.json``; final state:
``work/squeeze_iterated.npz``.

A pass is deterministic (no RNG in squeeze/finalize); the stopping rule is
simply "a pass produced no certified improvement".
"""
from __future__ import annotations

import argparse
import json
import math
import time
from concurrent.futures import ProcessPoolExecutor, as_completed
from pathlib import Path

import numpy as np

from research.frontier import core
from research.s1 import common

HERE = Path(__file__).resolve().parent


def work(item):
    n, a = item
    L0 = float(core.side(a[:, 0], a[:, 1], a[:, 2]))
    rec = common.shared_polish(a[:, 0], a[:, 1], a[:, 2])
    new = rec.pop('_final_arr', None)
    Lc = rec.get('L_certified')
    ok = bool(rec.get('certified') and Lc is not None and Lc < L0 - 1e-9)
    return dict(n=int(n), L_before=L0, L_polished=rec.get('L_polished'),
                L_final=rec.get('L_final'), L_certified=Lc,
                certified=bool(rec.get('certified')),
                improved=ok, final_hash=rec.get('final_hash')), (new if ok else None)


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument('--npz', type=Path, default=HERE / 'work' / 'squeeze_improved.npz')
    ap.add_argument('--out', type=Path, default=HERE / 'results' / 'squeeze_iter.json')
    ap.add_argument('--final-npz', type=Path, default=HERE / 'work' / 'squeeze_iterated.npz')
    ap.add_argument('--workers', type=int, default=8)
    ap.add_argument('--max-passes', type=int, default=8)
    args = ap.parse_args(argv)

    z = np.load(args.npz)
    state = {int(k[1:]): np.asarray(z[k], float) for k in z.files}
    passes = []
    t0 = time.time()
    for p in range(1, args.max_passes + 1):
        items = [(n, state[n]) for n in sorted(state)]
        recs = []
        with ProcessPoolExecutor(max_workers=args.workers) as ex:
            futs = [ex.submit(work, it) for it in items]
            for fut in as_completed(futs):
                r, arr = fut.result()
                recs.append(r)
                if r['improved']:
                    state[r['n']] = arr
        recs.sort(key=lambda r: r['n'])
        n_imp = sum(r['improved'] for r in recs)
        score_gain = sum((r['L_before'] - r['L_certified']) / math.sqrt(r['n'])
                         for r in recs if r['improved'])
        entry = dict(pass_no=p, n_checked=len(recs), n_improved=n_imp,
                     score_gain=score_gain, elapsed_s=round(time.time() - t0, 1),
                     records=recs)
        passes.append(entry)
        print(f'pass {p}: checked={len(recs)} improved={n_imp} '
              f'score_gain={score_gain:.3e} elapsed={time.time()-t0:.0f}s', flush=True)
        if n_imp == 0:
            break

    payload = dict(start=str(args.npz), passes=passes,
                   improved_n=sorted(state), final_n=len(state),
                   elapsed_s=round(time.time() - t0, 1))
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(payload, indent=1) + '\n')
    np.savez(args.final_npz, **{f'n{n:04d}': state[n] for n in sorted(state)})
    print(f'wrote {args.out} and {args.final_npz} ({len(state)} improved arrays)')
    return payload


if __name__ == '__main__':
    main()
