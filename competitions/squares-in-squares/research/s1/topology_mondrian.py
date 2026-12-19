"""S1 arm B — Mondrian-style composition search from our own donor layouts.

Only the in-repo donor CSV ``submissions/rectangular_core-score-22.691862509.csv``
is read (never public coordinates, never holdout 209/239).  The module rebuilds
the three *new-topology* compositions explored for n=131 and runs the protocol
postprocessing ``common.shared_polish`` (squeeze -> finalize -> official v20).

Templates (all deterministic; all give exactly 131 tiles):

1. ``diamond7``      : 7x7 45-degree diamond (49 tiles, bbox 9.8995) + 84
                       axis-aligned unit cells on the integer lattice around it
                       (total 133 at S=12) -> drop 2 cells.
2. ``block174``      : the tight 10x10 sub-block with 89 tiles found inside the
                       own n=174 layout, placed top-right at [2,12]^2, plus the
                       L-shaped 44-cell unit grid (total 133 at S=12) -> drop 2.
3. ``complement150`` : two own sub-blocks placed at opposite corners of a
                       12x12 box, remainder filled with integer unit cells:
                       A = 6x4 block (23 tiles, from n=150 window 6.99x4.0),
                       B = 5x8 block (40 tiles, from n=149 window 5.0x8.0),
                       fill = floor(6)*floor(8) + floor(5)*floor(4) = 68
                       -> 23+40+68 = 131 at S=12.

All three are feasible at S=12 but ``squeeze`` cannot move them below 12.0
(they are contact-locked at 12); details are in ``work/mondrian_notes.md``.

Usage (from ``competitions/squares-in-squares``)::

    OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 ../../.venv/bin/python \
        -m research.s1.topology_mondrian

writes ``research/s1/results/mondrian_dev.json`` and the raw arrays under
``research/s1/work/mondrian_raw_*.npy``.
"""
from __future__ import annotations

import argparse
import math
import time
from pathlib import Path

import numpy as np

from research.frontier import core
from research.s1 import common

WORK = common.WORK_DIR
RESULTS = common.S1_DIR / 'results'
DONOR_CSV = common.BASELINE


# ---------------------------------------------------------------------------
# geometry helpers
# ---------------------------------------------------------------------------

def diamond_centers(nx, theta=math.pi / 4.0):
    """nx*nx unit squares rotated by theta (centres at the lattice points)."""
    i, j = np.meshgrid(np.arange(nx), np.arange(nx), indexing='ij')
    cx = i.ravel() - (nx - 1) / 2.0
    cy = j.ravel() - (nx - 1) / 2.0
    c, s = math.cos(theta), math.sin(theta)
    x = cx * c - cy * s
    y = cx * s + cy * c
    t = np.full(len(x), theta)
    x -= (x - core.half_extent(t)).min()
    y -= (y - core.half_extent(t)).min()
    return x, y, t


def overlap_unit_cells(bx, by, bt, cx, cy):
    """SAT test: axis-aligned unit cells (cx,cy) versus rotated tiles."""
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


def max_window_block(x, y, t, w, h):
    """Return the subset of tiles fully inside the best w x h window.

    Candidate window lower-left corners are tile edges (xl_i, yl_i and
    xh_i-w, yh_i-h); the count is the number of tiles the window fully
    contains.  The returned block is renormalised so its tight bbox starts at
    (0, 0); ``bbw, bbh`` are the tight bbox extents and ``x0, y0`` the window.
    """
    hh = core.half_extent(t)
    xl, xh, yl, yh = x - hh, x + hh, y - hh, y + hh
    xc = np.concatenate([xh - w, xl])
    yc = np.concatenate([yh - h, yl])
    okx = ((xh[None, :] - w <= xc[:, None] + 1e-9) & (xl[None, :] >= xc[:, None] - 1e-9))
    oky = ((yh[None, :] - h <= yc[:, None] + 1e-9) & (yl[None, :] >= yc[:, None] - 1e-9))
    C = okx.astype(np.int32) @ oky.T.astype(np.int32)
    k = np.unravel_index(int(C.argmax()), C.shape)
    m = okx[k[0]] & oky[k[1]]
    x0, y0 = float(xc[k[0]]), float(yc[k[1]])
    bx = x[m] - x0
    by = y[m] - y0
    bx = bx - (bx - hh[m]).min()
    by = by - (by - hh[m]).min()
    return bx, by, t[m].copy(), float((x[m] + hh[m]).max() - (x[m] - hh[m]).min()), \
        float((y[m] + hh[m]).max() - (y[m] - hh[m]).min()), int(C.max()), (x0, y0)


