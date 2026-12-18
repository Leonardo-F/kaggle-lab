"""Fault-line gadget DP over our own donor packings.

Method re-implemented from the description in ``_research/tools/fault_dp2.py``
(method only -- no donor coordinates are imported, donors come exclusively
from our own submissions / candidate archives).

Construction
------------
``n = K*K + D`` is packed in a box of side ``K + f``:

* a lower-left "continent" of upright unit cells on the integer lattice,
  described by column heights ``a[0..K-1]``;
* an upper-right continent: the same lattice shifted by ``F = f + (M+2)*E``,
  described by column boundaries ``b[0..K-1]`` (cells ``j >= b[i]`` shifted);
* a descending chain of ``M`` *gadgets* filling the anti-diagonal strip.  A
  gadget is a crop of a donor packing: ``w x h`` lattice cells holding
  ``w*h + dm`` unit squares inside ``[0, w+f] x [0, h+f]``, where ``f`` is the
  ``(w*h+dm)``-th smallest overhang ``r = max(0, xhi-w, yhi-h)`` of the donor
  (after one of the 8 dihedral maps).  Its two free tip lengths are

      ybr = min ylo over selected squares with xhi > w   (right tip bottom)
      xtl = min xlo over selected squares with yhi > h   (top tip left)

  Consecutive gadgets are separated by a seam mode:

      0 : directly below the previous gadget (tips must clear each other)
      Y : one lattice row between the gadgets
      X : one lattice column between the gadgets (buffer column)

The DP minimises ``f`` over states ``(columns used, rows used, surplus, ybr bin
of the last gadget)``.  Feasibility conditions for every seam are derived from
the geometry (see ``_seam_ok`` and ``compose``) and every composed layout is
then verified by ``core.certify_arrays`` (official v20 metric on the exact
decimal text) before it is called certified.

Run from ``competitions/squares-in-squares``::

    ../../.venv/bin/python -m research.frontier.fault_dp \
        --out research/frontier/candidates/fault

Stage outputs (all inside ``--out``): ``gadgets.npz``, ``dp.npz``,
``n{n:04d}.npy`` candidates and ``report.json``.
"""
from __future__ import annotations

import argparse
import json
import math
import time
from pathlib import Path

import numpy as np

from . import core
from .squeeze import finalize, squeeze

FRONTIER_DIR = Path(__file__).resolve().parent
COMPETITION_DIR = FRONTIER_DIR.parents[1]
DEFAULT_BASELINE = COMPETITION_DIR / 'submissions' / 'rectangular_core-score-22.793335259.csv'
DEFAULT_OUT = FRONTIER_DIR / 'candidates' / 'fault'

SYMS = tuple((sx, sy, tr) for sx in (1, -1) for sy in (1, -1) for tr in (0, 1))

# bin lower bounds for the free tip lengths (Ybr / Xtl).  The last bin (1.0)
# is an extension of the reference table: it lets a "no right protrusion"
# gadget (ybr = 9 -> bin 6) satisfy the tip rule for every f <= FMAX.
THR = np.array([0.0, 0.3, 0.45, 0.6, 0.75, 0.9, 1.0])
NB = len(THR)

E = 1e-9  # per-gadget lattice clearance (same convention as the reference)
SCALE = 1.0 + 1e-11  # gadget scale about its own origin opens touching contacts

_T0 = time.time()


def log(*a):
    print(f'{time.strftime("%H:%M:%S")} [{time.time() - _T0:6.1f}s]', *a, flush=True)


# ---------------------------------------------------------------------------
# geometry helpers
# ---------------------------------------------------------------------------

def mapped(sq, sym):
    """Apply one dihedral map to a donor and translate its bbox to the origin.

    Returns ``(sq_mapped, xlo, xhi, ylo, yhi)`` -- same convention as the
    reference tool: angles are mapped too (``t -> t*sx*sy``, negated on
    transpose), the bounding box starts at (0, 0).
    """
    sx, sy, tr = sym
    x = sq[:, 0] * sx
    y = sq[:, 1] * sy
    t = sq[:, 2] * sx * sy
    if tr:
        x, y, t = y, x, -t
    he = 0.5 * (np.abs(np.cos(t)) + np.abs(np.sin(t)))
    x = x - (x - he).min()
    y = y - (y - he).min()
    return np.c_[x, y, t], x - he, x + he, y - he, y + he


def tips_of_order(xlo, xhi, ylo, yhi, order, w, h):
    """Cumulative free tip lengths along a selection order (stable by r)."""
    yb = np.where(xhi[order] > w + 1e-9, ylo[order], np.inf)
    xt = np.where(yhi[order] > h + 1e-9, xlo[order], np.inf)
    return np.minimum.accumulate(yb), np.minimum.accumulate(xt)


