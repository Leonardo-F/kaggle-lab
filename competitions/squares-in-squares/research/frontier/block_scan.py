"""General-angle tilted-block analytic capacity scan for n = K^2 + d.

Model (an independent re-implementation of the public "block/diamond analytic
scan" idea, written from the geometric description; no public coordinates or
result data are read):

  * box [0, S]^2; K upright unit-height row bands.
  * band j has bottom ``y0_j = j + f*q_j/E`` where f = S - K and
    ``0 <= q_0 <= q_1 <= ... <= q_{K-1} <= E`` (non-decreasing row-offset DP).
  * one a x b rectangle, rotated by theta, has its four corners
        (px, py), (px+a c, py+a s), (px+a c - b s, py+a s + b c), (px - b s, py + b c)
    i.e. side a along u=(c,s), side b along v=(-s,c); its bbox is
    [px - b s, px + a c] x [py, py + a s + b c].
  * for band [y0, y0+1]: if the block misses the band the row holds floor(W)
    upright squares; otherwise it holds floor(lo) on the left and
    floor(W - hi) on the right, where [lo, hi] is the block's x-extent in the
    band and W = S - cols.  ``cols`` full upright columns sit at the right
    ([W, S]) and contribute cols*K squares.
  * capacity = a*b + cols*K + sum_j band_count.

``min_side`` bisects on S for a target n; ``screen`` evaluates a design at a
small list of f anchors so every d in 1..30 can be ranked at once without a
separate bisection per (design, d); ``refine`` bisects the top designs.

Run from ``competitions/squares-in-squares``::

    ../../.venv/bin/python -m research.frontier.block_scan probe --k 23 --d 16 \
        --a 14 --b 14 --theta 45 --cols 1 --steps 60 --E 12
    ../../.venv/bin/python -m research.frontier.block_scan screen ...
    ../../.venv/bin/python -m research.frontier.block_scan refine ...
"""
from __future__ import annotations

import argparse
import json
import math
import time
from pathlib import Path

import numba as nb
import numpy as np

NEG = -1_000_000
FTOL = 1e-12


# ---------------------------------------------------------------------------
# geometry kernels
# ---------------------------------------------------------------------------

@nb.njit(cache=True)
def _band_extent(vx, vy, y0, y1):
    """x-extent of a convex 4-gon inside the horizontal band [y0, y1]."""
    lo = 1e18
    hi = -1e18
    hit = False
    for i in range(4):
        if vy[i] >= y0 and vy[i] <= y1:
            if vx[i] < lo:
                lo = vx[i]
            if vx[i] > hi:
                hi = vx[i]
            hit = True
        j = (i + 1) % 4
        for yc in (y0, y1):
            if (vy[i] - yc) * (vy[j] - yc) < 0.0:
                t = (yc - vy[i]) / (vy[j] - vy[i])
                xc = vx[i] + t * (vx[j] - vx[i])
                if xc < lo:
                    lo = xc
                if xc > hi:
                    hi = xc
                hit = True
    return hit, lo, hi


@nb.njit(cache=True)
def _fill_counts(S, K, a, b, c, s, cols, E, px, py, cnt):
    """Fill cnt[K, E+1] with upright squares per (row, q) for one placement."""
    W = S - cols
    f = S - K
    vx = np.empty(4)
    vy = np.empty(4)
    vx[0] = px
    vy[0] = py
    vx[1] = px + a * c
    vy[1] = py + a * s
    vx[2] = px + a * c - b * s
    vy[2] = py + a * s + b * c
    vx[3] = px - b * s
    vy[3] = py + b * c
    for j in range(K):
        for q in range(E + 1):
            y0 = j + f * q / E
            hit, lo, hi = _band_extent(vx, vy, y0, y0 + 1.0)
            if not hit:
                cnt[j, q] = int(math.floor(W + FTOL))
            elif lo < -FTOL or hi > W + FTOL:
                cnt[j, q] = NEG
            else:
                cnt[j, q] = int(math.floor(lo + FTOL)) + int(math.floor(W - hi + FTOL))


