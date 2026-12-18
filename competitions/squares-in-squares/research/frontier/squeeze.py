"""L-BFGS overlap-energy quencher and fixed-side squeeze.

The penalty energy (squared SAT penetration + squared wall penetration) and its
analytic gradient follow the public "few hints" toolkit by alessandro daldossi
(``quench.py`` / ``lbfgs.py`` / ``squeeze2.py``, released 2026-11-21), itself
built on the SAT geometry and L-BFGS ideas used by Evan Daniel, griffcass and
others.  Re-implemented here for the frontier study; not copied blindly: the
cell list capacity and the finalization routine were kept conservative.

A squeeze takes a feasible layout, scales it to a slightly smaller box, lets
L-BFGS remove the resulting overlap, and repeats with an adaptive relative
step.  The result is still only a float candidate until ``core.certify_arrays``
accepts its decimal text.
"""
from __future__ import annotations

import math

import numba as nb
import numpy as np

from .core import half_extent, side, normalize

CAP = 24


@nb.njit(cache=True)
def energy_grad(v, S, wb):
    n = v.shape[0] // 3
    x = v[0:n]
    y = v[n:2 * n]
    t = v[2 * n:3 * n]
    g = np.zeros(3 * n)
    c = np.cos(t)
    s = np.sin(t)
    cs = 1.42
    G = int(S / cs) + 3
    cnt = np.zeros((G, G), np.int32)
    items = np.full((G, G, CAP), -1, np.int32)
    gx_ = np.empty(n, np.int32)
    gy_ = np.empty(n, np.int32)
    for i in range(n):
        gx = min(max(int(x[i] / cs) + 1, 0), G - 1)
        gy = min(max(int(y[i] / cs) + 1, 0), G - 1)
        if cnt[gx, gy] < CAP:
            items[gx, gy, cnt[gx, gy]] = i
            cnt[gx, gy] += 1
        gx_[i] = gx
        gy_[i] = gy
    E = 0.0
    for i in range(n):
        ac = abs(c[i])
        as_ = abs(s[i])
        h = 0.5 * (ac + as_)
        dh = 0.5 * (-np.sign(c[i]) * s[i] + np.sign(s[i]) * c[i])
        for dim in range(2):
            p = x[i] if dim == 0 else y[i]
            lo = h - p
            if lo > 0:
                E += wb * lo * lo
                g[dim * n + i] += -2 * wb * lo
                g[2 * n + i] += 2 * wb * lo * dh
            hi = p + h - S
            if hi > 0:
                E += wb * hi * hi
                g[dim * n + i] += 2 * wb * hi
                g[2 * n + i] += 2 * wb * hi * dh
        for ax_ in range(max(gx_[i] - 1, 0), min(gx_[i] + 2, G)):
            for ay_ in range(max(gy_[i] - 1, 0), min(gy_[i] + 2, G)):
                for q in range(cnt[ax_, ay_]):
                    j = items[ax_, ay_, q]
                    if j <= i:
                        continue
                    dx = x[j] - x[i]
                    dy = y[j] - y[i]
                    if dx * dx + dy * dy >= 2.0:
                        continue
                    best = 1e300
                    bk = -1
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
                        o = ri + rj - abs(ax * dx + ay * dy)
                        if o <= 0.0:
                            best = 0.0
                            bk = -1
                            break
                        if o < best:
                            best = o
                            bk = k
                    if bk < 0:
                        continue
                    o = best
                    E += o * o
                    w = 2 * o
                    if bk < 2:
                        own = i
                        oth = j
                    else:
                        own = j
                        oth = i
                    to = t[own]
                    co = c[own]
                    so = s[own]
                    if bk % 2 == 0:
                        ax = co; ay = so; dax = -so; day = co
                    else:
                        ax = -so; ay = co; dax = -co; day = -so
                    proj = ax * dx + ay * dy
                    sg = 1.0 if proj >= 0 else -1.0
                    g[j] += w * (-sg * ax)
                    g[n + j] += w * (-sg * ay)
                    g[i] += w * (sg * ax)
                    g[n + i] += w * (sg * ay)
                    cot = c[oth]
                    sot = s[oth]
                    p1 = ax * cot + ay * sot
                    p2 = -ax * sot + ay * cot
                    s1 = np.sign(p1)
                    s2 = np.sign(p2)
                    dp1_dto = -ax * sot + ay * cot
                    dp2_dto = -ax * cot - ay * sot
                    g[2 * n + oth] += w * 0.5 * (s1 * dp1_dto + s2 * dp2_dto)
                    dp1_da = dax * cot + day * sot
                    dp2_da = -dax * sot + day * cot
                    dproj = dax * dx + day * dy
                    g[2 * n + own] += w * (0.5 * (s1 * dp1_da + s2 * dp2_da) - sg * dproj)
    return E, g


