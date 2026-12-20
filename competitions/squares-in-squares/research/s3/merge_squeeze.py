"""S3 merge: replace the squeeze-improved n rows and keep all other rows verbatim.

Reads the current research-best CSV
``submissions/rectangular_core-score-22.691862509.csv`` and the certified
improved arrays from ``research/s3/work/squeeze_improved.npz`` (written by
``squeeze_sweep.py``); writes a new full CSV with only the improved puzzles'
rows replaced (``repr(float)`` text) and every other row byte-for-byte intact.
"""
from __future__ import annotations

import argparse
import csv
import math
from pathlib import Path

import numpy as np

from research.frontier import core

HERE = Path(__file__).resolve().parent
BASE = core.COMPETITION / 'submissions' / 'rectangular_core-score-22.691862509.csv'
NPZ = HERE / 'work' / 'squeeze_improved.npz'
OUT = core.COMPETITION / 'submissions' / 'rectangular_core-score-22.691817789.csv'
HEADER = ['id', 'n', 'square_id', 'x', 'y', 'angle']


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument('--base', type=Path, default=BASE)
    ap.add_argument('--npz', type=Path, default=NPZ)
    ap.add_argument('--out', type=Path, default=OUT)
    args = ap.parse_args(argv)

    z = np.load(args.npz)
    improved = {int(k[1:]): np.asarray(z[k], float) for k in z.files}

    with args.base.open(newline='') as fh:
        rows = list(csv.reader(fh))
    assert rows[0] == HEADER, rows[0]
    data = rows[1:]

    # Group original rows per n (they are in ascending n order).
    by_n = {}
    for r in data:
        n = int(r[1])
        by_n.setdefault(n, []).append(r)

    out_rows = []
    next_id = 0
    touched = 0
    for n in range(1, 1001):
        if n in improved:
            a = improved[n]
            assert a.shape == (n, 3), (n, a.shape)
            for i in range(n):
                out_rows.append([str(next_id), str(n), str(i),
                                 repr(float(a[i, 0])), repr(float(a[i, 1])),
                                 repr(float(a[i, 2]))])
                next_id += 1
            touched += 1
        else:
            for r in by_n[n]:
                assert next_id == int(r[0]), (next_id, r[0])
                out_rows.append(r)
                next_id += 1
    assert len(out_rows) == 500500, len(out_rows)
    assert touched == len(improved)

    args.out.parent.mkdir(parents=True, exist_ok=True)
    with args.out.open('w', newline='', encoding='utf-8') as fh:
        w = csv.writer(fh)
        w.writerow(HEADER)
        w.writerows(out_rows)

    # Score from the written CSV (pandas transport, same as load_submission).
    subs = core.load_submission(args.out)
    score = sum(core.side(*subs[n].T) / math.sqrt(n) - 1 for n in range(1, 1001))
    print(f'wrote {args.out} rows={len(out_rows)} replaced_n={touched}')
    print(f'score={score:.12f}')
    return score


if __name__ == '__main__':
    main()
