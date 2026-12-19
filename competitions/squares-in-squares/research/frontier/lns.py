"""Large-neighbourhood search (LNS) + basin hopping for square packings.

Re-implemented from the ideas in the public "few hints" toolkit's ``lns.py`` /
``bh.py`` / ``quench.py`` (perturb -> relax at a slightly enlarged box ->
adaptive squeeze -> keep strict improvements) against our own ``core`` and
``squeeze`` modules.  No external coordinates are read.

A trial is:

  1. apply one geometric perturbation to the current layout (single-tile or
     cluster rotation, angle jiggle, pinned-angle kick, local re-seeding on a
     tilted lattice, band-wide angle pattern, affine stretch/shear, strip
     shift, swap, ...);
  2. relax the overlaps at a slightly enlarged side ``Lcur * (1 + gk)`` with
     the numba L-BFGS quencher from :mod:`squeeze`;
  3. run the adaptive shrink/squeeze loop, then a deep squeeze if the result
     beat the current side;
  4. finalize (tiny isotropic dilation to clear ``2e-12``), optionally SLP
     polish, triage and certify, and only then accept.

Two modes are provided:

  * ``mode='lns'``  : greedy, only strict improvements become the new state;
  * ``mode='bh'``   : Metropolis basin hopping on the side with an exponential
                      temperature schedule; best is still tracked separately.

Run from the competition directory, e.g.::

    OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 ../../.venv/bin/python \
        -m research.frontier.lns --n 304 --budget 120 --seed 1
"""
from __future__ import annotations

import argparse
import json
import math
import time

import numpy as np

from . import core, slp
from .squeeze import finalize, relax_at, squeeze

# Perturbation catalogue.  The tuple order is stable so that seeds reproduce
# the same sequence of kinds.
KINDS = ('row_slide', 'band_reangle', 'g_mirror', 'twist', 'g_translate',
         'g_scale', 'jiggle_small', 'twist_small',
         'rot1', 'cl_jiggle', 'cl_rot', 'rigid_region', 'teleport',
         'copy_angle', 'reseed', 'band_reseed', 'band_angle', 'pin1', 'pin2',
         'affine', 'angle_offset', 'swap', 'strip_shift')

# Kinds whose perturbed state is usually far from feasible: relax with the
# larger iteration budget and the larger initial box growth.
KINDS_GENTLE = ('band_reangle_gentle', 'row_slide_gentle',
                'g_translate_gentle', 'g_scale_gentle', 'twist_gentle',
                'jiggle_small', 'twist_small')

BIG_KINDS = frozenset(('band_reangle_gentle', 'row_slide_gentle',
                       'g_translate_gentle', 'g_scale_gentle', 'twist_gentle',
                       'teleport', 'reseed', 'band_reseed', 'band_angle',
                       'pin1', 'pin2', 'affine', 'angle_offset', 'swap',
                       'strip_shift', 'cl_rot', 'rigid_region',
                       'band_reangle', 'g_translate', 'g_scale', 'row_slide',
                       'g_mirror', 'twist', 'twist_small'))

# Kinds whose modified tiles have their *angles frozen* during the first relax.
PINNED_KINDS = frozenset(('pin1', 'pin2'))


def knn(x, y, i, k):
    """Indices of the ``k+1`` nearest tiles to tile ``i`` (including i)."""
    d = (x - x[i]) ** 2 + (y - y[i]) ** 2
    return np.argsort(d)[:k + 1]


def _clip(x, y, t, L, margin=0.5):
    x = np.clip(x, margin, L - margin)
    y = np.clip(y, margin, L - margin)
    return x, y, t


# ---------------------------------------------------------------------------
# Perturbations.  Each returns (x, y, t, pinned_indices).
# ---------------------------------------------------------------------------

def _rot1(x, y, t, rng, L):
    n = len(x)
    i = int(rng.integers(n))
    cl = knn(x, y, i, int(rng.integers(3, 9)))
    t = t.copy(); x = x.copy(); y = y.copy()
    t[i] += rng.uniform(-0.6, 0.6)
    x[cl] += rng.normal(0, 0.05, len(cl))
    y[cl] += rng.normal(0, 0.05, len(cl))
    return x, y, t, []


def _cl_jiggle(x, y, t, rng, L):
    n = len(x)
    i = int(rng.integers(n))
    cl = knn(x, y, i, int(rng.integers(4, 16)))
    x = x.copy(); y = y.copy(); t = t.copy()
    t[cl] += rng.normal(0, 0.15, len(cl))
    x[cl] += rng.normal(0, 0.08, len(cl))
    y[cl] += rng.normal(0, 0.08, len(cl))
    return x, y, t, []


def _cl_rot(x, y, t, rng, L):
    n = len(x)
    i = int(rng.integers(n))
    cl = knn(x, y, i, int(rng.integers(5, 20)))
    a = rng.normal(0, 0.12)
    x = x.copy(); y = y.copy(); t = t.copy()
    cx, cy = x[cl].mean(), y[cl].mean()
    dx, dy = x[cl] - cx, y[cl] - cy
    x[cl] = cx + dx * math.cos(a) - dy * math.sin(a)
    y[cl] = cy + dx * math.sin(a) + dy * math.cos(a)
    t[cl] += a
    return x, y, t, []


