"""Beat-baseline probe: does ANY screened design reach n just below baseline f?

For every (K,d) whose refined best design equals the baseline, evaluate all
195k screened (theta, a, b, cols) designs at the anchor

    f = base_f - eps,        eps = 0.001

If the best capacity at that anchor is still < n, then no design in the whole
screened family reaches n in a box at most 0.001 shorter than the baseline
(up to the screen's grid resolution), i.e. the family cannot beat that
baseline value except through the squeeze's tiny numerical gain.

Run from ``competitions/squares-in-squares``::

    ../../.venv/bin/python -m research.frontier.block_beat probe --workers 4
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

CAND = SW.CAND
OUT = CAND / 'beat_probe.json'


def _worker(job):
    K, items, steps, E = job
    scr = json.loads((SW.SCREEN_DIR / f'screen_K{K:02d}.json').read_text())
    designs = scr['designs']
    base_f = {int(d): f for d, f in items}
    anchors = sorted(set(round(f - 0.001, 9) for f in base_f.values()))
    # evaluate every design at every anchor
    caps = np.zeros((len(designs), len(anchors)), np.int64)
    for i, (th, a, b, cols) in enumerate(designs):
        c = math.cos(math.radians(th))
        s = math.sin(math.radians(th))
        for j, f in enumerate(anchors):
            cap, _, _ = B._best_grid(K + f, K, a, b, c, s, cols, E, steps)
            caps[i, j] = cap
    out = []
    for d, f in base_f.items():
        j = anchors.index(round(f - 0.001, 9))
        n = K * K + d
        best_i = int(np.argmax(caps[:, j]))
        best = int(caps[best_i, j])
        out.append(dict(K=K, d=d, n=n, base_f=float(f), anchor=float(anchors[j]),
                        best_cap=best, reached=bool(best >= n),
                        shortfall=int(n - best),
                        best_design=[float(designs[best_i][0]),
                                     int(designs[best_i][1]),
                                     int(designs[best_i][2]),
                                     int(designs[best_i][3])]))
    return K, out


def cmd_probe(args):
    ref = json.loads((CAND / 'refined_best.json').read_text())
    eq = [r for r in ref if r.get('gap', -1) > -0.001]
    by_k = {}
    for r in eq:
        by_k.setdefault(int(r['K']), []).append((int(r['d']), float(r['base_f'])))
    jobs = [(K, v, args.steps, args.E) for K, v in sorted(by_k.items())]
    print(f'[beat] {len(eq)} (K,d) over {len(jobs)} K values', flush=True)
    t0 = time.time()
    rows = []
    with ProcessPoolExecutor(max_workers=args.workers) as ex:
        for K, out in ex.map(_worker, jobs):
            rows.extend(out)
            print(f'[beat] K={K} done {time.time()-t0:.0f}s '
                  f'(reached {sum(1 for o in out if o["reached"])}/{len(out)})',
                  flush=True)
    rows.sort(key=lambda r: (r['shortfall'], r['K'], r['d']))
    OUT.write_text(json.dumps(dict(eps=0.001, steps=args.steps, E=args.E,
                                   seconds=time.time() - t0, rows=rows), indent=1))
    nr = sum(1 for r in rows if r['reached'])
    print(f'[beat] {len(rows)} anchors, reached below baseline: {nr}, '
          f'min shortfall {rows[0]["shortfall"] if rows else None}, '
          f'{time.time()-t0:.0f}s')
    for r in rows[:20]:
        print(f"  K={r['K']:2d} d={r['d']:2d} n={r['n']:3d} base_f={r['base_f']:.5f} "
              f"anchor={r['anchor']:.5f} best_cap={r['best_cap']} short={r['shortfall']}")


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    sub = ap.add_subparsers(dest='cmd', required=True)
    p = sub.add_parser('probe')
    p.add_argument('--workers', type=int, default=4)
    p.add_argument('--steps', type=int, default=10)
    p.add_argument('--E', type=int, default=4)
    p.set_defaults(func=cmd_probe)
    args = ap.parse_args(argv)
    args.func(args)


if __name__ == '__main__':
    main()
