"""Sequential LP contact polishing for the frontier study.

Method: the public "few hints from 1000 square packings" toolkit ships an
``slp.py`` that minimises the enclosing box side by a sequence of linear
programs.  This module re-implements the idea against our own ``core`` /
``squeeze`` interfaces (no code or coordinates imported from that archive).

State: ``x, y, theta`` arrays of length ``n``; the box is ``[0, S]^2``.  One LP
has variables ``(dx_i, dy_i, dtheta_i)`` for every tile plus ``S``:

  * every near-contact pair gets the linearisation of its **best SAT axis**
    linearised at the current point, with the angle kinks (``|p1|`` or ``|p2|``
    close to zero) split into both branches;
  * box constraints ``x - h >= 0`` and ``x + h <= S`` (and the same for y) are
    linearised, including the ``|cos t| + |sin t|`` kinks at 0 / 90 degrees;
  * a trust region bounds ``|dx|,|dy| <= r`` and ``|dtheta| <= kappa*r``;
  * ``min S`` is the objective.  A step is only accepted when the *true*
    :func:`core.min_sep` is legal and the *true* side shrinks, so the state
    stays feasible throughout (backtracking over the line-search alphas).

``scipy.optimize.linprog(method='highs')`` is called with primal / dual
feasibility tolerances of 1e-10.  The caller is expected to run with
``OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1``.  Nothing is trusted from the LP:
every accepted layout can be (and at the end is) certified by
``core.certify_arrays``.
"""
from __future__ import annotations

import argparse
import json
import math
import time

import numba as nb
import numpy as np
import scipy.sparse as sp
from scipy.optimize import linprog

from .core import certify_arrays, min_sep, normalize, side

# HiGHS tolerances requested by the task description.
HIGH_OPTIONS = dict(primal_feasibility_tolerance=1e-10,
                    dual_feasibility_tolerance=1e-10,
                    presolve=True)


# ---------------------------------------------------------------------------
# Numba helpers: near pairs, SAT linearisations
# ---------------------------------------------------------------------------

@nb.njit(cache=True)
def _near_pairs(x, y, rad):
    """All pairs (i < j) whose centres are closer than ``rad`` (grid hash)."""
    n = x.shape[0]
    cs = rad
    xmin = x.min()
    ymin = y.min()
    G = int(max(x.max() - xmin, y.max() - ymin) / cs) + 2
    head = np.full((G, G), -1, np.int64)
    nxt = np.full(n, -1, np.int64)
    gx = np.empty(n, np.int64)
    gy = np.empty(n, np.int64)
    for i in range(n):
        a = int((x[i] - xmin) / cs)
        b = int((y[i] - ymin) / cs)
        gx[i] = a
        gy[i] = b
        nxt[i] = head[a, b]
        head[a, b] = i
    out = np.empty((n * 16, 2), np.int64)
    m = 0
    r2 = rad * rad
    for i in range(n):
        for a in range(max(gx[i] - 1, 0), min(gx[i] + 2, G)):
            for b in range(max(gy[i] - 1, 0), min(gy[i] + 2, G)):
                j = head[a, b]
                while j >= 0:
                    if j > i:
                        dx = x[j] - x[i]
                        dy = y[j] - y[i]
                        if dx * dx + dy * dy < r2:
                            if m >= out.shape[0]:
                                out2 = np.empty((out.shape[0] * 2, 2), np.int64)
                                out2[:m] = out[:m]
                                out = out2
                            out[m, 0] = i
                            out[m, 1] = j
                            m += 1
                    j = nxt[j]
    return out[:m]


@nb.njit(cache=True)
def _sat_gap(x, y, t, i, j):
    """Best SAT gap for pair (i, j) and the axis index achieving it."""
    ci = math.cos(t[i]); si = math.sin(t[i])
    cj = math.cos(t[j]); sj = math.sin(t[j])
    dx = x[j] - x[i]; dy = y[j] - y[i]
    best = -1e300
    bk = 0
    for k in range(4):
        if k == 0:
            ax = ci; ay = si
        elif k == 1:
            ax = -si; ay = ci
        elif k == 2:
            ax = cj; ay = sj
        else:
            ax = -sj; ay = cj
        ri = 0.5 * (abs(ax * ci + ay * si) + abs(-ax * si + ay * ci))
        rj = 0.5 * (abs(ax * cj + ay * sj) + abs(-ax * sj + ay * cj))
        g = abs(ax * dx + ay * dy) - ri - rj
        if g > best:
            best = g
            bk = k
    return best, bk