@nb.njit(cache=True)
def _dp_best(cnt, E):
    """Max total count over non-decreasing q offsets (no backtracking)."""
    K = cnt.shape[0]
    best = cnt[0].copy()
    nbv = np.empty(E + 1, np.int64)
    for j in range(1, K):
        run = NEG
        for q in range(E + 1):
            bq = best[q]
            if bq > run:
                run = bq
            nbv[q] = run + cnt[j, q]
        for q in range(E + 1):
            best[q] = nbv[q]
    return best.max()


@nb.njit(cache=True)
def _best_grid(S, K, a, b, c, s, cols, E, steps):
    """Best (capacity, px, py) over a steps x steps placement grid.

    Capacity includes the a*b block and the cols*K right columns.
    """
    W = S - cols
    bw = a * c + b * s
    bh = a * s + b * c
    wx = W - bw
    wy = S - bh
    if wx < -FTOL or wy < -FTOL:
        return -1, 0.0, 0.0
    if wx < 0.0:
        wx = 0.0
    if wy < 0.0:
        wy = 0.0
    cnt = np.empty((K, E + 1), np.int64)
    best = -1
    bpx = 0.0
    bpy = 0.0
    for i in range(steps + 1):
        px = b * s + wx * i / steps
        for k in range(steps + 1):
            py = wy * k / steps
            _fill_counts(S, K, a, b, c, s, cols, E, px, py, cnt)
            v = _dp_best(cnt, E)
            if v > best:
                best = v
                bpx = px
                bpy = py
    return best + a * b + cols * K, bpx, bpy


@nb.njit(cache=True)
def _best_cap_at(S, K, a, b, c, s, cols, E, px, py):
    """Capacity for one explicit placement."""
    cnt = np.empty((K, E + 1), np.int64)
    _fill_counts(S, K, a, b, c, s, cols, E, px, py, cnt)
    return _dp_best(cnt, E) + a * b + cols * K


@nb.njit(cache=True)
def _rows_backtrack(S, K, a, b, c, s, cols, E, px, py):
    """Return (best_count, qs, lo[K], hi[K], hit[K]) at one placement."""
    W = S - cols
    f = S - K
    vx = np.empty(4)
    vy = np.empty(4)
    vx[0] = px
    vy[0] = py
    vx[1] = px + a * c
    vy[1] = py + a * s
    vx[2] = px + a * c - b * s
    vy[2] = py + a * s + b * c
    vx[3] = px - b * s
    vy[3] = py + b * c
    cnt = np.empty((K, E + 1), np.int64)
    lo_out = np.empty((K, E + 1), np.float64)
    hi_out = np.empty((K, E + 1), np.float64)
    hit_out = np.zeros((K, E + 1), np.int64)
    for j in range(K):
        for q in range(E + 1):
            y0 = j + f * q / E
            hit, lo, hi = _band_extent(vx, vy, y0, y0 + 1.0)
            lo_out[j, q] = lo
            hi_out[j, q] = hi
            hit_out[j, q] = 1 if hit else 0
            if not hit:
                cnt[j, q] = int(math.floor(W + FTOL))
            elif lo < -FTOL or hi > W + FTOL:
                cnt[j, q] = NEG
            else:
                cnt[j, q] = int(math.floor(lo + FTOL)) + int(math.floor(W - hi + FTOL))
    # DP with backtracking
    best = cnt[0].copy()
    arg = np.zeros((K, E + 1), np.int64)
    nbv = np.empty(E + 1, np.int64)
    for j in range(1, K):
        run = NEG
        ri = 0
        for q in range(E + 1):
            if best[q] > run:
                run = best[q]
                ri = q
            nbv[q] = run + cnt[j, q]
            arg[j, q] = ri
        for q in range(E + 1):
            best[q] = nbv[q]
    q_end = 0
    bval = best[0]
    for q in range(1, E + 1):
        if best[q] > bval:
            bval = best[q]
            q_end = q
    qs = np.empty(K, np.int64)
    qs[K - 1] = q_end
    for j in range(K - 1, 0, -1):
        qs[j - 1] = arg[j, qs[j]]
    return bval, qs, lo_out, hi_out, hit_out