def _rigid_region(x, y, t, rng, L):
    n = len(x)
    i = int(rng.integers(n))
    R = rng.uniform(0.8, 3.0)
    sel = np.where(np.hypot(x - x[i], y - y[i]) < R)[0]
    a = rng.normal(0, 0.08)
    x = x.copy(); y = y.copy(); t = t.copy()
    if len(sel) >= 2:
        cx, cy = x[sel].mean(), y[sel].mean()
        dx, dy = x[sel] - cx, y[sel] - cy
        x[sel] = cx + dx * math.cos(a) - dy * math.sin(a)
        y[sel] = cy + dx * math.sin(a) + dy * math.cos(a)
        t[sel] += a
    else:
        t[i] += rng.uniform(-0.4, 0.4)
    return x, y, t, []


def _teleport(x, y, t, rng, L):
    n = len(x)
    i, j = (int(v) for v in rng.integers(n, size=2))
    x = x.copy(); y = y.copy(); t = t.copy()
    x[i] = x[j] + rng.normal(0, 0.5)
    y[i] = y[j] + rng.normal(0, 0.5)
    t[i] = rng.uniform(0.0, math.pi / 2) if rng.random() < 0.5 else t[j] + rng.normal(0, 0.1)
    return *(_clip(x, y, t, L)), []


def _copy_angle(x, y, t, rng, L):
    n = len(x)
    i = int(rng.integers(n))
    cl = knn(x, y, i, int(rng.integers(2, 6)))
    j = int(cl[int(rng.integers(1, len(cl)))])
    x = x.copy(); y = y.copy(); t = t.copy()
    t[i] = t[j] + rng.normal(0, 0.05)
    x[cl] += rng.normal(0, 0.03, len(cl))
    y[cl] += rng.normal(0, 0.03, len(cl))
    return x, y, t, []


def _lattice_fill(sel, x, y, t, rng, L, cx, cy, theta, n_cols=8):
    """Replace the selected tiles by a unit square lattice at angle theta."""
    m = len(sel)
    e1 = np.array([math.cos(theta), math.sin(theta)])
    e2 = np.array([-math.sin(theta), math.cos(theta)])
    off = rng.uniform(0.0, 1.0, 2)
    gx, gy = np.meshgrid(np.arange(-n_cols, n_cols + 1), np.arange(-n_cols, n_cols + 1))
    pts = ((gx.reshape(-1, 1) + off[0]) * e1[None, :]
           + (gy.reshape(-1, 1) + off[1]) * e2[None, :])
    mx, my = x[sel].mean(), y[sel].mean()
    # keep the m lattice points nearest to the selected tiles' centroid, then
    # centre them on that centroid so the refill stays inside the region
    pick = pts[np.argsort(np.hypot(pts[:, 0], pts[:, 1]))[:m]]
    pick = pick - pick.mean(axis=0) + np.array([mx - cx, my - cy]) + np.array([cx, cy])
    x = x.copy(); y = y.copy(); t = t.copy()
    x[sel] = pick[:, 0]
    y[sel] = pick[:, 1]
    t[sel] = theta + rng.normal(0, 0.01, m)
    x, y, t = _clip(x, y, t, L)
    return x, y, t, []


def _reseed(x, y, t, rng, L):
    n = len(x)
    c = int(rng.integers(n))
    R = rng.uniform(1.2, 3.0)
    sel = np.where(np.hypot(x - x[c], y - y[c]) < R)[0]
    if len(sel) < 2:
        return _cl_jiggle(x, y, t, rng, L)
    theta = rng.uniform(0.0, math.pi / 2) if rng.random() < 0.6 else t[c] + rng.normal(0, 0.3)
    return _lattice_fill(sel, x, y, t, rng, L, x[c], y[c], theta)


def _band_reseed(x, y, t, rng, L):
    n = len(x)
    tm = np.abs(((t + np.pi / 4) % (np.pi / 2)) - np.pi / 4)
    tilted = np.where(tm > 0.02)[0]
    if len(tilted) < 4:
        return _reseed(x, y, t, rng, L)
    c = int(tilted[rng.integers(len(tilted))])
    P = np.stack([x[tilted], y[tilted]], 1)
    d0 = np.hypot(P[:, 0] - x[c], P[:, 1] - y[c])
    loc = P[d0 < 4.0]
    if len(loc) >= 3:
        C = np.cov((loc - loc.mean(0)).T)
        w, V = np.linalg.eigh(C)
        u = V[:, 1]
    else:
        u = np.array([1.0, 1.0]) / math.sqrt(2)
    vperp = np.array([-u[1], u[0]])
    half_len = rng.uniform(1.5, 5.0)
    half_w = rng.uniform(0.9, 2.2)
    rel = np.stack([x - x[c], y - y[c]], 1)
    a1 = rel @ u
    a2 = rel @ vperp
    sel = np.where((np.abs(a1) < half_len) & (np.abs(a2) < half_w))[0]
    if len(sel) < 2:
        return _reseed(x, y, t, rng, L)
    theta = (float(np.median(t[tilted[d0 < 4.0]])) if np.any(d0 < 4.0) else float(t[c])) \
        + rng.normal(0, 0.15)
    return _lattice_fill(sel, x, y, t, rng, L, x[c], y[c], theta)