@nb.njit(cache=True)
def _pair_rows(x, y, t, pairs, gate, tie_tol):
    """Linearise the best SAT axis of every near pair.

    Returns ``(rows_ij, rows_g, rows_c)``.  ``rows_c`` is ordered
    ``dxi, dyi, dti, dxj, dyj, dtj``.  A pair is duplicated when a projection
    ``p1`` / ``p2`` sits on a kink (``|p| < 1e-9``), giving up to 4 branches.
    With ``tie_tol > 0`` every SAT axis whose gap is within ``tie_tol`` of the
    best one is linearised as well (extra rows are conservative: they ask the
    pair to stay separated on every tied axis).
    """
    P = pairs.shape[0]
    rows_ij = np.empty((P * 16, 2), np.int64)
    rows_g = np.empty(P * 16)
    rows_c = np.empty((P * 16, 6))
    m = 0
    for p in range(P):
        i = pairs[p, 0]
        j = pairs[p, 1]
        ci = math.cos(t[i]); si = math.sin(t[i])
        cj = math.cos(t[j]); sj = math.sin(t[j])
        dx = x[j] - x[i]; dy = y[j] - y[i]
        gap = np.empty(4)
        best = -1e300
        for k in range(4):
            if k == 0:
                ax = ci; ay = si
            elif k == 1:
                ax = -si; ay = ci
            elif k == 2:
                ax = cj; ay = sj
            else:
                ax = -sj; ay = cj
            ri = 0.5 * (abs(ax * ci + ay * si) + abs(-ax * si + ay * ci))
            rj = 0.5 * (abs(ax * cj + ay * sj) + abs(-ax * sj + ay * cj))
            g = abs(ax * dx + ay * dy) - ri - rj
            gap[k] = g
            if g > best:
                best = g
        if best > gate:
            continue
        for bk in range(4):
            if gap[bk] < best - tie_tol:
                continue
            if bk < 2:
                own = i; oth = j
                co = ci; so = si; cot = cj; sot = sj
            else:
                own = j; oth = i
                co = cj; so = sj; cot = ci; sot = si
            if bk % 2 == 0:
                ax = co; ay = so; dax = -so; day = co
            else:
                ax = -so; ay = co; dax = -co; day = -so
            proj = ax * dx + ay * dy
            sg = 1.0 if proj >= 0 else -1.0
            p1 = ax * cot + ay * sot
            p2 = -ax * sot + ay * cot
            dp1_dto = -ax * sot + ay * cot
            dp2_dto = -ax * cot - ay * sot
            dp1_da = dax * cot + day * sot
            dp2_da = -dax * sot + day * cot
            dproj = dax * dx + day * dy
            nb1 = 2 if abs(p1) < 1e-9 else 1
            nb2 = 2 if abs(p2) < 1e-9 else 1
            for b1 in range(nb1):
                s1 = (1.0 if p1 >= 0 else -1.0) if nb1 == 1 else (1.0 if b1 == 0 else -1.0)
                for b2 in range(nb2):
                    s2 = (1.0 if p2 >= 0 else -1.0) if nb2 == 1 else (1.0 if b2 == 0 else -1.0)
                    g0 = sg * proj - 0.5 - 0.5 * (s1 * p1 + s2 * p2)
                    dcx_j = sg * ax
                    dcy_j = sg * ay
                    dt_oth = -0.5 * (s1 * dp1_dto + s2 * dp2_dto)
                    dt_own = sg * dproj - 0.5 * (s1 * dp1_da + s2 * dp2_da)
                    rows_ij[m, 0] = i
                    rows_ij[m, 1] = j
                    rows_g[m] = g0
                    rows_c[m, 0] = -dcx_j
                    rows_c[m, 1] = -dcy_j
                    rows_c[m, 3] = dcx_j
                    rows_c[m, 4] = dcy_j
                    if own == i:
                        rows_c[m, 2] = dt_own
                        rows_c[m, 5] = dt_oth
                    else:
                        rows_c[m, 2] = dt_oth
                        rows_c[m, 5] = dt_own
                    m += 1
    return rows_ij[:m], rows_g[:m], rows_c[:m]


