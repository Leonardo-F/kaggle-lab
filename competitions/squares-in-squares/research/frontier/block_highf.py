"""High-f probe: evaluate all screened designs at anchors just below f = 1.

The first screen stopped at f = 0.99.  Many (K,d) have a trivial baseline at
f = 1.0 (a K x K grid plus a strip), so a block design that only reaches n at
f = 0.995 still beats the baseline.  This module re-evaluates every design from
the coarse screen at anchors (0.995, 0.999, 0.9999), then reports the top new
(K,d) candidates for refinement.

Run from ``competitions/squares-in-squares``::

    ../../.venv/bin/python -m research.frontier.block_highf probe --workers 4
    ../../.venv/bin/python -m research.frontier.block_highf summary
"""
from __future__ import annotations

import argparse
import json
import math
import time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np

from . import block_scan as B
from . import block_sweep as SW
from . import block_build as BB
from . import core

ANCHORS = (0.995, 0.999, 0.9999)


def _probe_worker(K):
    p = SW.SCREEN_DIR / f'screen_K{K:02d}.json'
    scr = json.loads(p.read_text())
    designs = scr['designs']
    caps = np.zeros((len(designs), len(ANCHORS)), np.int64)
    for i, (th, a, b, cols) in enumerate(designs):
        c = math.cos(math.radians(th))
        s = math.sin(math.radians(th))
        for j, f in enumerate(ANCHORS):
            cap, _, _ = B._best_grid(K + f, K, a, b, c, s, cols, 4, 10)
            caps[i, j] = cap
    out = dict(K=K, anchors=list(ANCHORS), designs=designs,
               caps=caps.tolist(), seconds=0.0)
    (SW.CAND / f'highf_K{K:02d}.json').write_text(json.dumps(out, separators=(',', ':')))
    return K, len(designs)


def cmd_probe(args):
    t0 = time.time()
    ks = list(range(args.k0, args.k1 + 1))
    jobs = [(K,) for K in ks]
    # use a top-level wrapper-like callable: functools.partial(_probe_worker)
    from functools import partial
    fn = partial(_probe_worker)
    with ProcessPoolExecutor(max_workers=args.workers) as ex:
        for K, nd in ex.map(_probe_worker, ks):
            print(f'[highf] K={K} {nd} designs {time.time()-t0:.0f}s', flush=True)
    print(f'[highf] {time.time()-t0:.0f}s', flush=True)


def cmd_summary(args):
    bl, tgt = SW._baselines()
    # (K,d) already reachable at <=0.99 from the first screen
    first = json.loads((SW.CAND / 'summary.json').read_text())
    reached = {(r['K'], r['d']) for r in first}
    rows = []
    for p in sorted(SW.CAND.glob('highf_K*.json')):
        h = json.loads(p.read_text())
        K = int(h['K'])
        anchors = np.asarray(h['anchors'], float)
        caps = np.asarray(h['caps'], np.int64)
        designs = h['designs']
        for d in range(1, 31):
            if (K, d) in reached:
                continue
            n = K * K + d
            ok = caps >= n
            if not ok.any():
                continue
            idx = np.nonzero(ok.any(axis=1))[0]
            firsts = ok[idx].argmax(axis=1)
            af = anchors[firsts]
            j = np.lexsort((-(caps[idx, firsts] - n), af))[0]
            ii = int(idx[j])
            th, a, b, cols = designs[ii]
            rows.append(dict(
                K=K, d=d, n=n, first_f=float(af[j]),
                base_f=float(bl[n] - K),
                target_f=float(tgt[n] - K) if n in tgt else None,
                theta=float(th), a=int(a), b=int(b), cols=int(cols),
                margin=int(caps[ii, firsts[j]] - n)))
    rows.sort(key=lambda r: (r['first_f'], -r['margin']))
    (SW.CAND / 'highf_summary.json').write_text(json.dumps(rows, indent=1))
    print(f'[highf] new reachable (K,d) below f=1: {len(rows)}')
    for r in rows[: args.show]:
        print(f"K={r['K']:2d} d={r['d']:2d} n={r['n']:3d} f={r['first_f']:.4f} "
              f"base_f={r['base_f']:.4f} {r['a']}x{r['b']} th={r['theta']:g} c={r['cols']}")


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    sub = ap.add_subparsers(dest='cmd', required=True)
    p = sub.add_parser('probe')
    p.add_argument('--k0', type=int, default=8)
    p.add_argument('--k1', type=int, default=31)
    p.add_argument('--workers', type=int, default=4)
    p.set_defaults(func=cmd_probe)
    p = sub.add_parser('summary')
    p.add_argument('--show', type=int, default=80)
    p.set_defaults(func=cmd_summary)
    args = ap.parse_args(argv)
    args.func(args)


if __name__ == '__main__':
    main()