# ---------------------------------------------------------------------------
# pure-python helpers
# ---------------------------------------------------------------------------

def _cs(theta_deg):
    th = math.radians(theta_deg)
    return math.cos(th), math.sin(th)


def feasible_dims(K, theta_deg, fmax=0.999):
    """All ordered (a, b) whose rotated bbox fits in [0, K+fmax]^2."""
    c, s = _cs(theta_deg)
    lim = K + fmax
    out = []
    # bbox width = a c + b s, height = a s + b c
    amax = int(math.floor(lim / c)) if c > 0 else 0
    for a in range(1, amax + 1):
        bmax = int(math.floor((lim - a * c) / s)) if s > 0 else 0
        bmax = min(bmax, int(math.floor((lim - a * s) / c)))
        for b in range(1, bmax + 1):
            if a * c + b * s <= lim + 1e-12 and a * s + b * c <= lim + 1e-12:
                out.append((a, b))
    return out


def min_side(K, d, a, b, theta_deg, cols, steps=32, E=8,
             f_lo=0.40, f_hi=0.999, iters=16):
    """Bisect the smallest S = K+f whose grid capacity reaches K^2+d.

    Returns dict or None.  The grid capacity is a lower bound on the true
    analytic capacity, so the returned S is an upper bound (conservative).
    """
    n = K * K + d
    c, s = _cs(theta_deg)
    cap_hi, px, py = _best_grid(K + f_hi, K, a, b, c, s, cols, E, steps)
    if cap_hi < n:
        return None
    lo = f_lo
    hi = f_hi
    bpx, bpy = px, py
    for _ in range(iters):
        mid = 0.5 * (lo + hi)
        cap, qx, qy = _best_grid(K + mid, K, a, b, c, s, cols, E, steps)
        if cap >= n:
            hi = mid
            bpx, bpy = qx, qy
        else:
            lo = mid
    S = K + hi
    cap, px, py = _best_grid(S, K, a, b, c, s, cols, E, steps)
    return dict(K=K, d=d, a=a, b=b, theta=theta_deg, cols=cols,
                S=float(S), f=float(hi), cap=int(cap), px=float(px), py=float(py),
                steps=steps, E=E)


def evaluate(S, K, a, b, theta_deg, cols, steps=40, E=12):
    c, s = _cs(theta_deg)
    cap, px, py = _best_grid(S, K, a, b, c, s, cols, E, steps)
    return dict(cap=int(cap), px=float(px), py=float(py))


# ---------------------------------------------------------------------------
# screening: one anchor pass over all designs (no per-d bisection)
# ---------------------------------------------------------------------------

def screen_one(K, dmax=30, angles=(15, 20, 25, 30, 35, 40, 45),
               cols_list=(0, 1, 2), anchors=None, steps=24, E=8,
               area_max=None, verbose=True):
    """Evaluate every feasible (theta, a, b, cols) at the f anchors.

    Returns dict with arrays: design list, caps[ndesign, nanchor].
    """
    if anchors is None:
        anchors = (0.45, 0.50, 0.55, 0.60, 0.65, 0.70, 0.75,
                   0.80, 0.85, 0.90, 0.95, 0.99)
    anchors = np.asarray(anchors, float)
    designs = []
    caps = []
    t0 = time.time()
    for th in angles:
        dims = feasible_dims(K, th)
        for (a, b) in dims:
            if area_max is not None and a * b > area_max:
                continue
            c, s = _cs(th)
            for cols in cols_list:
                vec = []
                for f in anchors:
                    cap, _, _ = _best_grid(K + f, K, a, b, c, s, cols, E, steps)
                    vec.append(cap)
                designs.append((float(th), int(a), int(b), int(cols)))
                caps.append(vec)
    caps = np.asarray(caps, np.int64)
    if verbose:
        print(f'[screen] K={K}: {len(designs)} designs x {len(anchors)} anchors '
              f'in {time.time()-t0:.1f}s', flush=True)
    return dict(K=K, anchors=[float(x) for x in anchors], steps=steps, E=E,
                designs=designs, caps=caps.tolist())