# ---------------------------------------------------------------------------
# template 1: 7x7 45-degree diamond + integer-lattice cell fill (n=131)
# ---------------------------------------------------------------------------

def build_diamond7(drop=(0, 1)):
    """7x7 diamond + 84 unit cells at S=12 -> drop ``len(drop)`` cells -> n=131."""
    x, y, t = diamond_centers(7)
    S = 12.0
    # centre the diamond bbox in the 12x12 box (offset found by scan:
    # ox=0 flush left, oy=(12-7*sqrt(2))/2)
    W = float((x + core.half_extent(t)).max() - (x - core.half_extent(t)).min())
    x = x + 0.0
    y = y + (S - W) / 2.0
    ii, jj = np.meshgrid(np.arange(0, 12), np.arange(0, 12), indexing='ij')
    cx = ii.ravel() + 0.5
    cy = jj.ravel() + 0.5
    ok = ~overlap_unit_cells(x, y, t, cx, cy).any(axis=0)
    gx, gy = cx[ok], cy[ok]
    fx = np.concatenate([x, gx])
    fy = np.concatenate([y, gy])
    ft = np.concatenate([t, np.zeros(len(gx))])
    keep = np.ones(len(fx), dtype=bool)
    keep[len(x) + np.asarray(drop, dtype=int)] = False
    fx, fy, ft = fx[keep], fy[keep], ft[keep]
    cfg = dict(template='diamond7', diamond=7, fill_cells=int(len(gx)),
               n_dropped=len(drop), drop=tuple(int(d) for d in drop), S=12.0)
    return fx, fy, ft, cfg


# ---------------------------------------------------------------------------
# template 2: n=174 tight 10x10 sub-block (89 tiles) + L-shaped unit grid
# ---------------------------------------------------------------------------

def build_block174(drop_cells=(0, 1)):
    """89-tile 10x10 block of n=174 at [2,12]^2 + 44 L-grid cells -> 131."""
    subs = core.load_submission(DONOR_CSV)
    a = subs[174]
    x, y, t = a[:, 0], a[:, 1], a[:, 2]
    bx, by, bt, bbw, bbh, cnt, (x0, y0) = max_window_block(x, y, t, 10.0, 10.0)
    assert cnt == 89 and abs(bbw - 10.0) < 1e-6 and abs(bbh - 10.0) < 1e-6, (cnt, bbw, bbh)
    bx = bx + 2.0
    by = by + 2.0
    cells = [(i + 0.5, j + 0.5) for i in range(12) for j in range(12)
             if not (i >= 2 and j >= 2)]
    cells = [c for k, c in enumerate(cells) if k not in set(drop_cells)]
    gx = np.array([c[0] for c in cells])
    gy = np.array([c[1] for c in cells])
    gt = np.zeros(len(gx))
    fx = np.concatenate([bx, gx])
    fy = np.concatenate([by, gy])
    ft = np.concatenate([bt, gt])
    cfg = dict(template='block174', src_n=174, window=(x0, y0, 10.0, 10.0),
               block_tiles=89, source_window_found=(round(x0, 6), round(y0, 6)),
               drop_cells=tuple(int(d) for d in drop_cells), S=12.0)
    return fx, fy, ft, cfg


# ---------------------------------------------------------------------------
# template 3: two own sub-blocks in opposite corners, complement unit fill
# ---------------------------------------------------------------------------

def _complement_two_blocks(subs, nA, wA, hA, nB, wB, hB):
    ax, ay, at, abw, abh, ac, _ = max_window_block(*subs[nA].T, wA, hA)
    bx, by, bt, bbw, bbh, bc, _ = max_window_block(*subs[nB].T, wB, hB)
    S = max(abw + bbw, abh + bbh)
    gx, gy = [], []
    for i in range(int(math.floor(abw + 1e-9))):
        for j in range(int(math.floor(S - abh + 1e-9))):
            gx.append(i + 0.5)
            gy.append(abh + j + 0.5)
    for i in range(int(math.floor(S - abw + 1e-9))):
        for j in range(int(math.floor(S - bbh + 1e-9))):
            gx.append(abw + i + 0.5)
            gy.append(j + 0.5)
    gx = np.array(gx)
    gy = np.array(gy)
    gt = np.zeros(len(gx))
    # A bottom-left; B top-right (shrink its bbox to the tight extent)
    bx = bx + (S - bbw)
    by = by + (S - bbh)
    fx = np.concatenate([ax, bx, gx])
    fy = np.concatenate([ay, by, gy])
    ft = np.concatenate([at, bt, gt])
    cfg = dict(template='complement_two_blocks', src_n=(int(nA), int(nB)),
               blockA=dict(n=int(ac), bbox=(round(abw, 4), round(abh, 4))),
               blockB=dict(n=int(bc), bbox=(round(bbw, 4), round(bbh, 4))),
               fill_cells=int(len(gx)), S=float(S))
    return fx, fy, ft, cfg


