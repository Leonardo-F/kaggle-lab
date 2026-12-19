"""S2 direction C — builders/helpers for Mondrian v2 from our own layouts.

Only the in-repo donor CSV (``submissions/rectangular_core-score-22.691862509.csv``)
and the lead's bbox-only directory (``(count, w, h, src_n)``, no coordinates; now
rebuilt in-tree by :func:`build_catalog` under ``work/pieces_catalog.pkl``).  The
catalog is a *bbox directory only*: the
actual tiles are rebuilt from the own donor layouts with ``max_window_block``.

Key geometry helpers used by ``mondrian2_search.py``:

* ``block_from_catalog`` : rebuild a block (tiles) for a catalog bbox entry.
* ``overlap_unit_cells`` : SAT test of axis-aligned unit cells vs rotated tiles.
* ``free_lattice_cells`` : exact max number of upright unit squares on a common
  unit lattice that are disjoint from a given set of tiles.  This is the
  "max integer fill" used instead of S1's closed-form complement formula: it
  sees actual tile shapes, holes inside tight bboxes, and every lattice offset.
* ``place`` / ``pair_min_sep`` : placement and feasibility helpers.
"""
from __future__ import annotations

import math
from functools import lru_cache
from pathlib import Path

import numpy as np

from research.frontier import core
from research.s1 import common

CATALOG_PATH = Path(__file__).resolve().parent / 'work' / 'pieces_catalog.pkl'
PAD = 1e-3


def build_catalog(path=None):
    """Rebuild the bbox-only piece catalogue from the own donor CSV.

    The catalogue was originally produced by an ad-hoc scan under /tmp; this
    function reproduces it in-tree so the S2-C numbers can be re-run from a
    clean checkout (``work/pieces_catalog.pkl`` is rebuilt when missing).
    """
    import pickle

    subs = core.load_submission(common.BASELINE)
    out = []
    for n in range(8, 221):
        a = subs[n]
        x, y, t = a.T
        h = core.half_extent(t)
        for fx in (False, True):
            for fy in (False, True):
                xx = -x if fx else x
                yy = -y if fy else y
                xlo, xhi = xx - h, xx + h
                ylo, yhi = yy - h, yy + h
                dx0 = xlo.min()
                dy0 = ylo.min()
                xlo -= dx0; xhi -= dx0; ylo -= dy0; yhi -= dy0
                xs = np.unique(np.round(xhi, 9))
                ys = np.unique(np.round(yhi, 9))
                for X in xs:
                    m = xhi <= X + 1e-9
                    if m.sum() < 6:
                        continue
                    for Y in ys:
                        sel = m & (yhi <= Y + 1e-9)
                        c = int(sel.sum())
                        if c < 6:
                            continue
                        w = float(xhi[sel].max() - xlo[sel].min())
                        hh = float(yhi[sel].max() - ylo[sel].min())
                        if c > math.floor(w + 1e-8) * math.floor(hh + 1e-8):
                            out.append((c, round(w, 4), round(hh, 4), n))
    out_path = Path(path) if path is not None else CATALOG_PATH
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_bytes(pickle.dumps(out))
    return out


def load_catalog():
    """Return the (count, w, h, src_n) list from the bbox directory."""
    import pickle
    if not CATALOG_PATH.exists():
        return build_catalog()
    return pickle.loads(CATALOG_PATH.read_bytes())


def window_block(x, y, t, w, h):
    """Best w x h window (S1 ``max_window_block``; own implementation)."""
    hh = core.half_extent(t)
    xl, xh, yl, yh = x - hh, x + hh, y - hh, y + hh
    xc = np.concatenate([xh - w, xl])
    yc = np.concatenate([yh - h, yl])
    okx = ((xh[None, :] - w <= xc[:, None] + 1e-9) & (xl[None, :] >= xc[:, None] - 1e-9))
    oky = ((yh[None, :] - h <= yc[:, None] + 1e-9) & (yl[None, :] >= yc[:, None] - 1e-9))
    C = okx.astype(np.int32) @ oky.T.astype(np.int32)
    k = np.unravel_index(int(C.argmax()), C.shape)
    m = okx[k[0]] & oky[k[1]]
    bx = x[m] - xc[k[0]]
    by = y[m] - yc[k[1]]
    bx = bx - (bx - hh[m]).min()
    by = by - (by - hh[m]).min()
    bt = t[m].copy()
    bw = float((bx + hh[m]).max() - (bx - hh[m]).min())
    bh = float((by + hh[m]).max() - (by - hh[m]).min())
    return np.stack([bx, by, bt], axis=1), int(m.sum()), bw, bh