def pick_candidates(scr, d, top=8):
    """Rank screening designs for one d and return the top entries.

    An entry's key is (smallest anchor f reaching n, -margin at that anchor,
    -cap at the next anchor).  Designs that never reach n are dropped.
    """
    K = scr['K']
    n = K * K + d
    anchors = np.asarray(scr['anchors'], float)
    caps = np.asarray(scr['caps'], np.int64)
    designs = scr['designs']
    reached = caps >= n
    ok = reached.any(axis=1)
    idxs = np.nonzero(ok)[0]
    if len(idxs) == 0:
        return []
    first = reached[idxs].argmax(axis=1)
    a0 = anchors[first]
    margin = caps[idxs, first] - n
    after = np.take_along_axis(
        caps[idxs], np.minimum(first + 1, len(anchors) - 1)[:, None], axis=1)[:, 0]
    order = np.lexsort((-after, -margin, a0))
    out = []
    for j in order[:top]:
        ii = int(idxs[j])
        th, a, b, cols = designs[ii]
        out.append(dict(K=int(K), d=int(d), theta=float(th), a=int(a), b=int(b),
                        cols=int(cols), first_f=float(a0[j]), margin=int(margin[j]),
                        cap_next=int(after[j])))
    return out


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

def _parse_int_list(spec):
    if '-' in spec and ',' not in spec:
        lo, hi = spec.split('-')
        return list(range(int(lo), int(hi) + 1))
    return [int(x) for x in spec.split(',') if x != '']


def _parse_float_list(spec):
    return [float(x) for x in spec.split(',') if x != '']


def _cmd_probe(args):
    r = min_side(args.k, args.d, args.a, args.b, args.theta, args.cols,
                 steps=args.steps, E=args.E, iters=args.iters)
    print(json.dumps(r, ensure_ascii=False, indent=1))
    if r is not None:
        print(f"K={r['K']} d={r['d']} {r['a']}x{r['b']} th={r['theta']} "
              f"cols={r['cols']}: S={r['S']:.9f} f={r['f']:.9f} "
              f"cap={r['cap']} (need {r['K']**2 + r['d']})")


def _cmd_screen(args):
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    ks = _parse_int_list(args.ks)
    anchors = _parse_float_list(args.anchors) if args.anchors else None
    cols = _parse_int_list(args.cols)
    angles = _parse_float_list(args.angles)
    recs = []
    t_all = time.time()
    for K in ks:
        scr = screen_one(K, angles=angles, cols_list=cols, anchors=anchors,
                         steps=args.steps, E=args.E, area_max=args.area_max)
        recs.append(scr)
        # incremental save so a long screen can be inspected / resumed
        tmp = out.with_suffix('.tmp')
        tmp.write_text(json.dumps(dict(
            ks=ks, angles=list(angles), cols=cols, anchors=scr['anchors'],
            steps=args.steps, E=args.E, area_max=args.area_max,
            elapsed=time.time() - t_all, screens=recs)))
        tmp.replace(out)
        if K % 4 == 0 or K == ks[-1]:
            print(f'[screen] saved {out} through K={K} '
                  f'({time.time()-t_all:.1f}s)', flush=True)
    print(f'[screen] done {out} in {time.time()-t_all:.1f}s')


