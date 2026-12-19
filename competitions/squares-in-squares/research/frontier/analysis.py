"""Gap diagnostics: our baseline vs. the public per-puzzle side snapshot.

The snapshot is reference only (no coordinates, no layouts); it is used to
rank target sizes and to measure our distance to the public frontier.  The
JSON file comes from the rendered table of inversion's Kaggle notebook
"squares-in-squares-per-puzzle-leaderboard" (last row dated 2026-12-16).
"""
from __future__ import annotations

import json
import math
from pathlib import Path

import numpy as np

from . import core

REFERENCE = Path(__file__).resolve().parent / 'reference' / 'per-puzzle-best-2026-12-16.json'
BASELINE = core.COMPETITION / 'submissions' / 'rectangular_core-score-22.793335259.csv'


def load_reference(path=REFERENCE):
    rows = json.loads(Path(path).read_text())
    return {int(r['n']): float(r['L_full']) for r in rows}


def load_baseline(path=BASELINE):
    out = core.load_submission(path)
    return out


def side_table(layouts):
    return {n: core.side(*a.T) for n, a in layouts.items()}


def gap_report(layouts=None, ref=None):
    if layouts is None:
        layouts = load_baseline()
    if ref is None:
        ref = load_reference()
    L = side_table(layouts)
    rows = []
    for n in range(1, 1001):
        k = math.isqrt(n)
        tgt = ref.get(n)
        rows.append(dict(
            n=n, k=k, d=n - k * k, L=L[n], f=L[n] - k,
            target=tgt, target_f=(tgt - k) if tgt else None,
            gap=(tgt - L[n]) if tgt else None,
            gain=((L[n] - tgt) / math.sqrt(n)) if tgt and tgt < L[n] else 0.0,
        ))
    return rows


def summary(rows):
    total = sum(r['L'] / math.sqrt(r['n']) - 1 for r in rows)
    out = {'score': total, 'n_targets': sum(r['target'] is not None for r in rows)}
    out['gain_if_match_all'] = sum(r['gain'] for r in rows)
    out['improved_targets'] = sum(1 for r in rows if r['gap'] and r['gap'] < -1e-9)
    for lo, hi in ((1, 100), (101, 324), (325, 576), (577, 1000)):
        sub = [r for r in rows if lo <= r['n'] <= hi]
        out[f'gap_{lo}_{hi}'] = sum(r['gain'] for r in sub)
    out['grid_count'] = sum(1 for r in rows if abs(r['f'] - (math.ceil(math.sqrt(r['n'])) - r['k'])) < 1e-7)
    return out


def main():
    rows = gap_report()
    s = summary(rows)
    print(json.dumps(s, indent=1))
    tops = sorted(rows, key=lambda r: -r['gain'])[:20]
    for r in tops:
        print(f"n={r['n']:4d} k={r['k']:2d} d={r['d']:3d} L={r['L']:.6f} target={r['target']:.6f} gain={r['gain']:.5f}")


if __name__ == '__main__':
    main()