@nb.njit(cache=True)
def _lbfgs(v, S, wb, max_iter, tolE, fixed, m=12):
    """Numba L-BFGS.  fixed[i] == 1 freezes tile i; 2 freezes only its angle."""
    N = v.shape[0]
    n = N // 3
    sk = np.zeros((m, N))
    yk = np.zeros((m, N))
    rho = np.zeros(m)
    E, g = energy_grad(v, S, wb)
    for i in range(n):
        if fixed[i] == 1:
            g[i] = 0.0
            g[n + i] = 0.0
            g[2 * n + i] = 0.0
        elif fixed[i] == 2:
            g[2 * n + i] = 0.0
    k = 0
    alpha_hist = np.zeros(m)
    stall = 0
    for it in range(max_iter):
        if E < tolE:
            return E, it
        q = g.copy()
        cnt = min(k, m)
        for jj in range(cnt):
            j = (k - 1 - jj) % m
            a = rho[j] * np.dot(sk[j], q)
            alpha_hist[j] = a
            q -= a * yk[j]
        if cnt > 0:
            j = (k - 1) % m
            gamma = np.dot(sk[j], yk[j]) / max(np.dot(yk[j], yk[j]), 1e-300)
        else:
            gamma = 1e-3 / max(math.sqrt(np.dot(g, g)), 1e-300)
        r = gamma * q
        for jj in range(cnt - 1, -1, -1):
            j = (k - 1 - jj) % m
            b = rho[j] * np.dot(yk[j], r)
            r += sk[j] * (alpha_hist[j] - b)
        d = -r
        gd = np.dot(g, d)
        if gd >= 0:
            d = -g * 1e-3 / max(math.sqrt(np.dot(g, g)), 1e-300)
            gd = np.dot(g, d)
            k = 0
        step = 1.0
        ok = False
        for ls in range(40):
            vn = v + step * d
            En, gn = energy_grad(vn, S, wb)
            if En <= E + 1e-4 * step * gd:
                ok = True
                break
            step *= 0.5
        if not ok:
            stall += 1
            k = 0
            if stall > 3:
                return E, it
            continue
        stall = 0
        for i in range(n):
            if fixed[i] == 1:
                gn[i] = 0.0
                gn[n + i] = 0.0
                gn[2 * n + i] = 0.0
            elif fixed[i] == 2:
                gn[2 * n + i] = 0.0
        s_ = vn - v
        y_ = gn - g
        sy = np.dot(s_, y_)
        if sy > 1e-300:
            j = k % m
            sk[j] = s_
            yk[j] = y_
            rho[j] = 1.0 / sy
            k += 1
        relE = (E - En) / max(E, 1e-300)
        v[:] = vn
        g = gn
        E = En
        if relE < 1e-10 and it > 50:
            return E, it
    return E, max_iter


def relax_at(x, y, t, S, max_iter=8000, tolE=1e-26, fixed=None):
    """Relax a layout at fixed box side ``S``; returns the L-BFGS state."""
    n = len(x)
    x, y, t = normalize(x, y, t)
    L = side(x, y, t)
    f = S / L
    v = np.concatenate([x * f, y * f, t]).astype(np.float64)
    if fixed is None:
        fixed = np.zeros(n, np.int64)
    E, it = _lbfgs(v, float(S), 1.0, int(max_iter), float(tolE), fixed)
    return E < tolE, v[:n].copy(), v[n:2 * n].copy(), v[2 * n:].copy(), E


def squeeze(x, y, t, rel0=1e-3, rel_min=3e-10, max_iter=8000, max_tries=40, fixed=None):
    """Adaptive shrink / re-relax loop.  Returns (S, x, y, t)."""
    x, y, t = normalize(np.asarray(x, float), np.asarray(y, float), np.asarray(t, float))
    S = side(x, y, t)
    ok, x1, y1, t1, E = relax_at(x, y, t, S, max_iter, fixed=fixed)
    if not ok:
        for k in range(24):
            S *= 1.0 + 1e-4 * 2 ** k
            ok, x1, y1, t1, E = relax_at(x, y, t, S, max_iter, fixed=fixed)
            if ok:
                break
        if not ok:
            return float('inf'), x, y, t
    x, y, t = x1, y1, t1
    rel = rel0
    for _ in range(max_tries):
        if rel < rel_min:
            break
        St = S * (1 - rel)
        ok, nx, ny, nt, E = relax_at(x, y, t, St, max_iter, fixed=fixed)
        if ok:
            x, y, t, S = nx, ny, nt, St
            rel *= 2.0
        else:
            rel *= 0.3
    return S, x, y, t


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


def finalize(x, y, t, tol=2e-12):
    """Expand centres isotropically until the closest pair clears ``tol``.

    Returns (L, x, y, t, ok).  A uniform dilation keeps all directions and can
    only remove overlaps; the reported L is measured after the dilation.
    """
    x, y, t = normalize(np.asarray(x, float), np.asarray(y, float), np.asarray(t, float))
    cx, cy = x.mean(), y.mean()
    for _ in range(80):
        ms = float(_min_sep(x, y, t))
        if ms >= tol:
            x, y, t = normalize(x, y, t)
            return side(x, y, t), x, y, t, True
        eps = (tol - ms) * 1.2 + 1e-15
        x = cx + (x - cx) * (1 + eps)
        y = cy + (y - cy) * (1 + eps)
    return float('inf'), x, y, t, False