def _band_angle(x, y, t, rng, L):
    """Band-wide smooth / alternating / random pattern on all tilted tiles."""
    tm = np.abs(((t + np.pi / 4) % (np.pi / 2)) - np.pi / 4)
    T = np.where(tm > 0.02)[0]
    x = x.copy(); y = y.copy(); t = t.copy()
    if len(T) == 0:
        # pure axis-aligned grid: give everything a tiny common rotation
        t += rng.normal(0, 0.01)
        return x, y, t, []
    P = np.stack([x[T], y[T]], 1)
    P0 = P - P.mean(0)
    w, V = np.linalg.eigh(np.cov(P0.T))
    u = P0 @ V[:, 1]
    amp = math.radians(rng.uniform(0.5, 6.0))
    mode = int(rng.integers(4))
    if mode == 0:      # sinusoid along the band
        per = rng.uniform(2, 20)
        ph = rng.uniform(0, 2 * np.pi)
        d = amp * np.sin(2 * np.pi * u / per + ph)
    elif mode == 1:    # linear ramp
        d = amp * (u - u.mean()) / max(np.ptp(u), 1e-9) * 2
    elif mode == 2:    # alternate by side of the band
        v = P0 @ V[:, 0]
        d = amp * np.sign(v - np.median(v))
    else:              # random per-square
        d = rng.normal(0, amp, len(T))
    t[T] += d
    x[T] += rng.normal(0, 0.02, len(T))
    y[T] += rng.normal(0, 0.02, len(T))
    return x, y, t, []


def _pin1(x, y, t, rng, L):
    n = len(x)
    i = int(rng.integers(n))
    t = t.copy()
    t[i] += float(rng.choice([-1.0, 1.0])) * math.radians(rng.uniform(8, 32))
    return x.copy(), y.copy(), t, [i]


def _pin2(x, y, t, rng, L):
    n = len(x)
    i = int(rng.integers(n))
    js = [i] + [int(j) for j in knn(x, y, i, 1)[1:]]
    t = t.copy()
    for j in js:
        t[j] += float(rng.choice([-1.0, 1.0])) * math.radians(rng.uniform(8, 32))
    return x.copy(), y.copy(), t, js


def _affine(x, y, t, rng, L):
    """Anisotropic stretch (or shear) about the bbox centre."""
    h = core.half_extent(t)
    cx = 0.5 * ((x + h).max() + (x - h).min())
    cy = 0.5 * ((y + h).max() + (y - h).min())
    x = x.copy(); y = y.copy(); t = t.copy()
    if rng.random() < 0.5:
        d = rng.uniform(0.002, 0.03) * float(rng.choice([-1.0, 1.0]))
        x = cx + (x - cx) * (1 + d)
        y = cy + (y - cy) * (1 - d)
    else:
        g = rng.uniform(0.005, 0.05) * float(rng.choice([-1.0, 1.0]))
        x = x + g * (y - cy)
        t = t + rng.normal(0, 0.005, len(t))
    return x, y, t, []


def _angle_offset(x, y, t, rng, L):
    t = t.copy(); x = x.copy(); y = y.copy()
    d = float(rng.choice([-1.0, 1.0])) * rng.uniform(0.002, 0.05)
    if rng.random() < 0.5:
        t += d
    else:
        tm = np.abs(((t + np.pi / 4) % (np.pi / 2)) - np.pi / 4)
        sel = tm > 0.02
        t[sel] += d
    x += rng.normal(0, 0.005, len(x))
    y += rng.normal(0, 0.005, len(y))
    return x, y, t, []


def _swap(x, y, t, rng, L):
    n = len(x)
    i = int(rng.integers(n))
    cl = knn(x, y, i, min(8, n - 1))
    j = int(cl[int(rng.integers(1, len(cl)))])
    x = x.copy(); y = y.copy(); t = t.copy()
    for a in (i, j):
        x[a] += rng.normal(0, 0.02)
        y[a] += rng.normal(0, 0.02)
    x[i], x[j] = x[j], x[i]
    y[i], y[j] = y[j], y[i]
    t[i], t[j] = t[j], t[i]
    return x, y, t, []


def _strip_shift(x, y, t, rng, L):
    """Slide a thin strip of tiles along its own direction."""
    n = len(x)
    i = int(rng.integers(n))
    x = x.copy(); y = y.copy(); t = t.copy()
    d = rng.uniform(0.05, 0.4) * float(rng.choice([-1.0, 1.0]))
    if rng.random() < 0.5:
        sel = np.where(np.abs(y - y[i]) < 0.6)[0]
        x[sel] += d
    else:
        sel = np.where(np.abs(x - x[i]) < 0.6)[0]
        y[sel] += d
    if rng.random() < 0.3:
        t[sel] += rng.normal(0, 0.02, len(sel))
    return *(_clip(x, y, t, L)), []