# ---------------------------------------------------------------------------
# LP step
# ---------------------------------------------------------------------------

def lp_step(x, y, t, r, margin=0.0, fixed=None, gate=None, rt=None,
            tie_tol=0.0, options=None, return_aug=False):
    """Solve one sequential LP around ``(x, y, t)``.

    Returns ``(nx, ny, nt, S, pairs, info)`` or ``None`` when HiGHS reports a
    non-optimal status.  The caller must still check feasibility of the true
    geometry; the LP only sees the linearisation.
    """
    n = len(x)
    if rt is None:
        rt = r
    if gate is None:
        gate = 2.2 * r + 1.6 * rt + 1e-9
    pairs = _near_pairs(x, y, math.sqrt(2) + gate + 1e-9)
    ij, g0, C = _pair_rows(x, y, t, pairs, gate, tie_tol)
    nv = 3 * n + 1
    iS = 3 * n
    mrows = len(g0)

    # --- pair rows: g0 + C.d >= margin  ->  -C.d <= g0 - margin
    if mrows:
        idx = np.empty((mrows, 6), np.int64)
        idx[:, 0] = ij[:, 0]
        idx[:, 1] = n + ij[:, 0]
        idx[:, 2] = 2 * n + ij[:, 0]
        idx[:, 3] = ij[:, 1]
        idx[:, 4] = n + ij[:, 1]
        idx[:, 5] = 2 * n + ij[:, 1]
        sel = C != 0.0
        r_idx = np.repeat(np.arange(mrows), 6)[sel.ravel()]
        c_idx = idx.ravel()[sel.ravel()]
        v_val = -C.ravel()[sel.ravel()]
        rhs_pair = g0 - margin
    else:
        r_idx = np.empty(0, np.int64)
        c_idx = np.empty(0, np.int64)
        v_val = np.empty(0)
        rhs_pair = np.empty(0)

    # --- box rows ---------------------------------------------------------
    c = np.cos(t)
    s = np.sin(t)
    b_rows = []
    b_cols = []
    b_vals = []
    b_rhs = []
    for i in range(n):
        sc_opts = [np.sign(c[i])] if abs(c[i]) > 1e-9 else [1.0, -1.0]
        ss_opts = [np.sign(s[i])] if abs(s[i]) > 1e-9 else [1.0, -1.0]
        for a in sc_opts:
            for b in ss_opts:
                h0 = 0.5 * (a * c[i] + b * s[i])
                dh = 0.5 * (-a * s[i] + b * c[i])
                for dim in range(2):
                    p = x[i] if dim == 0 else y[i]
                    if p - h0 < 2 * r + rt + 1e-9:
                        # p + dp - (h0 + dh dt) >= 0 -> -dp + dh dt <= p - h0
                        k = mrows + len(b_rhs)
                        b_rows += [k, k]
                        b_cols += [dim * n + i, 2 * n + i]
                        b_vals += [-1.0, dh]
                        b_rhs.append(p - h0)
                    # p + dp + h0 + dh dt <= S -> dp + dh dt - S <= -(p + h0)
                    k = mrows + len(b_rhs)
                    b_rows += [k, k, k]
                    b_cols += [dim * n + i, 2 * n + i, iS]
                    b_vals += [1.0, dh, -1.0]
                    b_rhs.append(-(p + h0))

    nbox = len(b_rhs)
    all_rows = np.concatenate([r_idx, np.asarray(b_rows, np.int64)])
    all_cols = np.concatenate([c_idx, np.asarray(b_cols, np.int64)])
    all_vals = np.concatenate([v_val, np.asarray(b_vals, float)])
    all_rhs = np.concatenate([rhs_pair, np.asarray(b_rhs, float)])
    A = sp.csr_matrix((all_vals, (all_rows, all_cols)), shape=(mrows + nbox, nv))
    b = all_rhs

    lb = np.full(nv, -r)
    ub = np.full(nv, r)
    lb[2 * n:3 * n] = -rt
    ub[2 * n:3 * n] = rt
    lb[iS] = 0.0
    ub[iS] = None
    if fixed is not None:
        for i in np.where(fixed)[0]:
            lb[i] = ub[i] = 0.0
            lb[n + i] = ub[n + i] = 0.0
            lb[2 * n + i] = ub[2 * n + i] = 0.0
    cvec = np.zeros(nv)
    cvec[iS] = 1.0
    opts = dict(HIGH_OPTIONS)
    if options:
        opts.update(options)
    res = linprog(cvec, A_ub=A, b_ub=b, bounds=np.column_stack([lb, ub]),
                  method='highs', options=opts)
    if res.status != 0:
        info = dict(status=int(res.status), message=str(res.message), pairs=len(pairs),
                    rows=int(A.shape[0]), nnz=int(A.nnz))
        return None if not return_aug else (None, None, None, None, pairs, info)
    d = res.x
    info = dict(status=int(res.status), pairs=len(pairs), rows=int(A.shape[0]),
                nnz=int(A.nnz), S_lp=float(res.x[iS]), nit=int(getattr(res, 'nit', 0) or 0))
    if return_aug:
        return x + d[:n], y + d[n:2 * n], t + d[2 * n:3 * n], float(res.x[iS]), pairs, info
    return x + d[:n], y + d[n:2 * n], t + d[2 * n:3 * n], float(res.x[iS]), pairs, info


