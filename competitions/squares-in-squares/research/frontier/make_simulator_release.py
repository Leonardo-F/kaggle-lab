"""Dilate contact-clearance to a simulator-compatible release.

The offline JS studio (``simulator/packing-core.js``) conservatively treats a
rotated contact whose SAT gap is <= 1e-9 as *undecidable* and refuses to export
it.  The official v20 interval metric does accept exact/tight contacts, so the
research-optimal CSV can be 466/1000 "invalid" for the JS studio.

This script does NOT relax the JS tolerance.  It dilates the centres of only
those layouts whose minimum pair gap is <= 2e-9 about their centroid
(``squeeze.finalize(tol=2e-9)``), then writes a CSV whose every puzzle is
accepted by both the simulator and (to be re-certified) the official metric.
The measured cost is ~2.3e-6 total score.
"""
from __future__ import annotations

import argparse
import json
import math
from pathlib import Path

import numpy as np

from . import core
from .squeeze import finalize

ROUND4 = core.COMPETITION / 'research' / 'frontier' / 'round4' / 'merged_round4.csv'
OUT = core.COMPETITION / 'research' / 'frontier' / 'round4' / 'merged_round4_sim.csv'


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--input', type=Path, default=ROUND4)
    ap.add_argument('--output', type=Path, default=OUT)
    ap.add_argument('--tol', type=float, default=2e-9)
    args = ap.parse_args()
    layouts = core.load_submission(args.input)
    out = {}
    changed = []
    for n in range(1, 1001):
        a = layouts[n]
        x, y, t = a.T
        if core.min_sep(x, y, t) <= args.tol:
            L, fx, fy, ft, ok = finalize(x, y, t, tol=args.tol)
            if not ok:
                raise SystemExit(f'finalize failed at n={n}')
            out[n] = np.stack([fx, fy, ft], 1)
            changed.append(n)
        else:
            out[n] = a
    core.write_submission(args.output, out)
    s0 = sum(core.side(*layouts[n].T) / math.sqrt(n) - 1 for n in range(1, 1001))
    s1 = sum(core.side(*out[n].T) / math.sqrt(n) - 1 for n in range(1, 1001))
    report = dict(input=str(args.input), output=str(args.output), tol=args.tol,
                  changed=len(changed), score_before=s0, score_after=s1, loss=s1 - s0)
    args.output.with_suffix('.report.json').write_text(json.dumps(report, indent=1))
    print(json.dumps(report, indent=1))


if __name__ == '__main__':
    main()
