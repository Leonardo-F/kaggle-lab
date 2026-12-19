"""S2 direction B: staircase-fault geometry models (dev only: n=131/155).

Model
-----
Start from a k x k grid of upright unit squares (centres ``(i+0.5, j+0.5)``).

* ``A = {i+j <= cut_a}`` is translated by ``(-a, -a)``;
* ``B = {i+j >= cut_b}`` is translated by ``(+a, +a)``;
* the diagonal band ``cut_a < i+j < cut_b`` is deleted (it is the free
  corridor).  ``cut_b = cut_a + 1`` keeps all k*k upright squares and leaves
  only the *shift-created* gap.

The bounding box is ``k + 2a`` (all upright squares are axis aligned).
``a = 1/2`` gives side ``k+1`` exactly; ``a < 1/2`` gives ``k+2a < k+1``.

The corridor is filled with unit squares at arbitrary angle.  A placement
``(x, y, theta)`` is legal iff the square lies inside the bounding box and
does not overlap any upright square.  Both tests are exact 2D SAT (axes of
both polygons).  Candidate placements are sampled on a centre lattice and
over a discretised angle set; a maximum independent set over the conflict
graph is solved with ``scipy.optimize.milp`` (HiGHS).

IMPORTANT: an earlier prototype checked only the *rotated* square's two axes
against the upright cells (it dropped the cell's x/y axes) and therefore
reported 10-14 "legal" tilted squares at a=0.44..0.48.  Those layouts had
real overlaps (core.min_sep = -0.177) and are VOID.  ``legal_mask`` below
checks all four SAT axes; the exhaustive scan at a=0.5 for cut_a=10,
cut_b=11 returns 0 legal tilted placements (see faultline_notes.md).
"""
from __future__ import annotations

import math

import numpy as np

from research.frontier import core

SQRT2 = math.sqrt(2.0)


# ---------------------------------------------------------------------------
# Geometry
# ---------------------------------------------------------------------------

def partition_cells(k, cut_a, cut_b, shift):
    """Upright cell centres after the staircase split.

    ``A = {i+j <= cut_a}`` is shifted by ``(-shift, -shift)``;
    ``B = {i+j >= cut_b}`` is shifted by ``(+shift, +shift)``.
    Cells with ``cut_a < i+j < cut_b`` are removed.
    Returns ``occ (m,2), lo, hi`` where ``[lo, hi]`` is the bounding box.
    """
    xs, ys = [], []
    for i in range(k):
        for j in range(k):
            s = i + j
            if s <= cut_a:
                xs.append(i + 0.5 - shift)
                ys.append(j + 0.5 - shift)
            elif s >= cut_b:
                xs.append(i + 0.5 + shift)
                ys.append(j + 0.5 + shift)
    occ = np.stack([xs, ys], axis=1) if xs else np.zeros((0, 2))
    if len(occ) == 0:
        raise ValueError('empty partition')
    lo = float(occ.min() - 0.5)
    hi = float(occ.max() + 0.5)
    return occ, lo, hi


def half_extent(theta):
    """Half extent (same in x and y) of a unit square at angle theta."""
    theta = np.asarray(theta, float)
    return 0.5 * (np.abs(np.cos(theta)) + np.abs(np.sin(theta)))


def legal_mask(cand, occ, lo, hi, tol=1e-12):
    """Exact SAT legality of candidate squares ``cand (m,3)`` vs upright cells.

    ``occ`` holds upright cell centres; each cell occupies
    ``[cx-.5, cx+.5] x [cy-.5, cy+.5]``.  The candidate must also be inside
    ``[lo, hi]^2``.  Returns a bool mask (True = legal, touching is allowed).
    """
    cand = np.asarray(cand, float)
    h = half_extent(cand[:, 2])
    ok = ((cand[:, 0] - h >= lo - tol) & (cand[:, 0] + h <= hi + tol) &
          (cand[:, 1] - h >= lo - tol) & (cand[:, 1] + h <= hi + tol))
    ct = np.cos(cand[:, 2])
    st = np.sin(cand[:, 2])
    cx = cand[:, 0]
    cy = cand[:, 1]
    for c in occ:
        dx = cx - c[0]
        dy = cy - c[1]
        # axes of the upright cell: x and y
        ov = (np.abs(dx) < h + 0.5 - tol) & (np.abs(dy) < h + 0.5 - tol)
        # axes of the candidate: (ct,st) and (-st,ct); candidate radius .5,
        # upright cell radius on either candidate axis equals h.
        for ax, ay in ((ct, st), (-st, ct)):
            proj = np.abs(ax * dx + ay * dy)
            ov &= proj < 0.5 + h - tol
        ok &= ~ov
    return ok