# ---------------------------------------------------------------------------
# Structured moves: operate on whole orientation groups ("arms"/bands), rows
# and local clusters instead of uniform random perturbations.
# ---------------------------------------------------------------------------

def orientation_groups(x, y, t, tol=0.03, min_size=4):
    """Cluster tiles by orientation modulo pi/2 (a square is 90-deg symmetric).

    Returns a list of index arrays (largest first).  A "twisted band" whose
    angle drifts slowly is kept together because the clustering is by gap.
    """
    n = len(t)
    if n == 0:
        return []
    tm = ((t + np.pi / 4) % (np.pi / 2)) - np.pi / 4
    order = np.argsort(tm)
    groups = []
    cur = [int(order[0])]
    for idx in order[1:]:
        idx = int(idx)
        if tm[idx] - tm[cur[-1]] < tol:
            cur.append(idx)
        else:
            groups.append(np.asarray(cur, np.int64))
            cur = [idx]
    groups.append(np.asarray(cur, np.int64))
    if len(groups) > 1 and (tm[order[0]] + np.pi / 2 - tm[order[-1]]) < tol:
        groups[0] = np.concatenate([groups[-1], groups[0]])
        groups.pop()
    groups = [g for g in groups if len(g) >= min_size]
    groups.sort(key=len, reverse=True)
    return groups


def _group_theta(t, g):
    """Mean orientation of a group after unwrapping the pi/2 symmetry."""
    th0 = float(t[g[0]])
    k = np.round((t[g] - th0) / (np.pi / 2))
    return float(np.mean(t[g] - k * np.pi / 2))


def _pick_group(x, y, t, rng, want_big=0.6):
    gs = orientation_groups(x, y, t)
    if not gs:
        return None
    if rng.random() < want_big:
        return gs[0]
    return gs[int(rng.integers(len(gs)))]


def _band_reangle(x, y, t, rng, L):
    """Rigidly change the tilt of one orientation group about its centroid."""
    g = _pick_group(x, y, t, rng)
    if g is None:
        return _cl_jiggle(x, y, t, rng, L)
    delta = float(rng.choice([-1.0, 1.0])) * rng.uniform(0.001, 0.03)
    cx, cy = float(x[g].mean()), float(y[g].mean())
    ca, sa = math.cos(delta), math.sin(delta)
    x = x.copy(); y = y.copy(); t = t.copy()
    dx, dy = x[g] - cx, y[g] - cy
    x[g] = cx + dx * ca - dy * sa
    y[g] = cy + dx * sa + dy * ca
    t[g] += delta
    return x, y, t, []


def _g_translate(x, y, t, rng, L):
    """Translate one orientation group as a block."""
    g = _pick_group(x, y, t, rng)
    if g is None:
        return _cl_jiggle(x, y, t, rng, L)
    ang = rng.uniform(0, 2 * np.pi)
    mag = rng.uniform(0.01, 0.15)
    x = x.copy(); y = y.copy(); t = t.copy()
    x[g] += mag * math.cos(ang)
    y[g] += mag * math.sin(ang)
    return x, y, t, []


def _row_slide(x, y, t, rng, L):
    """Slide one whole row of an orientation group along its own direction."""
    g = _pick_group(x, y, t, rng)
    if g is None or len(g) < 4:
        return _cl_jiggle(x, y, t, rng, L)
    th = _group_theta(t, g)
    u = np.array([math.cos(th), math.sin(th)])
    v = np.array([-math.sin(th), math.cos(th)])
    if rng.random() < 0.5:
        u, v = v, u
    b = x[g] * v[0] + y[g] * v[1]
    order = np.argsort(b)
    cuts = np.where(np.diff(b[order]) > 0.5)[0]
    rows = np.split(order, cuts + 1)
    big = [r for r in rows if len(r) >= 3]
    if not big:
        return _cl_jiggle(x, y, t, rng, L)
    row = g[big[int(rng.integers(len(big)))]]
    if rng.random() < 0.3:
        delta = float(rng.choice([-1.0, 1.0])) * 1.0
    else:
        delta = float(rng.choice([-1.0, 1.0])) * rng.uniform(0.02, 0.5)
    x = x.copy(); y = y.copy(); t = t.copy()
    x[row] += delta * u[0]
    y[row] += delta * u[1]
    if rng.random() < 0.25:
        t[row] += rng.normal(0, 0.005, len(row))
    return x, y, t, []


def _g_mirror(x, y, t, rng, L):
    """Mirror one orientation group (positions + angles), or angles only."""
    g = _pick_group(x, y, t, rng)
    if g is None:
        return _cl_jiggle(x, y, t, rng, L)
    cx, cy = float(x[g].mean()), float(y[g].mean())
    x = x.copy(); y = y.copy(); t = t.copy()
    mode = int(rng.integers(3))
    if mode == 0:      # mirror across a vertical line
        x[g] = 2 * cx - x[g]
        t[g] = math.pi - t[g]
    elif mode == 1:    # mirror across a horizontal line
        y[g] = 2 * cy - y[g]
        t[g] = -t[g]
    else:              # chirality flip only (angle sign)
        t[g] = -t[g]
    return x, y, t, []