@lru_cache(maxsize=None)
def _block_cached(src, w, h):
    subs = core.load_submission(common.BASELINE)
    a, c, bw, bh = window_block(subs[src][:, 0], subs[src][:, 1], subs[src][:, 2],
                                float(w) + PAD, float(h) + PAD)
    return a, c, bw, bh


def block_from_catalog(src, w, h):
    """Rebuild the actual tiles for a catalog bbox ``(count, w, h, src)``.

    Returns ``(arr, count, bw, bh)``; ``arr`` is tight-bbox normalised.
    """
    return _block_cached(int(src), float(w), float(h))


def overlap_unit_cells(bx, by, bt, cx, cy):
    """SAT: axis-aligned unit cells at (cx, cy) versus rotated tiles."""
    H = core.half_extent(bt)
    c = np.cos(bt)[:, None]
    s = np.sin(bt)[:, None]
    X = cx[None, :] - bx[:, None]
    Y = cy[None, :] - by[:, None]
    ox = np.abs(X) - (H[:, None] + 0.5)
    oy = np.abs(Y) - (H[:, None] + 0.5)
    du = X * c + Y * s
    dv = -X * s + Y * c
    lim = 0.5 + H[:, None]
    return (ox < 0) & (oy < 0) & (np.abs(du) < lim) & (np.abs(dv) < lim)


def lattice_cells(S, ox, oy):
    """Centres of all unit lattice cells [ox+i,ox+i+1]x[oy+j,oy+j+1] in [0,S]^2."""
    ni = int(math.floor(S - ox + 1e-9))
    nj = int(math.floor(S - oy + 1e-9))
    if ni <= 0 or nj <= 0:
        return np.empty(0), np.empty(0)
    gx, gy = np.meshgrid(np.arange(ni) + ox + 0.5, np.arange(nj) + oy + 0.5)
    return gx.ravel(), gy.ravel()


def free_at(arr, S, ox, oy):
    """Free integer unit cells at one lattice offset (bool mask over centres)."""
    x, y, t = arr[:, 0], arr[:, 1], arr[:, 2]
    gx, gy = lattice_cells(S, ox, oy)
    if len(gx) == 0:
        return 0, gx, gy
    ok = ~overlap_unit_cells(x, y, t, gx, gy).any(axis=0)
    return int(ok.sum()), gx[ok], gy[ok]


def free_lattice_cells(arr, S, step=0.05, refine=True):
    """Max upright unit cells on a common lattice avoiding all tiles in ``arr``.

    Scans lattice offsets (ox, oy) in [0, 1)^2; every offset in one cell of the
    offset torus gives the same set up to translation, so [0,1)^2 covers all.
    ``refine`` zooms into the best coarse offset with a 10x finer grid.
    Returns ``(count, (ox, oy), free_centres_xy)``.
    """
    arr = np.asarray(arr, float)
    grid = np.arange(0.0, 1.0, step)
    best = (0, (0.0, 0.0), None)
    for ox in grid:
        for oy in grid:
            c, gx, gy = free_at(arr, S, float(ox), float(oy))
            if c > best[0]:
                best = (c, (float(ox), float(oy)), (gx, gy))
    if refine and best[0] > 0:
        ox0, oy0 = best[1]
        for ox in np.arange(ox0 - step, ox0 + step + 1e-12, step / 10.0):
            for oy in np.arange(oy0 - step, oy0 + step + 1e-12, step / 10.0):
                c, gx, gy = free_at(arr, S, float(ox) % 1.0, float(oy) % 1.0)
                if c > best[0]:
                    best = (c, (float(ox) % 1.0, float(oy) % 1.0), (gx, gy))
    return best


def place(arr, x0, y0):
    """Translate a block so its tight bbox lower-left is (x0, y0)."""
    out = np.array(arr, float, copy=True)
    out[:, 0] += x0
    out[:, 1] += y0
    return out


def pair_min_sep(a, b):
    """Worst SAT gap between two tile sets (negative => overlap)."""
    x = np.r_[a[:, 0], b[:, 0]]
    y = np.r_[a[:, 1], b[:, 1]]
    t = np.r_[a[:, 2], b[:, 2]]
    return float(core.min_sep(x, y, t))


def build_diamond7(theta=math.pi / 4.0, nx=7):
    """Own 7x7 45-degree diamond template (same family as S1 diamond7, n=49)."""
    i, j = np.meshgrid(np.arange(nx), np.arange(nx), indexing='ij')
    cx = i.ravel() - (nx - 1) / 2.0
    cy = j.ravel() - (nx - 1) / 2.0
    c, s = math.cos(theta), math.sin(theta)
    x = cx * c - cy * s
    y = cx * s + cy * c
    t = np.full(len(x), theta)
    x -= (x - core.half_extent(t)).min()
    y -= (y - core.half_extent(t)).min()
    return np.stack([x, y, t], axis=1)
