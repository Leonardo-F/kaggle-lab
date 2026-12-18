"""Shared geometry, CSV transport and official certification for the frontier study.

Everything here works on float64 arrays ``(x, y, angle)``.  A layout is only
called *certified* after the unchanged official v20 metric accepted the exact
``repr(float)`` decimal text that would be written to a submission.
"""
from __future__ import annotations

import hashlib
import math
from pathlib import Path
import sys

import numpy as np

COMPETITION = Path(__file__).resolve().parents[2]
if str(COMPETITION) not in sys.path:
    sys.path.insert(0, str(COMPETITION))

CSV_COLUMNS = ('id', 'n', 'square_id', 'x', 'y', 'angle')


# ---------------------------------------------------------------------------
# Basic geometry (pure numpy, cheap enough for bookkeeping)
# ---------------------------------------------------------------------------

def half_extent(t):
    t = np.asarray(t)
    return 0.5 * (np.abs(np.cos(t)) + np.abs(np.sin(t)))


def side(x, y, t):
    h = half_extent(t)
    return float(max((x + h).max() - (x - h).min(), (y + h).max() - (y - h).min()))


def normalize(x, y, t):
    """Translate so the tile bounding box starts at (0, 0)."""
    x = np.asarray(x, float).copy()
    y = np.asarray(y, float).copy()
    t = np.asarray(t, float).copy()
    h = half_extent(t)
    x -= (x - h).min()
    y -= (y - h).min()
    return x, y, t


def box_center_normalize(x, y, t):
    """Centre the bounding box on the origin; keeps side unchanged."""
    x = np.asarray(x, float).copy()
    y = np.asarray(y, float).copy()
    t = np.asarray(t, float).copy()
    h = half_extent(t)
    x -= 0.5 * ((x + h).max() + (x - h).min())
    y -= 0.5 * ((y + h).max() + (y - h).min())
    return x, y, t


def half_extent_derivative(t):
    """d/dt of half_extent, defined almost everywhere."""
    return 0.5 * (-np.sign(np.cos(t)) * np.sin(t) + np.sign(np.sin(t)) * np.cos(t))


# ---------------------------------------------------------------------------
# CSV transport
# ---------------------------------------------------------------------------

def load_submission(path):
    """Return ``{n: float64 array (n, 3)}`` for every puzzle in the CSV."""
    import pandas as pd

    cols = {n: [] for n in ()}
    df = pd.read_csv(path)
    out = {}
    for n, g in df.groupby('n', sort=True):
        g = g.sort_values('square_id')
        arr = np.empty((len(g), 3), dtype=np.float64)
        arr[:, 0] = g['x'].to_numpy(float)
        arr[:, 1] = g['y'].to_numpy(float)
        arr[:, 2] = g['angle'].to_numpy(float)
        out[int(n)] = arr
    return out


def write_submission(path, layouts):
    """Write a full or partial submission with ``repr(float)`` coordinates."""
    import csv

    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    rows = 0
    with path.open('w', newline='', encoding='utf-8') as fh:
        w = csv.writer(fh)
        w.writerow(CSV_COLUMNS)
        for n in sorted(layouts):
            a = layouts[n]
            assert a.shape == (n, 3), (n, a.shape)
            for i in range(n):
                w.writerow((rows, n, i, repr(float(a[i, 0])), repr(float(a[i, 1])), repr(float(a[i, 2]))))
                rows += 1
    return rows


def array_hash(a):
    return hashlib.sha256(np.ascontiguousarray(a.astype(np.float64)).tobytes()).hexdigest()[:16]


# ---------------------------------------------------------------------------
# Fast float triage
# ---------------------------------------------------------------------------

import numba as nb  # noqa: E402

TRIAGE_TOL = -1e-11  # overlap deeper than this is a hard fail