def build_complement150():
    """n=150 6x4 corner block (23) + n=149 5x8 corner block (40) + 68 cells = 131."""
    subs = core.load_submission(DONOR_CSV)
    return _complement_two_blocks(subs, 150, 6.99, 4.0, 149, 5.0, 8.0)


# ---------------------------------------------------------------------------
# candidate evaluation under the protocol postprocessing
# ---------------------------------------------------------------------------

def evaluate(name, x, y, t, cfg, L0, n=131):
    """Run ``common.shared_polish`` and return the JSON record."""
    x = np.asarray(x, float)
    y = np.asarray(y, float)
    t = np.asarray(t, float)
    assert len(x) == n == len(y) == len(t), (len(x), n)
    t0 = time.time()
    raw_hash = common.layout_hash(np.stack([x, y, t], axis=1))
    L_raw = float(core.side(x, y, t))
    min_sep_raw = float(core.min_sep(x, y, t))
    rec = common.shared_polish(x, y, t)
    final_arr = rec.pop('_final_arr', None)
    out = dict(n=n, candidate=name, config=cfg,
               raw_hash=raw_hash,
               min_sep_raw=min_sep_raw,
               eval_elapsed_s=round(time.time() - t0, 3))
    out.update(rec)
    out['L_raw'] = L_raw
    common.classify(out, L0)
    if final_arr is not None and out.get('certified'):
        out['final_hash'] = common.layout_hash(final_arr)
    return out, final_arr


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument('--out', default=str(RESULTS / 'mondrian_dev.json'))
    ap.add_argument('--work', default=str(WORK))
    args = ap.parse_args(argv)
    work = Path(args.work)
    work.mkdir(parents=True, exist_ok=True)
    results = Path(args.out)
    results.parent.mkdir(parents=True, exist_ok=True)

    subs = core.load_submission(DONOR_CSV)
    donor = subs[131]
    L0 = float(core.side(donor[:, 0], donor[:, 1], donor[:, 2]))
    donor_hash = common.layout_hash(donor)
    assert abs(L0 - 12.0) < 1e-12

    builders = [
        ('diamond7', build_diamond7),
        ('block174', build_block174),
        ('complement150_149', build_complement150),
    ]
    cands = []
    for name, builder in builders:
        x, y, t, cfg = builder()
        rec, arr = evaluate(name, x, y, t, cfg, L0)
        rec['raw_npy'] = None
        try:
            p = work / f'mondrian_raw_{name}.npy'
            np.save(p, np.stack([x, y, t], axis=1))
            rec['raw_npy'] = str(p.relative_to(common.COMPETITION))
        except Exception:
            pass
        cands.append(rec)
        print(f"{name}: L_raw={rec['L_raw']:.9f} L_polished={rec['L_polished']:.9f} "
              f"certified={rec['certified']} L_certified={rec['L_certified']} "
              f"improved={rec['improved_certified']} ({rec['eval_elapsed_s']}s)", flush=True)

    payload = dict(
        arm='B', direction='mondrian_composition', n=131,
        L0=L0, donor_sha256=common.sha256_file(DONOR_CSV), donor_layout_hash=donor_hash,
        protocol=dict(shared_polish_kw=common.POLISH_KW, finalize_tol=common.FINALIZE_TOL,
                      budget_s=common.BUDGET_S),
        candidates=cands,
        best=min(cands, key=lambda r: r['L_raw']),
        improved_certified=any(r['improved_certified'] for r in cands),
        verdict=('no certified L<L0 candidate' if not any(r['improved_certified'] for r in cands)
                 else 'certified improvement found'),
        n155=dict(status='not explored (time); same templates not run on 155'),
        negative_results=[
            'squeeze of every S=12 composition returns S=12.000000 (contact-locked); '
            'starts scaled to 12.27/12.46 also converge back to 12.000000',
            'n=124..130 scaled to side ~12: no empty axis-aligned unit cell over a 50x50 '
            'offset scan; n=130 at its own L: no tilted unit square over 37 angles x 0.06 grid',
            'pure complement diagonal template over the pieces catalog: best total 130 (S<12); '
            'with S=12 exactly only 131-tile compositions (e.g. complement150_149) are reachable',
            'integer-bbox corner sub-blocks of rotated donors are all pure unit grids (density 1.0)',
        ],
    )
    common.write_json(results, payload)
    print('wrote', results)
    return payload


if __name__ == '__main__':
    main()