def _cmd_refine(args):
    """Refine screened candidates: bisection for chosen (K,d,theta,a,b,cols)."""
    src = Path(args.screen)
    scr_all = json.loads(src.read_text())
    by_k = {s['K']: s for s in scr_all['screens']}
    jobs = []
    for K in _parse_int_list(args.ks):
        scr = by_k.get(K)
        if scr is None:
            continue
        for d in _parse_int_list(args.ds):
            for cand in pick_candidates(scr, d, top=args.top):
                jobs.append(cand)
    print(f'[refine] {len(jobs)} design-d jobs from {src}', flush=True)
    t0 = time.time()
    out_rows = []
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    for i, j in enumerate(jobs):
        r = min_side(j['K'], j['d'], j['a'], j['b'], j['theta'], j['cols'],
                     steps=args.steps, E=args.E, f_lo=args.f_lo,
                     f_hi=args.f_hi, iters=args.iters)
        if r is not None:
            r['screen_first_f'] = j['first_f']
            out_rows.append(r)
        if (i + 1) % 40 == 0:
            print(f'[refine] {i+1}/{len(jobs)} {time.time()-t0:.1f}s', flush=True)
            out.write_text(json.dumps(dict(rows=out_rows, elapsed=time.time() - t0)))
    out.write_text(json.dumps(dict(rows=out_rows, elapsed=time.time() - t0)))
    # per (K,d) best
    best = {}
    for r in out_rows:
        key = (r['K'], r['d'])
        if key not in best or r['S'] < best[key]['S']:
            best[key] = r
    print(f'[refine] {len(out_rows)} results in {time.time()-t0:.1f}s; '
          f'{len(best)} distinct (K,d) reached')
    for key in sorted(best):
        r = best[key]
        print(f"  K={r['K']:2d} d={r['d']:2d} S={r['S']:.6f} f={r['f']:.6f} "
              f"{r['a']}x{r['b']} th={r['theta']:g} c={r['cols']} cap={r['cap']}")


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    sub = ap.add_subparsers(dest='cmd', required=True)

    p = sub.add_parser('probe')
    p.add_argument('--k', type=int, required=True)
    p.add_argument('--d', type=int, required=True)
    p.add_argument('--a', type=int, required=True)
    p.add_argument('--b', type=int, required=True)
    p.add_argument('--theta', type=float, required=True)
    p.add_argument('--cols', type=int, default=0)
    p.add_argument('--steps', type=int, default=40)
    p.add_argument('--E', type=int, default=10)
    p.add_argument('--iters', type=int, default=16)
    p.set_defaults(func=_cmd_probe)

    p = sub.add_parser('screen')
    p.add_argument('--ks', default='8-31')
    p.add_argument('--angles', default='15,20,25,30,35,40,45')
    p.add_argument('--cols', default='0,1,2')
    p.add_argument('--anchors', default=None)
    p.add_argument('--steps', type=int, default=24)
    p.add_argument('--E', type=int, default=8)
    p.add_argument('--area-max', dest='area_max', type=int, default=None)
    p.add_argument('--out', required=True)
    p.set_defaults(func=_cmd_screen)

    p = sub.add_parser('refine')
    p.add_argument('--screen', required=True)
    p.add_argument('--ks', default='8-31')
    p.add_argument('--ds', default='1-30')
    p.add_argument('--top', type=int, default=6)
    p.add_argument('--steps', type=int, default=32)
    p.add_argument('--E', type=int, default=10)
    p.add_argument('--iters', type=int, default=16)
    p.add_argument('--f-lo', dest='f_lo', type=float, default=0.40)
    p.add_argument('--f-hi', dest='f_hi', type=float, default=0.999)
    p.add_argument('--out', required=True)
    p.set_defaults(func=_cmd_refine)

    args = ap.parse_args(argv)
    args.func(args)


if __name__ == '__main__':
    main()