def _twist(x, y, t, rng, L):
    """Add a linear angle gradient (twist) across one orientation group."""
    g = _pick_group(x, y, t, rng)
    if g is None or len(g) < 4:
        return _cl_jiggle(x, y, t, rng, L)
    th = _group_theta(t, g)
    u = np.array([math.cos(th), math.sin(th)])
    v = np.array([-math.sin(th), math.cos(th)])
    a = x[g] * u[0] + y[g] * u[1]
    b = x[g] * v[0] + y[g] * v[1]
    coord = a - a.mean() if rng.random() < 0.5 else b - b.mean()
    alpha = float(rng.choice([-1.0, 1.0])) * rng.uniform(0.001, 0.02)
    t = t.copy()
    t[g] += alpha * coord
    return x.copy(), y.copy(), t, []


def _g_scale(x, y, t, rng, L):
    """Anisotropically stretch / shrink one orientation group in its frame."""
    g = _pick_group(x, y, t, rng)
    if g is None or len(g) < 4:
        return _cl_jiggle(x, y, t, rng, L)
    th = _group_theta(t, g)
    u = np.array([math.cos(th), math.sin(th)])
    v = np.array([-math.sin(th), math.cos(th)])
    cx, cy = float(x[g].mean()), float(y[g].mean())
    x = x.copy(); y = y.copy(); t = t.copy()
    d = rng.uniform(0.002, 0.03) * float(rng.choice([-1.0, 1.0]))
    if rng.random() < 0.5:
        du, dv = 1 + d, 1 - d
    else:
        du, dv = 1 + d, 1.0
    rel = np.stack([x[g] - cx, y[g] - cy], 1)
    a = rel @ u
    b = rel @ v
    rel2 = np.outer(a * du, u) + np.outer(b * dv, v)
    x[g] = cx + rel2[:, 0]
    y[g] = cy + rel2[:, 1]
    return x, y, t, []


def _band_reangle_gentle(x, y, t, rng, L):
    """Gentle homotopy step: tiny rigid tilt change of one orientation group."""
    g = _pick_group(x, y, t, rng)
    if g is None:
        return _jiggle_small(x, y, t, rng, L)
    delta = float(rng.choice([-1.0, 1.0])) * rng.uniform(0.0002, 0.003)
    cx, cy = float(x[g].mean()), float(y[g].mean())
    ca, sa = math.cos(delta), math.sin(delta)
    x = x.copy(); y = y.copy(); t = t.copy()
    dx, dy = x[g] - cx, y[g] - cy
    x[g] = cx + dx * ca - dy * sa
    y[g] = cy + dx * sa + dy * ca
    t[g] += delta
    return x, y, t, []


def _row_slide_gentle(x, y, t, rng, L):
    """Gentle homotopy step: small slide of one row of an orientation group."""
    g = _pick_group(x, y, t, rng)
    if g is None or len(g) < 4:
        return _jiggle_small(x, y, t, rng, L)
    th = _group_theta(t, g)
    u = np.array([math.cos(th), math.sin(th)])
    v = np.array([-math.sin(th), math.cos(th)])
    if rng.random() < 0.5:
        u, v = v, u
    b = x[g] * v[0] + y[g] * v[1]
    order = np.argsort(b)
    cuts = np.where(np.diff(b[order]) > 0.5)[0]
    rows = np.split(order, cuts + 1)
    big = [r for r in rows if len(r) >= 3]
    if not big:
        return _jiggle_small(x, y, t, rng, L)
    row = g[big[int(rng.integers(len(big)))]]
    delta = float(rng.choice([-1.0, 1.0])) * rng.uniform(0.005, 0.06)
    x = x.copy(); y = y.copy(); t = t.copy()
    x[row] += delta * u[0]
    y[row] += delta * u[1]
    return x, y, t, []


def _g_translate_gentle(x, y, t, rng, L):
    g = _pick_group(x, y, t, rng)
    if g is None:
        return _jiggle_small(x, y, t, rng, L)
    ang = rng.uniform(0, 2 * np.pi)
    mag = rng.uniform(0.002, 0.02)
    x = x.copy(); y = y.copy(); t = t.copy()
    x[g] += mag * math.cos(ang)
    y[g] += mag * math.sin(ang)
    return x, y, t, []


def _g_scale_gentle(x, y, t, rng, L):
    g = _pick_group(x, y, t, rng)
    if g is None or len(g) < 4:
        return _jiggle_small(x, y, t, rng, L)
    th = _group_theta(t, g)
    u = np.array([math.cos(th), math.sin(th)])
    v = np.array([-math.sin(th), math.cos(th)])
    cx, cy = float(x[g].mean()), float(y[g].mean())
    x = x.copy(); y = y.copy(); t = t.copy()
    d = rng.uniform(0.0005, 0.005) * float(rng.choice([-1.0, 1.0]))
    du, dv = (1 + d, 1 - d) if rng.random() < 0.5 else (1 + d, 1.0)
    rel = np.stack([x[g] - cx, y[g] - cy], 1)
    a = rel @ u
    b = rel @ v
    rel2 = np.outer(a * du, u) + np.outer(b * dv, v)
    x[g] = cx + rel2[:, 0]
    y[g] = cy + rel2[:, 1]
    return x, y, t, []