def _tip_bins(v):
    return np.maximum(np.searchsorted(THR, v, side='right') - 1, 0).astype(np.int8)


def _keys(G, wmax, dmax):
    """(w,h,dm,qb,qt) -> int64 hash key; w,h,dm fit in fixed bit widths."""
    qb = _tip_bins(G[:, 4])
    qt = _tip_bins(G[:, 5])
    return (((G[:, 0].astype(np.int64) * (wmax + 1) + G[:, 1].astype(np.int64))
             * (dmax + 1) + G[:, 2].astype(np.int64)) * NB + qb) * NB + qt


# ---------------------------------------------------------------------------
# gadget extraction
# ---------------------------------------------------------------------------

def extract_donor(sq, di, wmax, dmax, fmax):
    """All raw gadget rows (w,h,dm,f,ybr,xtl,donor,sym) of one donor."""
    n = len(sq)
    w_all = np.arange(1, wmax + 1)
    chunks = []

    for si, sym in enumerate(SYMS):
        _, xlo, xhi, ylo, yhi = mapped(sq, sym)
        lceil = int(math.ceil(max(xhi.max(), yhi.max())))
        hmax = min(wmax, lceil)
        wuse = w_all[:min(wmax, lceil)]
        for h in range(1, hmax + 1):
            # overhang r_i(w) = max(xhi_i - w, yhi_i - h, 0)
            r = np.maximum(np.maximum(xhi[:, None] - wuse[None, :], (yhi - h)[:, None]), 0.0)
            cnt = (r <= fmax).sum(axis=0)  # number of squares with r <= fmax
            okcol = (cnt > wuse * h) & (wuse * h < n)
            for wi in np.nonzero(okcol)[0]:
                w = int(wuse[wi])
                m = int(cnt[wi])
                nd = min(dmax, m - w * h)
                act = np.nonzero(r[:, wi] <= fmax)[0]
                rr = r[act, wi]
                o = np.argsort(rr, kind='stable')
                sel = act[o]
                rs = rr[o]
                # free tip lengths over the selected prefix
                yb = np.where(xhi[sel] > w + 1e-9, ylo[sel], np.inf)
                xt = np.where(yhi[sel] > h + 1e-9, xlo[sel], np.inf)
                ybr = np.minimum.accumulate(yb)[w * h:w * h + nd]
                xtl = np.minimum.accumulate(xt)[w * h:w * h + nd]
                f = rs[w * h:w * h + nd]
                keep = f <= fmax
                if not keep.any():
                    continue
                k = int(keep.sum())
                f = f[:k]
                ybr = ybr[:k]
                xtl = xtl[:k]
                dm = np.arange(1, k + 1)
                chunks.append(np.column_stack((
                    np.full(k, w, np.float64), np.full(k, h, np.float64),
                    dm.astype(np.float64), f,
                    np.minimum(ybr, 9.0), np.minimum(xtl, 9.0),
                    np.full(k, di, np.float64), np.full(k, si, np.float64),
                )))
    if not chunks:
        return np.zeros((0, 8))
    return np.concatenate(chunks)


def extract_gadgets(donors, wmax=31, dmax=62, fmax=0.97, log_every=50):
    """Extract + per-key dedupe (min f) over all donors.

    Returns G (n_gadgets, 8): w, h, dm, f, ybr, xtl, donor index, sym index.
    """
    tables = []
    nraw = 0
    for di, (n, sq) in enumerate(donors):
        P = extract_donor(sq, di, wmax, dmax, fmax)
        if not len(P):
            continue
        nraw += len(P)
        key = _keys(P, wmax, dmax)
        o = np.lexsort((P[:, 3], key))
        first = np.r_[True, key[o][1:] != key[o][:-1]]
        tables.append(P[o][first])
        if log_every and (di + 1) % log_every == 0:
            log(f'extract: donor {di + 1}/{len(donors)} raw rows {nraw} keys {sum(len(t) for t in tables)}')
    if not tables:
        return np.zeros((0, 8)), 0
    G = np.concatenate(tables)
    key = _keys(G, wmax, dmax)
    o = np.lexsort((G[:, 3], key))  # by key, then f
    first = np.r_[True, key[o][1:] != key[o][:-1]]
    G = G[o][first]
    # deterministic order by (w,h,dm,qb,qt)
    return G, nraw