@nb.njit(cache=True)
def _min_sep(x, y, t):
    n = x.shape[0]
    c = np.cos(t)
    s = np.sin(t)
    worst = 1e300
    for i in range(n):
        for j in range(i + 1, n):
            dx = x[j] - x[i]
            dy = y[j] - y[i]
            if dx * dx + dy * dy >= 2.0:
                continue
            best = -1e300
            for k in range(4):
                if k == 0:
                    ax = c[i]; ay = s[i]
                elif k == 1:
                    ax = -s[i]; ay = c[i]
                elif k == 2:
                    ax = c[j]; ay = s[j]
                else:
                    ax = -s[j]; ay = c[j]
                ri = 0.5 * (abs(ax * c[i] + ay * s[i]) + abs(-ax * s[i] + ay * c[i]))
                rj = 0.5 * (abs(ax * c[j] + ay * s[j]) + abs(-ax * s[j] + ay * c[j]))
                g = abs(ax * dx + ay * dy) - ri - rj
                if g > best:
                    best = g
            if best < worst:
                worst = best
    return worst


def min_sep(x, y, t):
    """Minimum over close pairs of the best SAT-axis gap (negative = overlap)."""
    return float(_min_sep(np.asarray(x, float), np.asarray(y, float), np.asarray(t, float)))


def min_wall(x, y, t):
    """Minimum slack between any tile and its bounding square (negative = outside)."""
    x = np.asarray(x, float); y = np.asarray(y, float); t = np.asarray(t, float)
    h = half_extent(t)
    xlo = (x - h).min(); xhi = (x + h).max()
    ylo = (y - h).min(); yhi = (y + h).max()
    S = max(xhi - xlo, yhi - ylo)
    return float(min((x - h).min() - xlo, xhi - (x + h).max(),
                     (y - h).min() - ylo, yhi - (y + h).max(),
                     S - (xhi - xlo), S - (yhi - ylo)))


def triage_ok(x, y, t, tol=TRIAGE_TOL):
    """Fast necessary-condition filter before paying for official certification.

    Wall slack is zero by construction for the tiles that define the bounding
    square, so only pairwise overlap matters for acceptance.
    """
    return min_sep(x, y, t) >= tol


# ---------------------------------------------------------------------------
# Official v20 certification (one puzzle)
# ---------------------------------------------------------------------------

_METRIC = None


def official_metric():
    global _METRIC
    if _METRIC is None:
        from algorithms.validation.official import official_metric as _om

        _METRIC = _om()
    return _METRIC


def certify_arrays(x, y, t):
    """Return ``(ok, L, reason)`` from the unchanged official v20 metric.

    Coordinates are serialised exactly as a submission would carry them
    (``repr(float)``), so an accepted result certifies that decimal text.
    """
    n = len(x)
    metric = official_metric()
    rows = [dict(n=str(n), square_id=str(i), x=repr(float(x[i])),
                 y=repr(float(y[i])), angle=repr(float(t[i]))) for i in range(n)]
    _, score, Ltxt, why = metric.evaluate_single_puzzle(n, rows)
    ok = Ltxt is not None and why == 'ok'
    return ok, (float(Ltxt) if ok else float('nan')), why


def score_arrays(layouts):
    """Float score using the same L definition as the metric (validated input)."""
    return sum(side(*layouts[n].T) / math.sqrt(n) - 1.0 for n in layouts)


# ---------------------------------------------------------------------------
# Candidate bookkeeping
# ---------------------------------------------------------------------------

class CandidateStore:
    """Append-only candidate archive: one .npy per (n, tag) with metadata jsonl."""

    def __init__(self, root):
        self.root = Path(root)
        self.root.mkdir(parents=True, exist_ok=True)
        self.meta_path = self.root / 'candidates.jsonl'

    def add(self, n, arr, tag, L=None, source=''):
        arr = np.asarray(arr, float)
        if arr.shape != (n, 3):
            raise ValueError(f'bad shape {arr.shape} for n={n}')
        if L is None:
            L = side(arr[:, 0], arr[:, 1], arr[:, 2])
        digest = array_hash(arr)
        path = self.root / f'n{n:04d}__{tag}__{digest}.npy'
        np.save(path, arr)
        rec = dict(n=int(n), tag=tag, hash=digest, L=float(L), source=source, path=str(path))
        with self.meta_path.open('a') as fh:
            fh.write(__import__('json').dumps(rec) + '\n')
        return rec
