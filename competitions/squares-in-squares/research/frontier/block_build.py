"""Explicit construction, squeeze and official certification for block designs.

Reads a design (K, d, a, b, theta, cols), optionally from a
``block_scan.refine`` JSON, rebuilds the row-offset DP to recover the
non-decreasing q choices, writes the a*b block + cols*K column squares + all
row squares as explicit coordinates, trims to exactly n = K^2+d, runs the
frontier L-BFGS squeeze, finalize, and the unchanged official v20 metric.

Only a layout accepted by ``core.certify_arrays`` is called certified.

Run from ``competitions/squares-in-squares``::

    ../../.venv/bin/python -m research.frontier.block_build build \
        --k 23 --d 16 --a 14 --b 14 --theta 45 --cols 1 --steps 60 --E 12
    ../../.venv/bin/python -m research.frontier.block_build report
"""
from __future__ import annotations

import argparse
import json
import math
import time
from pathlib import Path

import numpy as np

from . import block_scan as B
from . import core
from . import squeeze

FRONTIER = Path(__file__).resolve().parent
COMPETITION = FRONTIER.parents[1]
CAND_DIR = FRONTIER / 'candidates' / 'block'
BASELINE_CSV = COMPETITION / 'submissions' / 'rectangular_core-score-22.793335259.csv'
SNAPSHOT = Path('/Users/fangaoming/Desktop/clawbot/kaggle-lab/.worktrees/_research/lb_snapshot_rows.json')


# ---------------------------------------------------------------------------
# explicit construction
# ---------------------------------------------------------------------------

def layout_from_design(S, K, a, b, theta_deg, cols, E, px, py, n=None,
                       order='block_cols_rows'):
    """Explicit coordinates for the DP solution at (S, px, py).

    Returns (x, y, t, meta) with all capacity squares (or the first n).
    """
    th = math.radians(theta_deg)
    c, s = math.cos(th), math.sin(th)
    W = S - cols
    f = S - K
    bval, qs, lo_out, hi_out, hit_out = B._rows_backtrack(
        S, K, a, b, c, s, cols, E, px, py)

    xs = []
    ys = []
    ts = []
    # block squares, ordered by the a-direction then b-direction
    for i in range(a):
        for j in range(b):
            p0 = px + (i + 0.5) * c - (j + 0.5) * s
            p1 = py + (i + 0.5) * s + (j + 0.5) * c
            xs.append(p0)
            ys.append(p1)
            ts.append(th)
    # right columns: K squares each, spread over the full height
    for cc in range(cols):
        for j in range(K):
            xs.append(W + cc + 0.5)
            ys.append(0.5 + j * (S - 1.0) / (K - 1.0))
            ts.append(0.0)
    # row squares, bottom-up
    row_meta = []
    for j in range(K):
        q = int(qs[j])
        y0 = j + f * q / E
        hit = bool(hit_out[j, q])
        lo = float(lo_out[j, q])
        hi = float(hi_out[j, q])
        if not hit:
            cnt = int(math.floor(W + 1e-12))
            for i in range(cnt):
                xs.append(i + 0.5)
                ys.append(y0 + 0.5)
                ts.append(0.0)
            row_meta.append(dict(j=j, q=q, hit=False, left=cnt, right=0))
        else:
            nl = int(math.floor(lo + 1e-12))
            nr = int(math.floor(W - hi + 1e-12))
            for i in range(nl):
                xs.append(i + 0.5)
                ys.append(y0 + 0.5)
                ts.append(0.0)
            for i in range(nr):
                xs.append(W - i - 0.5)
                ys.append(y0 + 0.5)
                ts.append(0.0)
            row_meta.append(dict(j=j, q=q, hit=True, lo=lo, hi=hi,
                                 left=nl, right=nr))
    x = np.asarray(xs, float)
    y = np.asarray(ys, float)
    t = np.asarray(ts, float)
    cap = len(x)
    if n is not None:
        if cap < n:
            raise ValueError(f'capacity {cap} < n {n}')
        x, y, t = x[:n].copy(), y[:n].copy(), t[:n].copy()
    meta = dict(K=K, a=a, b=b, theta=theta_deg, cols=cols, S=float(S),
                E=E, px=float(px), py=float(py), cap=int(cap), n=int(len(x)),
                rows=row_meta, dp_count=int(bval))
    return x, y, t, meta