def dominance_filter(G, wmax, dmax):
    """Drop gadgets dominated by one with <=w, <=h, >=dm, >= bins, <= f."""
    if not len(G):
        return G
    M = np.full((wmax + 2, wmax + 2, dmax + 2, NB, NB), np.inf)
    qb = _tip_bins(G[:, 4]).astype(int)
    qt = _tip_bins(G[:, 5]).astype(int)
    for r in range(len(G)):
        w, h, d = int(G[r, 0]), int(G[r, 1]), int(G[r, 2])
        if G[r, 3] < M[w, h, d, qb[r], qt[r]]:
            M[w, h, d, qb[r], qt[r]] = G[r, 3]
    for ax in (0, 1):
        M = np.minimum.accumulate(M, axis=ax)
    for ax in (2, 3, 4):
        M = np.flip(np.minimum.accumulate(np.flip(M, axis=ax), axis=ax), axis=ax)
    keep = G[:, 3] <= M[G[:, 0].astype(int), G[:, 1].astype(int), G[:, 2].astype(int), qb, qt] + 1e-15
    return G[keep]


# ---------------------------------------------------------------------------
# DP
# ---------------------------------------------------------------------------

def run_dp(G, wmax=31, dmax=62):
    """DP over (columns, rows, surplus, ybr-bin).

    dp[cw, ch, d, q] = minimum possible max-f of a chain ending with a gadget
    whose ybr bin is q, occupying cw columns, ch rows and d surplus units.
    Parent pointers PG (gadget id), PM (seam mode), PQ (previous q) rebuild the
    chain.  Seam conditions:

    mode 0 (corner touch):  ybr_prev >= f_new + E  or  xtl_new >= f_prev + E
    mode Y (one row gap) :  always safe (f < 1)
    mode X (one col gap) :  an integer buffer boundary t must satisfy
        t in [oy_prev + h_prev + f_prev - F, oy_prev + min(h_prev, floor(ybr_prev))]
        ->  min(h_prev, floor(ybr_prev)) + max(f_prev, f_new) >= h_prev + f_prev

    The reference tool used THR[q] as a coarse lower bound on ybr_prev and
    -- for mode X -- set the buffer column boundary to ``oy_prev``, which is
    only valid when h_prev + f_prev <= F.  Here the previous gadget's actual
    tips are read from the parent pointer and the buffer boundary is chosen
    inside the valid interval (see ``compose``).
    """
    gw = G[:, 0].astype(np.int32)
    gh = G[:, 1].astype(np.int32)
    gd = G[:, 2].astype(np.int32)
    gf = G[:, 3].astype(np.float64)
    gybr = G[:, 4].astype(np.float64)
    gxtl = G[:, 5].astype(np.float64)
    gq = _tip_bins(G[:, 4])
    ng = len(G)

    shape = (wmax + 1, wmax + 1, dmax + 1, NB)
    dp = np.full(shape, np.inf)
    PG = np.full(shape, -1, np.int32)
    PM = np.zeros(shape, np.int8)
    PQ = np.zeros(shape, np.int8)
    dp[0, 0, 0, NB - 1] = 0.0

    def relax(dst_cw, ch0, d0, q_new, vals, qprev, gid, mode, ok):
        """vals / qprev are (H, D) minima over the previous q at src states."""
        hmax_, dmax_ = vals.shape
        tgt = dp[dst_cw, ch0:ch0 + hmax_, d0:d0 + dmax_, q_new]
        better = ok & (vals < tgt)
        if not better.any():
            return
        tgt[better] = vals[better]
        PG[dst_cw, ch0:ch0 + hmax_, d0:d0 + dmax_, q_new][better] = gid
        PM[dst_cw, ch0:ch0 + hmax_, d0:d0 + dmax_, q_new][better] = mode
        PQ[dst_cw, ch0:ch0 + hmax_, d0:d0 + dmax_, q_new][better] = qprev[better]

    for cw in range(wmax + 1):
        cur = dp[cw]
        if not np.isfinite(cur).any():
            continue
        # actual tips of the last gadget of every state's best chain
        pg = PG[cw]
        has_prev = pg >= 0
        safe = np.maximum(pg, 0)
        lh = np.where(has_prev, gw[safe], 0).astype(np.float64)
        lf = np.where(has_prev, gf[safe], 0.0)
        lyb = np.where(has_prev, gybr[safe], 0.0)
        floor_yb = np.minimum(lh, np.floor(lyb))

        for g in range(ng):
            w, h, d = int(gw[g]), int(gh[g]), int(gd[g])
            f = float(gf[g])
            if cw + w > wmax:
                continue
            hlim = wmax + 1 - h        # ch_old range (ch_new = ch_old + h)
            dlim = dmax + 1 - d
            if hlim <= 0 or dlim <= 0:
                continue
            src = cur[:hlim, :dlim]
            val = np.maximum(src, f)

            # ---- mode 0: touching corners ---------------------------------
            if cw == 0:
                ok0 = np.ones((hlim, dlim, NB), bool)
            else:
                ok0 = ((lyb[:hlim, :dlim] >= f + E) |
                       (gxtl[g] >= src + E))
            masked = np.where(ok0, val, np.inf)
            vals = masked.min(axis=2)
            qprev = masked.argmin(axis=2).astype(np.int8)
            relax(cw + w, h, d, gq[g], vals, qprev, g, 0, np.isfinite(vals))

            if cw == 0:
                continue  # a chain starts with its first gadget, no gap before it

            # ---- mode Y: one lattice row between the gadgets ---------------
            if h + 1 <= wmax:
                hlimY = wmax - h
                srcY = cur[:hlimY, :dlim]
                valY = np.maximum(srcY, f)
                valsY = valY.min(axis=2)
                qprevY = valY.argmin(axis=2).astype(np.int8)
                relax(cw + w, h + 1, d, gq[g], valsY, qprevY, g, 2, np.isfinite(valsY))

            # ---- mode X: one lattice column (buffer) between gadgets -------
            if cw + w + 1 <= wmax:
                okX = (floor_yb[:hlim, :dlim] + val >= lh[:hlim, :dlim] + lf[:hlim, :dlim])
                maskedX = np.where(okX, val, np.inf)
                valsX = maskedX.min(axis=2)
                if np.isfinite(valsX).any():
                    qprevX = maskedX.argmin(axis=2).astype(np.int8)
                    relax(cw + w + 1, h, d, gq[g], valsX, qprevX, g, 1, np.isfinite(valsX))
    return dp, PG, PM, PQ


