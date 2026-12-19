"""Closed-form closure moves on a merged portfolio: monotone deletion and L-borders.

Both moves are pure geometry and were already part of the historical pipeline
(``_add_borders`` in ``algorithms/constructive/diagonal_strip.py``); this module
re-applies them to the new frontier after the fault-DP / LNS gains, because the
new layouts were not built with closure in mind.

- Deletion: dropping a boundary tile from a layout of n+1 yields n at a side no
  larger than before.
- L-border: a layout of n with side S can be put in a square of side
  S + w and the new bottom/left strips filled with upright tiles; the capacity
  becomes (floor(S)+w)^2 + (n - floor(S)^2).  Taking the first n' tiles of the
  filled layout gives n' < (floor(S)+w)^2 + excess at that side.

A candidate is kept only when core.certify_arrays accepts its decimal text.
"""
from __future__ import annotations

import argparse
import json
import math
from pathlib import Path

import numpy as np

from . import core

CLEARANCE_SCALE = 1.00000004
FRONTIER = core.COMPETITION / 'research' / 'frontier'
BASE = core.COMPETITION / 'submissions' / 'rectangular_core-score-22.793335259.csv'
OUT = FRONTIER / 'work' / 'closure'


def border_layout(seed, width):
    """Return the full border-filled layout (seed first, then border tiles)."""
    x, y, t = core.normalize(seed[:, 0], seed[:, 1], seed[:, 2])
    S = core.side(x, y, t)
    k = math.floor(S + 1e-9)
    start = max(S, k * CLEARANCE_SCALE) + (CLEARANCE_SCALE - 1.0)
    xs, ys, ts = [x], [y], [t]
    bx, by, bt = [], [], []
    for i in range(width):
        for j in range(k + width):
            bx.append(start + i * CLEARANCE_SCALE + 0.5)
            by.append(j * CLEARANCE_SCALE + 0.5)
            bt.append(0.0)
        for j in range(k):
            bx.append(j * CLEARANCE_SCALE + 0.5)
            by.append(start + i * CLEARANCE_SCALE + 0.5)
            bt.append(0.0)
    out = np.concatenate([np.stack([x, y, t], 1), np.stack([bx, by, bt], 1)], 0)
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--input', type=Path, default=BASE)
    ap.add_argument('--out', type=Path, default=OUT)
    ap.add_argument('--max-width', type=int, default=6)
    args = ap.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    layouts = core.load_submission(args.input)
    L = {n: core.side(*a.T) for n, a in layouts.items()}
    cands = {}

    # --- deletion: n from n+1, try a few boundary tiles for the cut --------
    for n in range(2, 1000):
        a = layouts[n + 1]
        x, y, t = a.T
        h = core.half_extent(t)
        S = L[n + 1]
        # try removing a tile that defines one of the four bounding sides, or the last tile
        sides = [int(np.argmin(x - h)), int(np.argmax(x + h)),
                 int(np.argmin(y - h)), int(np.argmax(y + h))]
        for i in sorted(set(sides + [n])):
            keep = np.ones(n + 1, bool)
            keep[i] = False
            L2 = core.side(x[keep], y[keep], t[keep])
            if L2 < L[n] - 1e-9 and (n not in cands or L2 < cands[n][0]):
                cands[n] = (L2, np.stack([x[keep], y[keep], t[keep]], 1), f'delete{i}')

    # --- L-border ---------------------------------------------------------
    for n in range(2, 1001):
        S = L[n]
        k = math.floor(S + 1e-9)
        excess = n - k * k
        if excess <= 0:
            continue
        for w in range(1, args.max_width + 1):
            ng = (k + w) ** 2
            if ng + 1 > 1000:
                break
            full = None
            for n2 in range(ng + 1, min(1000, ng + excess) + 1):
                cand_side_guess = S + w
                if cand_side_guess >= L[n2] - 1e-9:
                    continue
                if full is None:
                    full = border_layout(layouts[n], w)
                b = full[:n2]
                L2 = core.side(*b.T)
                if L2 < L[n2] - 1e-9 and (n2 not in cands or L2 < cands[n2][0]):
                    cands[n2] = (L2, b, f'border_w{w}_from{n}')

    # --- certify candidates ----------------------------------------------
    report = []
    for n in sorted(cands):
        L2, arr, how = cands[n]
        ok, cL, why = core.certify_arrays(*arr.T)
        if ok and cL < L[n] - 1e-9:
            np.save(args.out / f'n{n:04d}.npy', np.asarray(arr, float))
            report.append(dict(n=n, L0=L[n], L=cL, gain=(L[n] - cL) / math.sqrt(n), how=how))
            print(f"n={n:4d} {L[n]:.9f} -> {cL:.9f} gain {(L[n]-cL)/math.sqrt(n):.2e} [{how}]", flush=True)
    total = sum(r['gain'] for r in report)
    (args.out / 'report.json').write_text(json.dumps(
        dict(input=str(args.input), n_improved=len(report), gain=total, records=report), indent=1))
    print('closure improvements', len(report), 'gain', total)


if __name__ == '__main__':
    main()