# ---------------------------------------------------------------------------
# squeeze + finalize + certify
# ---------------------------------------------------------------------------

def squeeze_finalize_certify(x, y, t, rel0=1e-4, rel_min=3e-10,
                             max_iter=8000, max_tries=40, tol=2e-12,
                             squeeze_on=True):
    """Run the frontier quench, finalize, and official certification."""
    t0 = time.time()
    x = np.asarray(x, float)
    y = np.asarray(y, float)
    t = np.asarray(t, float)
    L0 = core.side(x, y, t)
    if squeeze_on:
        S1, x1, y1, t1 = squeeze.squeeze(
            x, y, t, rel0=rel0, rel_min=rel_min, max_iter=max_iter,
            max_tries=max_tries)
        if np.isfinite(S1):
            x, y, t = x1, y1, t1
    L1 = core.side(x, y, t)
    Lf, xf, yf, tf, ok_fin = squeeze.finalize(x, y, t, tol=tol)
    okc, Lc, why = core.certify_arrays(xf, yf, tf)
    return dict(L0=float(L0), L1=float(L1), L=float(Lf), Lc=float(Lc),
                ok=bool(okc), why=why, finalized=bool(ok_fin),
                x=xf, y=yf, t=tf, elapsed=time.time() - t0)


# ---------------------------------------------------------------------------
# baseline / snapshot bookkeeping
# ---------------------------------------------------------------------------

def load_baseline():
    return core.load_submission(BASELINE_CSV)


def load_targets():
    if not SNAPSHOT.exists():
        return {}
    rows = json.loads(SNAPSHOT.read_text())
    out = {}
    for r in rows:
        n = int(r['n'])
        v = float(r['L_full'])
        if n not in out or v < out[n]:
            out[n] = v
    return out


def score_gain(n, L, base_L):
    return (base_L - L) / math.sqrt(n)


# ---------------------------------------------------------------------------
# one candidate pipeline
# ---------------------------------------------------------------------------

def find_design(K, d, a=None, b=None, theta=None, cols=None,
                steps=60, E=12, iters=16, f_lo=0.40, f_hi=0.999):
    """Bisect the minimum side for one explicit design."""
    return B.min_side(K, d, a, b, theta, cols, steps=steps, E=E, iters=iters,
                      f_lo=f_lo, f_hi=f_hi)


def candidate_path(n, tag, arr):
    """Deterministic path in candidates/block."""
    CAND_DIR.mkdir(parents=True, exist_ok=True)
    import hashlib
    h = hashlib.sha256(np.ascontiguousarray(arr, np.float64).tobytes()).hexdigest()[:12]
    return CAND_DIR / f'n{n:04d}__{tag}__{h}.npy'


def build_candidate(K, d, a, b, theta, cols, steps=60, E=12, iters=16,
                    squeeze_on=True, max_iter=8000, rel0=1e-4,
                    save=True, tag=None, f_lo=0.40, f_hi=0.999):
    """Full loop: analytic S -> explicit layout -> squeeze -> finalize -> certify."""
    t0 = time.time()
    n = K * K + d
    des = B.min_side(K, d, a, b, theta, cols, steps=steps, E=E, iters=iters,
                     f_lo=f_lo, f_hi=f_hi)
    if des is None:
        return dict(ok=False, why='design cannot reach n', K=K, d=d, n=n,
                    a=a, b=b, theta=theta, cols=cols)
    x, y, t, meta = layout_from_design(
        des['S'], K, a, b, theta, cols, E, des['px'], des['py'], n=n)
    res = squeeze_finalize_certify(
        x, y, t, rel0=rel0, max_iter=max_iter, squeeze_on=squeeze_on)
    rec = dict(ok=res['ok'], n=n, K=K, d=d, a=a, b=b, theta=theta, cols=cols,
               S=des['S'], f=des['f'], cap=meta['cap'], L0=res['L0'],
               L1=res['L1'], L=res['L'], Lc=res['Lc'], why=res['why'],
               finalized=res['finalized'], steps=steps, E=E,
               px=des['px'], py=des['py'], elapsed=time.time() - t0)
    if tag is None:
        tag = f'K{K}_d{d}_{a}x{b}_th{theta:g}_c{cols}'
    rec['tag'] = tag
    if save and res['ok']:
        arr = np.stack([res['x'], res['y'], res['t']], axis=1).astype(np.float64)
        path = candidate_path(n, tag, arr)
        np.save(path, arr)
        rec['path'] = str(path)
    if save and not res['ok']:
        # keep the failed attempt for the record (not a candidate)
        rec['failed_note'] = 'uncertified'
    return rec


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