def best_states(dp, K, D, limit=8):
    """Finite (f, cw, ch, q) entries for surplus D inside the K x K budget."""
    sub = dp[:K + 1, :K + 1, D, :]
    flat = sub.ravel()
    idx = np.nonzero(np.isfinite(flat))[0]
    if not len(idx):
        return []
    vals = flat[idx]
    o = np.argsort(vals, kind='stable')[:limit]
    out = []
    for j in o:
        cw, ch, q = np.unravel_index(int(idx[j]), sub.shape)
        out.append((float(vals[j]), int(cw), int(ch), int(q)))
    return out


def reconstruct(PG, PM, PQ, G, cw, ch, d, q):
    """Rebuild one chain [(gadget id, seam mode)] from a DP state."""
    out = []
    while cw or ch or d:
        g = int(PG[cw, ch, d, q])
        mode = int(PM[cw, ch, d, q])
        qp = int(PQ[cw, ch, d, q])
        if g < 0:
            return None
        out.append((g, mode))
        cw -= int(G[g, 0]) + (mode == 1)
        ch -= int(G[g, 1]) + (mode == 2)
        d -= int(G[g, 2])
        q = qp
    return out[::-1]


# ---------------------------------------------------------------------------
# composition
# ---------------------------------------------------------------------------

def crop(donor, sym, w, h, dm):
    """The w*h+dm squares of a donor with smallest overhang; returns (sq, f)."""
    sq, xlo, xhi, ylo, yhi = mapped(donor, SYMS[sym])
    r = np.maximum(np.maximum(xhi - w, yhi - h), 0.0)
    take = np.argsort(r, kind='stable')[:w * h + dm]
    return sq[take], float(r[take].max())


def compose(K, D, f, links, G, donors):
    """Assemble the K^2 + D layout from a chain; returns (sq, a, b, extra)."""
    M = len(links)
    F = f + (M + 2) * E
    a = np.full(K, K, np.int64)
    b = np.full(K, K, np.int64)
    gad = []
    ox, oy = 0, K
    for m, (g, mode) in enumerate(links):
        w, h, dm = int(G[g, 0]), int(G[g, 1]), int(G[g, 2])
        di, si = int(G[g, 6]), int(G[g, 7])
        if m:
            ox += int(mode == 1)
            oy -= int(mode == 2)
        oy_prev = oy
        oy -= h
        if mode == 1:
            # buffer column boundary: integer t inside the valid interval
            gp = links[m - 1][0]
            hp = int(G[gp, 1])
            ybp = float(G[gp, 4])
            t = oy_prev + min(hp, int(math.floor(ybp)))
            # safety: previous gadget's protrusions stay inside their clearances
            assert t >= oy_prev + hp + float(G[gp, 3]) - F - 1e-12, (t, oy_prev, hp, G[gp, 3], F)
            a[ox - 1] = b[ox - 1] = t
        a[ox:ox + w], b[ox:ox + w] = oy, oy + h
        sq, fg = crop(donors[di], si, w, h, dm)
        if fg > f + 1e-12:
            raise ValueError(f'crop overhang {fg} exceeds chain f {f}')
        sq = sq.copy()
        sq[:, :2] *= SCALE
        sq[:, 0] += ox + E * (1 + m)
        sq[:, 1] += oy + E * (M - m)
        gad.append(sq)
        ox += w
    a[ox:], b[ox:] = 0, 0
    if not (oy >= 0 and ox <= K):
        raise ValueError(f'chain exceeds budget ox={ox} oy={oy} K={K}')
    if not (np.all(a <= b) and np.all(a[1:] <= b[:-1])):
        raise ValueError('continent columns are not a valid anti-diagonal staircase')
    cells = [(i + .5, j + .5, 0.0) for i in range(K) for j in range(int(a[i]))]
    cells += [(i + .5 + F, j + .5 + F, 0.0) for i in range(K) for j in range(int(b[i]), K)]
    sq = np.concatenate([np.asarray(cells, np.float64).reshape(-1, 3)] + gad)
    if len(sq) != K * K + D:
        raise ValueError(f'composed {len(sq)} squares, wanted {K * K + D}')
    return sq, a, b, F