# ---------------------------------------------------------------------------
# Sequential polish with backtracking
# ---------------------------------------------------------------------------

def polish(x, y, t, iters=200, r0=1e-2, rmin=1e-10, tol_sep=-1e-13,
           verbose=False, fixed=None, time_limit=None, kappa=0.3,
           alphas=(1.0, 0.5, 0.25, 0.1, 0.03, 0.01),
           margin_mode='quad', margin_const=0.0, tie_tol=0.0,
           r_grow=2.0, r_cap=0.1, r_shrink=0.3, stall_limit=6,
           options=None, stats=None):
    """Sequential LP polish with trust-region + feasibility backtracking.

    Only steps with ``min_sep >= tol_sep`` and strictly smaller true side are
    accepted.  Returns ``(x, y, t, L)`` (copies; the input arrays are not
    modified).  ``stats`` (a dict) is filled with counters when given.
    """
    t_start = time.time()
    t_end = t_start + time_limit if time_limit else None
    x = np.asarray(x, float).copy()
    y = np.asarray(y, float).copy()
    t = np.asarray(t, float).copy()
    x, y, t = normalize(x, y, t)
    L = side(x, y, t)
    ms0 = min_sep(x, y, t) if len(x) > 1 else 1.0
    r = r0
    stall = 0
    acc = 0
    lps = 0
    lp_fail = 0
    t_first = None
    for it in range(iters):
        if t_end is not None and time.time() > t_end:
            break
        rt = r * kappa
        if margin_mode == 'quad':
            margin = 2.0 * rt * rt + 1.0 * r * rt + margin_const
        elif margin_mode == 'zero':
            margin = margin_const
        elif margin_mode == 'half':
            margin = 0.5 * (2.0 * rt * rt + 1.0 * r * rt) + margin_const
        else:
            raise ValueError(margin_mode)
        out = lp_step(x, y, t, r, margin=margin, fixed=fixed, rt=rt,
                      tie_tol=tie_tol, options=options)
        lps += 1
        if out is None:
            lp_fail += 1
            r *= r_shrink
            if r < rmin:
                break
            continue
        nx, ny, nt, S, pairs, info = out
        dxv, dyv, dtv = nx - x, ny - y, nt - t
        ok = False
        for alpha in alphas:
            cx = normalize(x + alpha * dxv, y + alpha * dyv, t + alpha * dtv)
            cx = (cx[0], cx[1], cx[2])
            ms = min_sep(*cx) if len(x) > 1 else 1.0
            L2 = side(*cx)
            if ms >= tol_sep and L2 < L - 1e-15:
                ok = True
                break
        if ok:
            gain = L - L2
            x, y, t, L = cx[0], cx[1], cx[2], L2
            acc += 1
            if t_first is None:
                t_first = it
            if verbose:
                print(f'  it{it} r={r:.1e} a={alpha} L={L:.12f} gain={gain:.2e} '
                      f'ms={ms:.1e} lpS={S:.12f} rows={info["rows"]}', flush=True)
            if alpha == 1.0:
                r = min(r * r_grow, r_cap)
            elif alpha <= 0.25:
                r = max(r * 0.5, rmin)
            stall = stall + 1 if gain < 1e-13 else 0
            if stall > stall_limit:
                break
        else:
            r *= r_shrink
            if r < rmin:
                break
    if stats is not None:
        stats.update(dict(iters=it, accepted=acc, lp_calls=lps, lp_fail=lp_fail,
                          r_final=float(r), ms0=float(ms0), L_final=float(L),
                          time=time.time() - t_start,
                          first_accept_iter=t_first,
                          tol_sep=float(tol_sep)))
    return x, y, t, L