def overlap(a1, a2, tol=1e-12):
    """Exact SAT overlap test for two unit squares ``(x, y, theta)``."""
    dx = a2[0] - a1[0]
    dy = a2[1] - a1[1]
    for ang in (a1[2], a2[2]):
        c, s = math.cos(ang), math.sin(ang)
        for ax, ay in ((c, s), (-s, c)):
            proj = abs(ax * dx + ay * dy)
            r1 = 0.5 * (abs(ax * math.cos(a1[2]) + ay * math.sin(a1[2])) +
                        abs(-ax * math.sin(a1[2]) + ay * math.cos(a1[2])))
            r2 = 0.5 * (abs(ax * math.cos(a2[2]) + ay * math.sin(a2[2])) +
                        abs(-ax * math.sin(a2[2]) + ay * math.cos(a2[2])))
            if proj >= r1 + r2 - tol:
                return False
    return True


# ---------------------------------------------------------------------------
# Candidate generation
# ---------------------------------------------------------------------------

def candidates(k, cut_a, cut_b, shift, degrees, step=0.2, include_axis=True):
    """Legal candidate squares ``(x, y, theta)`` in the fault corridor."""
    occ, lo, hi = partition_cells(k, cut_a, cut_b, shift)
    parts = []
    if include_axis:
        pts = np.arange(math.floor(lo) + 0.5, math.ceil(hi) - 0.5 + 1e-9, 1.0)
        XX, YY = np.meshgrid(pts, pts, indexing='ij')
        axis = np.stack([XX.ravel(), YY.ravel(), np.zeros(XX.size)], axis=1)
        axis = axis[legal_mask(axis, occ, lo, hi)]
        if len(axis):
            parts.append(axis)
    pts = np.arange(lo + 0.001, hi - 0.001, step)
    XX, YY = np.meshgrid(pts, pts, indexing='ij')
    for deg in degrees:
        th = math.radians(deg)
        c = np.stack([XX.ravel(), YY.ravel(), np.full(XX.size, th)], axis=1)
        c = c[legal_mask(c, occ, lo, hi)]
        if len(c):
            parts.append(c)
    cand = np.concatenate(parts) if parts else np.zeros((0, 3))
    return cand, occ, lo, hi


# ---------------------------------------------------------------------------
# Maximum independent set over the conflict graph (MILP / HiGHS)
# ---------------------------------------------------------------------------

def conflict_graph(cand):
    """Sparse conflict matrix: one row per overlapping candidate pair."""
    from scipy.sparse import coo_matrix
    from scipy.spatial import cKDTree

    m = len(cand)
    if m == 0:
        return coo_matrix((0, 0)).tocsr()
    tree = cKDTree(cand[:, :2])
    pairs = np.array(sorted(tree.query_pairs(2.0001)), dtype=int)
    rows, cols, data = [], [], []
    r = 0
    for i, j in pairs:
        if overlap(cand[i], cand[j]):
            rows += [r, r]
            cols += [int(i), int(j)]
            data += [1.0, 1.0]
            r += 1
    return coo_matrix((data, (rows, cols)), shape=(r, m)).tocsr()


def max_packing(cand, time_limit=25.0, verbose=True):
    """Return indices of a max-cardinality non-overlapping candidate subset."""
    from scipy.optimize import Bounds, LinearConstraint, milp

    m = len(cand)
    if m == 0:
        return np.zeros(0, dtype=int)
    A = conflict_graph(cand)
    res = milp(-np.ones(m), integrality=np.ones(m), bounds=Bounds(0, 1),
               constraints=LinearConstraint(A, -np.inf, 1),
               options=dict(time_limit=float(time_limit)))
    if verbose:
        print(f'  MILP candidates={m} conflicts={A.shape[0]} status={res.status} '
              f'message={res.message}', flush=True)
    if res.x is None:
        return None  # no incumbent found within the time limit
    return np.where(res.x > 0.5)[0]


# ---------------------------------------------------------------------------
# Assemble a full n = k*k - deleted + len(tilted) layout
# ---------------------------------------------------------------------------

def build_layout(k, cut_a, cut_b, shift, tilted):
    """Return ``(x, y, t)`` with the upright staircase blocks + ``tilted``."""
    occ, lo, hi = partition_cells(k, cut_a, cut_b, shift)
    tilted = np.asarray(tilted, float).reshape(-1, 3)
    x = np.concatenate([occ[:, 0], tilted[:, 0]])
    y = np.concatenate([occ[:, 1], tilted[:, 1]])
    t = np.concatenate([np.zeros(len(occ)), tilted[:, 2]])
    return x, y, t


def describe(x, y, t):
    return dict(n=int(len(x)), L=float(core.side(x, y, t)),
                min_sep=float(core.min_sep(x, y, t)),
                min_wall=float(core.min_wall(x, y, t)))