# ---------------------------------------------------------------------------
# certification helpers
# ---------------------------------------------------------------------------

def try_certify(sq, L0=None, do_squeeze=False, log_fn=None):
    """Triage / finalize / optional squeeze / official certify one layout.

    Returns dict with keys: ok, L, why, x/y/t, path, triage, squeezed.
    """
    n = len(sq)
    x, y, t = sq[:, 0].copy(), sq[:, 1].copy(), sq[:, 2].copy()
    out = dict(ok=False, L=float('nan'), why='untried', triage=False, squeezed=False)

    tri = bool(core.triage_ok(x, y, t))
    out['triage'] = tri
    if tri:
        ok, L, why = core.certify_arrays(x, y, t)
        out.update(ok=ok, L=L, why=why)
        if ok:
            out.update(x=x, y=y, t=t)
            return out
    # small isotropic dilation (repair tiny epsilon overlaps) then certify
    for eps in (1e-13, 1e-12, 1e-11, 1e-10, 1e-9):
        cx = 0.5 * ((x - core.half_extent(t)).min() + (x + core.half_extent(t)).max())
        cy = 0.5 * ((y - core.half_extent(t)).min() + (y + core.half_extent(t)).max())
        x2 = cx + (x - cx) * (1 + eps)
        y2 = cy + (y - cy) * (1 + eps)
        if core.triage_ok(x2, y2, t):
            ok, L, why = core.certify_arrays(x2, y2, t)
            if ok:
                out.update(ok=True, L=L, why=why, x=x2, y=y2, t=t)
                return out
            out['why'] = why
    if do_squeeze:
        S, xs, ys, ts = squeeze(x, y, t, rel0=1e-4, max_iter=4000, max_tries=12)
        if math.isfinite(S):
            Ls, xf, yf, tf, okf = finalize(xs, ys, ts)
            if okf and core.triage_ok(xf, yf, tf):
                ok, L, why = core.certify_arrays(xf, yf, tf)
                if ok:
                    out.update(ok=True, L=L, why=why, x=xf, y=yf, t=tf, squeezed=True)
                    return out
                out['why'] = why
    return out


# ---------------------------------------------------------------------------
# driver
# ---------------------------------------------------------------------------

def load_donors(paths, extra_dirs=()):
    """Our own layouts: baseline CSV plus any .npy candidate archives.

    Only our own artifacts are read.  For each n the layout with the smallest
    side wins (baseline first; an extra candidate replaces it only if strictly
    smaller), so the donor pool is the best known self-produced layout per n.
    """
    donors = {}
    sides = {}

    def offer(n, a):
        L = core.side(a[:, 0], a[:, 1], a[:, 2])
        if n not in donors or L < sides[n] - 1e-12:
            donors[n] = np.asarray(a, float)
            sides[n] = L

    for p in paths:
        d = core.load_submission(p)
        for n, a in d.items():
            offer(int(n), a)
    for d in extra_dirs:
        for p in sorted(Path(d).rglob('*.npy')):
            try:
                a = np.load(p, allow_pickle=False)
            except Exception:
                continue
            if a.ndim != 2 or a.shape[1] != 3 or a.shape[0] < 1 or a.shape[0] > 1000:
                continue
            if not np.isfinite(a).all():
                continue
            offer(int(a.shape[0]), a)
    log(f'donor pool: {len(donors)} layouts; mean side {np.mean(list(sides.values())):.6f}')
    return donors


def baseline_sides(base):
    return {n: core.side(a[:, 0], a[:, 1], a[:, 2]) for n, a in base.items()}


def target_snapshot(path):
    """Public per-puzzle target snapshot -- comparison only, no coordinates."""
    try:
        rows = json.loads(Path(path).read_text())
    except Exception:
        return {}
    return {int(r['n']): float(r['L_full']) for r in rows}


_CTX: dict = {}