# ---------------------------------------------------------------------------
# Convenience wrappers / CLI
# ---------------------------------------------------------------------------

def polish_info(x, y, t, certify=True, **kw):
    """Run :func:`polish` and return a JSON-friendly result dict."""
    t0 = time.time()
    stats = {}
    x, y, t = np.asarray(x, float), np.asarray(y, float), np.asarray(t, float)
    L0 = side(x, y, t)
    ms0 = min_sep(x, y, t) if len(x) > 1 else 1.0
    nx, ny, nt, L = polish(x, y, t, stats=stats, **kw)
    out = dict(L_before=float(L0), L_after=float(L), gain=float(L0 - L),
               ms_before=float(ms0), ms_after=float(min_sep(nx, ny, nt)),
               elapsed=time.time() - t0, stats=stats)
    if certify:
        ok, Lc, why = certify_arrays(nx, ny, nt)
        out.update(certified=bool(ok), L_certified=float(Lc) if ok else None, certify_reason=why)
    return nx, ny, nt, out


def main(argv=None):
    ap = argparse.ArgumentParser(description='SLP contact polish benchmark on baseline')
    ap.add_argument('--n', type=int, nargs='+', default=[304, 378, 414, 419, 545, 642, 757, 850, 962, 1000])
    ap.add_argument('--submission', default='submissions/rectangular_core-score-22.793335259.csv')
    ap.add_argument('--iters', type=int, default=200)
    ap.add_argument('--r0', type=float, default=1e-2)
    ap.add_argument('--tol-sep', type=float, default=1e-12)
    ap.add_argument('--margin-mode', default='quad')
    ap.add_argument('--tie-tol', type=float, default=0.0)
    ap.add_argument('--time-limit', type=float, default=None)
    ap.add_argument('--certify', action='store_true')
    ap.add_argument('--json-out', default=None)
    ap.add_argument('--verbose', action='store_true')
    args = ap.parse_args(argv)

    from .core import load_submission

    lay = load_submission(args.submission)
    rows = []
    for n in args.n:
        a = lay[n]
        t0 = time.time()
        nx, ny, nt, info = polish_info(
            a[:, 0], a[:, 1], a[:, 2], certify=args.certify, iters=args.iters,
            r0=args.r0, tol_sep=args.tol_sep, margin_mode=args.margin_mode,
            tie_tol=args.tie_tol, time_limit=args.time_limit, verbose=args.verbose)
        info['n'] = n
        rows.append(info)
        print(f"n={n}: L {info['L_before']:.9f} -> {info['L_after']:.9f} "
              f"gain={info['gain']:.3e} acc={info['stats'].get('accepted')} "
              f"lp={info['stats'].get('lp_calls')} t={info['elapsed']:.2f}s "
              f"cert={info.get('certified')}", flush=True)
        if args.json_out:
            with open(args.json_out, 'w') as fh:
                json.dump(rows, fh, indent=1)
    return rows


if __name__ == '__main__':
    main()