def _twist_gentle(x, y, t, rng, L):
    g = _pick_group(x, y, t, rng)
    if g is None or len(g) < 4:
        return _jiggle_small(x, y, t, rng, L)
    th = _group_theta(t, g)
    u = np.array([math.cos(th), math.sin(th)])
    v = np.array([-math.sin(th), math.cos(th)])
    a = x[g] * u[0] + y[g] * u[1]
    b = x[g] * v[0] + y[g] * v[1]
    coord = a - a.mean() if rng.random() < 0.5 else b - b.mean()
    alpha = float(rng.choice([-1.0, 1.0])) * rng.uniform(0.0002, 0.003)
    t = t.copy()
    t[g] += alpha * coord
    return x.copy(), y.copy(), t, []


def _jiggle_small(x, y, t, rng, L):
    """Very local jiggle of 2-5 neighbouring tiles."""
    n = len(x)
    i = int(rng.integers(n))
    cl = knn(x, y, i, int(rng.integers(2, 5)))
    x = x.copy(); y = y.copy(); t = t.copy()
    x[cl] += rng.normal(0, 0.02, len(cl))
    y[cl] += rng.normal(0, 0.02, len(cl))
    t[cl] += rng.normal(0, 0.03, len(cl))
    return x, y, t, []


def _twist_small(x, y, t, rng, L):
    """Small rigid rotation of a small cluster (3-8 tiles)."""
    n = len(x)
    i = int(rng.integers(n))
    cl = knn(x, y, i, int(rng.integers(3, 8)))
    a = float(rng.choice([-1.0, 1.0])) * rng.uniform(0.01, 0.15)
    cx, cy = x[cl].mean(), y[cl].mean()
    x = x.copy(); y = y.copy(); t = t.copy()
    dx, dy = x[cl] - cx, y[cl] - cy
    x[cl] = cx + dx * math.cos(a) - dy * math.sin(a)
    y[cl] = cy + dx * math.sin(a) + dy * math.cos(a)
    t[cl] += a
    return x, y, t, []


_PERTURB = {
    'row_slide': _row_slide, 'band_reangle': _band_reangle,
    'g_mirror': _g_mirror, 'twist': _twist, 'g_translate': _g_translate,
    'band_reangle_gentle': _band_reangle_gentle,
    'row_slide_gentle': _row_slide_gentle,
    'g_translate_gentle': _g_translate_gentle,
    'g_scale_gentle': _g_scale_gentle,
    'twist_gentle': _twist_gentle,
    'g_scale': _g_scale, 'jiggle_small': _jiggle_small,
    'twist_small': _twist_small,
    'rot1': _rot1, 'cl_jiggle': _cl_jiggle, 'cl_rot': _cl_rot,
    'rigid_region': _rigid_region, 'teleport': _teleport,
    'copy_angle': _copy_angle, 'reseed': _reseed,
    'band_reseed': _band_reseed, 'band_angle': _band_angle,
    'pin1': _pin1, 'pin2': _pin2, 'affine': _affine,
    'angle_offset': _angle_offset, 'swap': _swap,
    'strip_shift': _strip_shift,
}


def perturb(x, y, t, rng, L, kinds=None):
    """Apply a random perturbation; returns (px, py, pt, kind, pinned)."""
    if kinds is None:
        kinds = KINDS
    kind = str(kinds[int(rng.integers(len(kinds)))])
    px, py, pt, pinned = _PERTURB[kind](x, y, t, rng, L)
    return px, py, pt, kind, pinned


# ---------------------------------------------------------------------------
# Quench: perturbed layout -> relax -> squeeze -> (deep squeeze -> finalize)
# ---------------------------------------------------------------------------

def _grow_for(kind, rng):
    if kind == 'band_angle':
        return 5e-3
    if kind == 'pin1' or kind == 'pin2':
        return float(rng.uniform(1e-2, 4e-2))
    if kind in BIG_KINDS:
        return 2e-2
    return 1e-3


def quench(px, py, pt, Lcur, kind, pinned, rng, max_iter_big=8000,
           max_iter_small=4000, tol_e=1e-24):
    """Relax + squeeze a perturbed layout.  Returns (L, x, y, t) or None."""
    n = len(px)
    gk = _grow_for(kind, rng)
    Sg = Lcur * (1.0 + gk)
    fixed = None
    if pinned:
        fixed = np.zeros(n, np.int64)
        fixed[np.asarray(pinned, np.int64)] = 2
    big = kind in BIG_KINDS
    ok, rx, ry, rt, E = relax_at(px, py, pt, Sg,
                                 max_iter=(max_iter_big if big else max_iter_small),
                                 tolE=tol_e, fixed=fixed)
    if not ok:
        return None
    S, x2, y2, t2 = squeeze(rx, ry, rt, rel0=gk / 2, rel_min=1e-6,
                            max_iter=4000, max_tries=50)
    L2 = core.side(x2, y2, t2)
    return L2, x2, y2, t2