def solve_n(n):
    """DP -> reconstruct -> compose -> certify for one puzzle (worker-safe)."""
    c = _CTX
    dp, PG, PM, PQ, G = c['dp'], c['PG'], c['PM'], c['PQ'], c['G']
    donors, base_sides = c['donors'], c['base_sides']
    K = math.isqrt(n)
    D = n - K * K
    L0 = float(base_sides.get(n, float('nan')))
    if D == 0:
        return dict(n=n, K=K, D=D, L0=L0, excess0=0.0, f_best=None, status='perfect_square')
    ex0 = L0 - K
    states = best_states(dp, K, D, limit=c['state_limit'])
    rec = dict(n=n, K=K, D=D, L0=L0, excess0=ex0, f_best=None, status='no_state',
               attempts=[])
    if not states:
        return rec
    rec['f_best'] = round(states[0][0], 9)
    rec['status'] = 'not_attempted'
    tried = set()
    for (f, cw, ch, q) in states:
        kf = round(f, 12)
        if kf in tried:
            continue
        tried.add(kf)
        if f > ex0 - c['min_f_gap']:
            break  # remaining states are worse; L = K+f+(M+2)E cannot beat L0
        links = reconstruct(PG, PM, PQ, G, cw, ch, D, q)
        if links is None:
            continue
        try:
            sq, a, b, F = compose(K, D, f, links, G, donors)
        except Exception as e:  # pragma: no cover - defensive
            rec['attempts'].append(dict(f=round(f, 9), cw=cw, ch=ch, error=str(e)))
            continue
        res = try_certify(sq, do_squeeze=c['squeeze'])
        att = dict(f=round(f, 9), cw=int(cw), ch=int(ch), q=int(q),
                   pred_L=round(float(K + F), 12),
                   modes=[int(md) for _, md in links], n_gadgets=len(links),
                   triage=bool(res['triage']), cert_ok=bool(res['ok']),
                   L=(float(res['L']) if res['ok'] else None), why=str(res['why']),
                   squeezed=bool(res['squeezed']),
                   gadget_ids=[int(g) for g, _ in links])
        rec['attempts'].append(att)
        if res['ok']:
            Lc = float(res['L'])
            rec.update(att)
            rec['f_dp'] = att['f']
            rec['mode_x'] = int(any(md == 1 for _, md in links))
            if Lc < L0 - 1e-12:
                arr = np.column_stack([res['x'], res['y'], res['t']])
                np.save(Path(c['out']) / f'n{n:04d}.npy', arr)
                rec['status'] = 'improved'
                rec['improved'] = True
                rec['gain'] = round((L0 - Lc) / math.sqrt(n), 9)
            else:
                rec['status'] = 'certified_no_gain'
                rec['improved'] = False
            return rec
    if rec['attempts']:
        rec['status'] = 'not_certified'
    return rec


def _solve_n_worker(n):
    return solve_n(n)