def _parse_theta_list(spec):
    return [float(x) for x in spec.split(',') if x]


def _cmd_build(args):
    rec = build_candidate(
        args.k, args.d, args.a, args.b, args.theta, args.cols,
        steps=args.steps, E=args.E, iters=args.iters,
        squeeze_on=not args.no_squeeze, max_iter=args.max_iter,
        rel0=args.rel0, save=not args.no_save, tag=args.tag)
    print(json.dumps(rec, ensure_ascii=False, indent=1))
    base = load_baseline()
    tgt = load_targets()
    n = args.k * args.k + args.d
    if n in base:
        Lb = core.side(*base[n].T)
        print(f'baseline L={Lb:.9f}; candidate L={rec.get("L", float("nan")):.9f}; '
              f'gain={score_gain(n, rec["L"], Lb):+.6f}'
              if rec.get('ok') else f'baseline L={Lb:.9f}; NOT certified: {rec.get("why")}')
    if n in tgt:
        print(f'target L={tgt[n]:.9f}')


def _cmd_report(args):
    """Summarise candidate records in candidates/block/report.json."""
    base = load_baseline()
    tgt = load_targets()
    recs = []
    for p in sorted(CAND_DIR.glob('*.json')):
        try:
            r = json.loads(p.read_text())
        except Exception:
            continue
        if isinstance(r, dict) and 'records' in r:
            recs.extend(r['records'])
        elif isinstance(r, dict) and 'n' in r:
            recs.append(r)
    print('records:', len(recs))
    # print best per n among certified records with a path
    best = {}
    for r in recs:
        if r.get('ok') and r.get('path'):
            n = int(r['n'])
            if n not in best or r['L'] < best[n]['L']:
                best[n] = r
    gains = []
    for n, r in sorted(best.items()):
        Lb = core.side(*base[n].T) if n in base else float('nan')
        g = score_gain(n, r['L'], Lb)
        if g > 0:
            gains.append((n, r, g, Lb))
    print(f'certified candidates: {len(best)}; improving baseline: {len(gains)}; '
          f'total weighted gain: {sum(g for _, _, g, _ in gains):.6f}')
    for n, r, g, Lb in sorted(gains, key=lambda z: -z[2]):
        print(f'  n={n} L={r["L"]:.9f} base={Lb:.9f} gain={g:+.6f} '
              f'K={r["K"]} d={r["d"]} {r["a"]}x{r["b"]} th={r["theta"]} c={r["cols"]}')


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    sub = ap.add_subparsers(dest='cmd', required=True)

    p = sub.add_parser('build')
    p.add_argument('--k', type=int, required=True)
    p.add_argument('--d', type=int, required=True)
    p.add_argument('--a', type=int, required=True)
    p.add_argument('--b', type=int, required=True)
    p.add_argument('--theta', type=float, required=True)
    p.add_argument('--cols', type=int, default=0)
    p.add_argument('--steps', type=int, default=60)
    p.add_argument('--E', type=int, default=12)
    p.add_argument('--iters', type=int, default=16)
    p.add_argument('--max-iter', dest='max_iter', type=int, default=8000)
    p.add_argument('--rel0', type=float, default=1e-4)
    p.add_argument('--no-squeeze', dest='no_squeeze', action='store_true')
    p.add_argument('--no-save', dest='no_save', action='store_true')
    p.add_argument('--tag', default=None)
    p.set_defaults(func=_cmd_build)

    p = sub.add_parser('report')
    p.set_defaults(func=_cmd_report)

    args = ap.parse_args(argv)
    args.func(args)


if __name__ == '__main__':
    main()