def probe_quench(px, py, pt, Lcur, kind, pinned, rng, max_iter=2000,
                 tol_e=1e-22, rel_probe=2e-6):
    """Cheap "is this perturbed basin better?" probe.

    Instead of running the full adaptive squeeze loop we only ask L-BFGS three
    questions: (1) relax the perturbed state in a box that is ``gk`` larger,
    (2) can it be squeezed back to the current side ``Lcur``, and (3) can it be
    squeezed a tiny bit *below* ``Lcur`` (``rel_probe``)?  Only a "yes" to all
    three is worth a deep squeeze.  Returns ``(St, x, y, t)`` or ``None``.
    """
    n = len(px)
    gk = _grow_for(kind, rng)
    fixed = None
    if pinned:
        fixed = np.zeros(n, np.int64)
        fixed[np.asarray(pinned, np.int64)] = 2
    ok, rx, ry, rt, E = relax_at(px, py, pt, Lcur * (1.0 + gk),
                                 max_iter=max_iter, tolE=tol_e, fixed=fixed)
    if not ok:
        return None
    ok, x1, y1, t1, E = relax_at(rx, ry, rt, Lcur, max_iter=max_iter, tolE=tol_e)
    if not ok:
        return None
    St = Lcur * (1.0 - rel_probe)
    ok, x2, y2, t2, E = relax_at(x1, y1, t1, St, max_iter=max_iter, tolE=tol_e)
    if not ok:
        return None
    return St, x2, y2, t2


# ---------------------------------------------------------------------------
# Runner
# ---------------------------------------------------------------------------

def _certify_candidate(x, y, t, L0, certify=True):
    """Finalize, triage and (optionally) certify; returns (rec, array|None)."""
    Lf, fx, fy, ft, ok = finalize(x, y, t, tol=2e-12)
    rec = dict(L_final=float(Lf), finalize_ok=bool(ok))
    arr = None
    if ok and L0 - Lf > 1e-12 and core.triage_ok(fx, fy, ft):
        if certify:
            cok, cL, why = core.certify_arrays(fx, fy, ft)
            rec.update(certified=bool(cok), L_certified=float(cL) if cok else None,
                       certify_reason=why)
            if cok and L0 - cL > 1e-12:
                arr = np.stack([fx, fy, ft], axis=1)
        else:
            arr = np.stack([fx, fy, ft], axis=1)
    return rec, arr