def main(argv=None):
    ap = argparse.ArgumentParser(description='Fault-line gadget DP over our own donors')
    ap.add_argument('--baseline', default=str(DEFAULT_BASELINE))
    ap.add_argument('--extra-donor-dir', action='append', default=[])
    ap.add_argument('--out', default=str(DEFAULT_OUT))
    ap.add_argument('--wmax', type=int, default=31)
    ap.add_argument('--dmax', type=int, default=62)
    ap.add_argument('--fmax', type=float, default=0.97)
    ap.add_argument('--nmin', type=int, default=325)
    ap.add_argument('--nmax', type=int, default=1000)
    ap.add_argument('--donor-nmin', type=int, default=1)
    ap.add_argument('--donor-nmax', type=int, default=1000)
    ap.add_argument('--donor-stride', type=int, default=1)
    ap.add_argument('--donor-limit', type=int, default=0, help='0 = all')
    ap.add_argument('--stages', default='extract,dp,compose,certify')
    ap.add_argument('--reuse-gadgets', action='store_true')
    ap.add_argument('--squeeze', action='store_true')
    ap.add_argument('--squeeze-only-winners', action='store_true')
    ap.add_argument('--test-n', default='', help='comma list of n for a quick loop')
    ap.add_argument('--tag', default='')
    ap.add_argument('--workers', type=int, default=1)
    ap.add_argument('--min-f-gap', type=float, default=1e-8)
    ap.add_argument('--state-limit', type=int, default=12)
    ap.add_argument('--thr', default='', help='comma list override for tip bins')
    ap.add_argument('--snapshot', default=str(FRONTIER_DIR.parents[4] / '_research' / 'lb_snapshot_rows.json'))
    args = ap.parse_args(argv)

    global THR, NB
    if args.thr:
        THR = np.array([float(x) for x in args.thr.split(',') if x.strip()], dtype=float)
        NB = len(THR)
        log(f'THR override: {THR.tolist()} NB={NB}')

    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    stages = set(s.strip() for s in args.stages.split(',') if s.strip())
    t_start = time.time()
    timings = {}

    log('loading donors from', args.baseline)
    base = core.load_submission(args.baseline)
    pool_path = out / 'donor_pool.npz'
    if (args.reuse_gadgets or 'extract' not in stages) and pool_path.exists():
        # Gadget rows store donor indices: freeze the pool so that a later stage
        # (after new candidate files appear) still maps every index to the same
        # donor array that extraction saw.
        z = np.load(pool_path, allow_pickle=False)
        donor_ns = [int(v) for v in z['ns']]
        donor_items = [(n, z[f'a{n}']) for n in donor_ns]
        donors = dict(donor_items)
        donor_arrs = [sq for _, sq in donor_items]
        log(f'frozen donor pool loaded: {len(donor_items)} layouts (n {donor_ns[0]}..{donor_ns[-1]})')
    else:
        donors = load_donors([args.baseline], args.extra_donor_dir)
        donor_items = sorted(donors.items())
        donor_items = [it for it in donor_items if args.donor_nmin <= it[0] <= args.donor_nmax]
        donor_items = donor_items[::max(1, args.donor_stride)]
        if args.donor_limit:
            donor_items = donor_items[:args.donor_limit]
        donor_arrs = [sq for _, sq in donor_items]
        donor_ns = [n for n, _ in donor_items]
        np.savez_compressed(pool_path, ns=np.asarray(donor_ns, np.int32),
                            **{f'a{n}': arr for n, arr in donor_items})
        log(f'{len(donors)} donors loaded, using {len(donor_items)} (n {donor_ns[0] if donor_ns else "-"}..{donor_ns[-1] if donor_ns else "-"}), frozen pool saved')

    gpath = out / 'gadgets.npz'
    kpath = out / 'gadgets_key.npz'
    t0 = time.time()
    if args.reuse_gadgets and gpath.exists():
        z = np.load(gpath, allow_pickle=False)
        G_dom = z['G']
        nraw = int(z['nraw'])
        if 'G_all' in z.files:
            G = z['G_all']
        elif kpath.exists():
            G = np.load(kpath, allow_pickle=False)['G']
        else:
            G = G_dom
        t_extract = 0.0
    else:
        G, nraw = extract_gadgets(donor_items, args.wmax, args.dmax, args.fmax)
        t_extract = time.time() - t0
        np.savez_compressed(kpath, G=G, nraw=nraw)
        G_dom = dominance_filter(G, args.wmax, args.dmax)
        np.savez_compressed(gpath, G=G_dom, G_all=G, nraw=nraw)
    timings['extract_s'] = round(t_extract, 2)
    if 'dominance_s' not in timings:
        timings['dominance_s'] = round(time.time() - t0 - t_extract, 2)
    log(f'gadget rows raw {nraw}, per-key {len(G)}, after dominance {len(G_dom)}')

    if 'dp' not in stages and 'compose' not in stages:
        log('stopping after extraction')
        return

    t1 = time.time()
    if 'dp' in stages or not (out / 'dp.npz').exists():
        dp, PG, PM, PQ = run_dp(G_dom, args.wmax, args.dmax)
        np.savez_compressed(out / 'dp.npz', dp=dp, PG=PG, PM=PM, PQ=PQ)
    else:
        z = np.load(out / 'dp.npz')
        dp, PG, PM, PQ = z['dp'], z['PG'], z['PM'], z['PQ']
    timings['dp_s'] = round(time.time() - t1, 2)
    log(f'DP ready in {timings["dp_s"]}s (finite states {int(np.isfinite(dp).sum())})')

    if 'compose' not in stages:
        return

    base_sides = baseline_sides(base)
    tgt = target_snapshot(args.snapshot)
    n_list = list(range(args.nmin, args.nmax + 1))
    if args.test_n:
        n_list = [int(s) for s in args.test_n.split(',') if s.strip()]
    report = dict(
        config=dict(wmax=args.wmax, dmax=args.dmax, fmax=args.fmax, nmin=args.nmin, nmax=args.nmax,
                    donors_used=len(donor_items), donor_nmin=donor_ns[0] if donor_ns else None,
                    donor_nmax=donor_ns[-1] if donor_ns else None, donor_stride=args.donor_stride,
                    donor_limit=args.donor_limit, thr=THR.tolist(), tag=args.tag,
                    baseline=str(args.baseline), extra_donor_dir=list(args.extra_donor_dir),
                    workers=args.workers, min_f_gap=args.min_f_gap, state_limit=args.state_limit,
                    squeeze=bool(args.squeeze)),
        timing=timings,
        gadgets=dict(raw_rows=int(nraw), per_key=int(len(G)), after_dominance=int(len(G_dom))),
        per_n={}, run=time.strftime('%Y-%m-%d %H:%M:%S'),
    )

    _CTX.clear()
    _CTX.update(dp=dp, PG=PG, PM=PM, PQ=PQ, G=G_dom, donors=donor_arrs,
                base_sides=base_sides, out=str(out), min_f_gap=args.min_f_gap,
                state_limit=args.state_limit, squeeze=bool(args.squeeze))

    t2 = time.time()
    if args.workers > 1:
        import multiprocessing as mp
        mctx = mp.get_context('fork')
        with mctx.Pool(processes=args.workers) as pool:
            rows = list(pool.imap(_solve_n_worker, n_list, chunksize=1))
    else:
        rows = [solve_n(n) for n in n_list]
    timings['certify_s'] = round(time.time() - t2, 2)
    rows = [r for r in rows if r is not None]
    rows.sort(key=lambda r: r['n'])

    if args.test_n:
        log('test_n rows:')
        for r in rows:
            log({k: v for k, v in r.items() if k != 'attempts'})

    # ---- write report -------------------------------------------------------
    improved = [r for r in rows if r.get('improved')]
    gains = [r['gain'] for r in improved if r.get('gain') is not None]
    certs = [r for r in rows if r.get('cert_ok')]
    all_f = [r['f_dp'] for r in rows if r.get('f_dp') is not None]
    with_target = [r for r in rows if r.get('n') in tgt]
    report['per_n'] = {str(r['n']): r for r in rows}
    fs = [r['f_best'] for r in rows if r.get('f_best') is not None]
    gaps = [r['excess0'] - r['f_best'] for r in rows if r.get('f_best') is not None]
    tgt_rows = [r for r in rows if r['n'] in tgt and r.get('f_best') is not None]
    tgt_gaps = [tgt[r['n']] - (r['K'] + r['f_best']) for r in tgt_rows]
    reach_by_K = {}
    for K in sorted(set(r['K'] for r in rows)):
        ds = [r['D'] for r in rows if r['K'] == K and r.get('f_best') is not None]
        reach_by_K[str(K)] = dict(count=len(ds), dmax=max(ds) if ds else None,
                                  missing=[r['D'] for r in rows if r['K'] == K and r.get('f_best') is None and r['D'] > 0][:8])
    report['summary'] = dict(
        candidates_scanned=len(rows),
        dp_states=len(fs),
        f_quantiles=(np.percentile(fs, [0, 10, 25, 50, 75, 90, 100]).round(6).tolist() if fs else None),
        f_below_excess0=int(sum(1 for g in gaps if g > 0)),
        f_gap_quantiles=(np.percentile(gaps, [0, 25, 50, 75, 90, 100]).round(6).tolist() if gaps else None),
        certified=int(sum(1 for r in rows if r.get('cert_ok'))),
        improved=int(sum(1 for r in rows if r.get('improved'))),
        improved_clear_1e5=int(sum(1 for r in rows if r.get('improved') and (r.get('gain') or 0) * math.sqrt(r['n']) > 1e-5)),
        weighted_gain=round(float(sum(r.get('gain') or 0.0 for r in rows if r.get('improved'))), 9),
        mode_x_improved=int(sum(1 for r in rows if r.get('improved') and r.get('mode_x'))),
        baseline_score_nmin_nmax=round(float(sum(base_sides[n] / math.sqrt(n) - 1 for n in range(args.nmin, args.nmax + 1) if n in base_sides)), 9),
        total_runtime_s=round(time.time() - t_start, 1),
    )
    report['dp_diag'] = dict(
        reachable_D_by_K=reach_by_K,
        target_n=len(tgt_rows),
        dp_beats_target=int(sum(1 for g in tgt_gaps if g >= 0)),
        dp_equals_target=int(sum(1 for g in tgt_gaps if abs(g) <= 1e-9)),
        target_gap_quantiles=(np.percentile(tgt_gaps, [0, 25, 50, 75, 90, 100]).round(6).tolist() if tgt_gaps else None),
        closest_to_target=[dict(n=r['n'], dp_excess=r['f_best'], target_excess=round(tgt[r['n']] - r['K'], 6),
                                gap=round(tgt[r['n']] - r['K'] - r['f_best'], 6))
                           for r in sorted(tgt_rows, key=lambda r: abs(tgt[r['n']] - r['K'] - r['f_best']))[:10]],
        note='public per-puzzle target snapshot is used for comparison only; no target coordinates are imported',
    )
    (out / 'report.json').write_text(json.dumps(report, indent=1))
    log('summary:', json.dumps(report['summary']))
    log('wrote', out / 'report.json')


if __name__ == '__main__':
    main()