def run(n, x, y, t, budget_s, seed, mode='lns', kinds=None, time_limit=None,
        polish_on_improve=False, polish_time=8.0, log=print,
        T0=None, T1=None, restart_frac=3e-3, verbose_every=0,
        progress=None, quench_mode='full', rel_probe=2e-6,
        probe_max_iter=2000, deep_rel0=1e-5, deep_rel_min=1e-9,
        deep_max_iter=6000, deep_max_tries=40):
    """Run LNS/BH for ``budget_s`` seconds from a layout.

    ``quench_mode='full'`` runs relax + the adaptive squeeze loop for every
    trial (slow, thorough); ``quench_mode='probe'`` uses :func:`probe_quench`
    to filter perturbations cheaply and only deep-squeezes promising ones.

    Returns a dict with the best layout, L before/after and trial statistics.
    """
    rng = np.random.default_rng(seed)
    x, y, t = core.normalize(np.asarray(x, float).copy(),
                             np.asarray(y, float).copy(),
                             np.asarray(t, float).copy())
    L0 = core.side(x, y, t)
    Lbest = L0
    cur = (x.copy(), y.copy(), t.copy())
    Lcur = L0
    best = (x.copy(), y.copy(), t.copy())
    t_start = time.time()
    t_end = t_start + budget_s
    if T0 is None:
        T0 = 1e-4
    if T1 is None:
        T1 = 2e-6
    trials = 0
    relaxed = 0
    accepted = 0
    improved = 0
    kind_trials = {k: 0 for k in (kinds if kinds else KINDS)}
    kind_wins = {k: 0 for k in kind_trials}
    last_improve = t_start
    best_L_hist = []
    while time.time() < t_end:
        frac = (time.time() - t_start) / budget_s
        px, py, pt, kind, pinned = perturb(*cur, rng, Lcur, kinds)
        if quench_mode == 'probe':
            q = probe_quench(px, py, pt, Lcur, kind, pinned, rng,
                             max_iter=probe_max_iter, rel_probe=rel_probe)
        else:
            q = quench(px, py, pt, Lcur, kind, pinned, rng)
        trials += 1
        kind_trials[kind] = kind_trials.get(kind, 0) + 1
        if q is None:
            continue
        relaxed += 1
        L2, x2, y2, t2 = q
        L2 = core.side(x2, y2, t2)
        # candidate acceptance for the current chain
        if mode == 'bh':
            T = math.exp(math.log(T0) + (math.log(T1) - math.log(T0)) * frac)
            if L2 < Lcur or rng.random() < math.exp(-(L2 - Lcur) / T):
                cur = (x2.copy(), y2.copy(), t2.copy())
                Lcur = L2
                accepted += 1
        else:
            if L2 < Lcur - 1e-12:
                cur = (x2.copy(), y2.copy(), t2.copy())
                Lcur = L2
                accepted += 1
        # deep squeeze / finalize / SLP whenever we beat the best
        if L2 < Lbest * (1 - 2e-9):
            S3, x3, y3, t3 = squeeze(x2, y2, t2, rel0=deep_rel0,
                                      rel_min=deep_rel_min,
                                      max_iter=deep_max_iter, max_tries=deep_max_tries)
            L3, fx, fy, ft, ok3 = finalize(x3, y3, t3, tol=2e-12)
            if ok3 and L3 < Lbest - 1e-10:
                if polish_on_improve:
                    try:
                        px3, py3, pt3, L4 = slp.polish(
                            fx, fy, ft, iters=60, r0=1e-2, tol_sep=1e-12,
                            time_limit=polish_time, margin_mode='quad',
                            options={'time_limit': 5.0})
                        L4f, fx4, fy4, ft4, ok4 = finalize(px3, py3, pt3, tol=2e-12)
                        if ok4 and L4f < L3 - 1e-12:
                            L3, fx, fy, ft = L4f, fx4, fy4, ft4
                    except Exception:
                        pass
                if L3 < Lbest - 1e-10:
                    gain = Lbest - L3
                    Lbest = L3
                    best = (fx.copy(), fy.copy(), ft.copy())
                    cur = (fx.copy(), fy.copy(), ft.copy())
                    Lcur = L3
                    improved += 1
                    kind_wins[kind] = kind_wins.get(kind, 0) + 1
                    last_improve = time.time()
                    best_L_hist.append((time.time() - t_start, L3))
                    msg = (f'[n={n} seed={seed} {mode}] t={time.time()-t_start:.0f}s '
                           f'trial={trials} kind={kind}: {L0:.9f} -> {L3:.9f} '
                           f'(gain {L0-L3:.3e})')
                    if log is not None:
                        log(msg)
        # restart from best after wandering too far / too long without progress
        if Lcur > Lbest * (1 + restart_frac) or (time.time() - last_improve > 600):
            cur = (best[0].copy(), best[1].copy(), best[2].copy())
            Lcur = Lbest
            last_improve = time.time()
        if verbose_every and progress is not None and trials % verbose_every == 0:
            progress(dict(n=n, trials=trials, Lbest=Lbest, Lcur=Lcur,
                          elapsed=time.time() - t_start))
    out = dict(n=int(n), seed=int(seed), mode=mode, budget_s=float(budget_s),
               quench_mode=quench_mode, rel_probe=float(rel_probe),
               L0=float(L0), Lbest=float(Lbest), gain=float(L0 - Lbest),
               trials=trials, relaxed=relaxed, accepted=accepted,
               improved=improved, elapsed=float(time.time() - t_start),
               kind_trials=kind_trials, kind_wins=kind_wins,
               best_history=best_L_hist)
    return out, best[0], best[1], best[2]


# ---------------------------------------------------------------------------
# CLI (single-n smoke test)
# ---------------------------------------------------------------------------

def main(argv=None):
    ap = argparse.ArgumentParser(description='LNS / basin hopping smoke test')
    ap.add_argument('--n', type=int, default=304)
    ap.add_argument('--budget', type=float, default=60.0)
    ap.add_argument('--seed', type=int, default=1)
    ap.add_argument('--mode', default='lns', choices=['lns', 'bh'])
    ap.add_argument('--kinds', default=None,
                    help='comma-separated subset of perturbation kinds')
    ap.add_argument('--polish', action='store_true')
    ap.add_argument('--quench-mode', default='full', choices=['full', 'probe'])
    ap.add_argument('--rel-probe', type=float, default=2e-6)
    ap.add_argument('--probe-max-iter', type=int, default=2000)
    ap.add_argument('--submission',
                    default='submissions/rectangular_core-score-22.793335259.csv')
    ap.add_argument('--save', default=None)
    ap.add_argument('--certify', action='store_true')
    args = ap.parse_args(argv)
    lay = core.load_submission(args.submission)
    a = lay[args.n]
    kinds = tuple(s.strip() for s in args.kinds.split(',')) if args.kinds else None
    rec, bx, by, bt = run(args.n, a[:, 0], a[:, 1], a[:, 2], args.budget,
                          args.seed, mode=args.mode, kinds=kinds,
                          polish_on_improve=args.polish,
                          quench_mode=args.quench_mode,
                          rel_probe=args.rel_probe,
                          probe_max_iter=args.probe_max_iter)
    print(json.dumps({k: v for k, v in rec.items() if k != 'best_history'}, indent=1))
    rec2, arr = _certify_candidate(bx, by, bt, rec['L0'], certify=args.certify)
    print('certify:', rec2)
    if arr is not None and args.save:
        np.save(args.save, arr)
        print('saved', args.save, arr.shape)
    return rec, rec2


if __name__ == '__main__':
    main()
