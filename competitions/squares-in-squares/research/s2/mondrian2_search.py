"""S2 direction C — Mondrian v2 search (own sub-blocks, exact integer fill).

Only own data: the in-repo donor CSV and the bbox-only catalog
``/tmp/pieces_catalog.pkl``.  No public coordinates; holdout 209/239 untouched.

Four experiments (all at dev n=131, S<12 target)::

  E1 two_noncomplement : two own blocks at general corner positions, remainder
                         filled with the *exact* max number of upright unit
                         squares (``free_lattice_cells`` over all lattice
                         offsets, sees holes inside tight bboxes), i.e. not the
                         S1 complement closed form.
  E2 three_blocks      : three own blocks at three corners + exact integer fill.
  E3 interlock         : own 7x7 45-degree diamond at a corner + own block in an
                         empty diamond corner + exact integer fill.
  E4 narrowing         : squeeze each own block inside its own bbox to see if
                         any block can be narrowed before composing.

Every configuration that reaches >=131 tiles at S<12 is run through the
unchanged protocol postprocessing ``common.shared_polish`` (official v20).
A certified ``L_certified < 12.0`` candidate is saved to ``work/s2_n131.npy``
and reported; otherwise everything is a recorded negative result.

Usage (from ``competitions/squares-in-squares``)::

    OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 ../../.venv/bin/python \
        -m research.s2.mondrian2_search

writes ``research/s2/results/mondrian2_dev.json`` and ``work/mondrian2_*.npy``.
"""
from __future__ import annotations

import argparse
import json
import math
import time
from pathlib import Path

import numpy as np

from research.frontier import core
from research.frontier.squeeze import squeeze
from research.s1 import common
from research.s2 import mondrian2_pieces as mp

S2_DIR = common.COMPETITION / 'research' / 's2'
WORK = S2_DIR / 'work'
RESULTS = S2_DIR / 'results'
L0 = 12.0
TARGET = 131
S_GRID = (11.99, 11.95, 11.90, 11.85, 11.80, 11.70)
SHIFTS = (0.0, -0.10)

# dense own blocks rebuilt from the bbox catalogue:
# (count, w, h, src_n)   -- "big chain" = whole small own layouts plus a few
# rectangular dense blocks.
POOL = [
    (109, 10.9497, 10.9497, 109),
    (89, 9.9497, 9.9497, 89),
    (70, 8.8940, 8.8940, 70),
    (54, 7.8511, 7.8511, 54),
    (41, 6.9497, 6.9497, 41),
    (28, 5.8244, 5.8244, 28),
    (19, 4.8856, 4.8856, 19),
    (11, 3.8771, 3.8771, 11),
    (40, 6.8284, 6.8284, 40),
    (32, 6.7071, 5.7071, 38),
    (30, 7.7071, 4.7071, 149),
    (26, 6.7071, 4.7071, 149),
    (22, 5.7071, 4.7071, 149),
]


def corner_offset(corner, S, w, h, shift=0.0):
    """Lower-left of a w x h block placed at a corner, shifted inward."""
    if corner == 'bl':
        return 0.0, 0.0
    if corner == 'tr':
        return S - w + shift, S - h + shift
    if corner == 'tl':
        return 0.0, S - h + shift
    if corner == 'br':
        return S - w + shift, 0.0
    raise ValueError(corner)


def inside(arr, S, tol=1e-7):
    h = core.half_extent(arr[:, 2])
    return bool((arr[:, 0] - h).min() >= -tol and (arr[:, 0] + h).max() <= S + tol
                and (arr[:, 1] - h).min() >= -tol and (arr[:, 1] + h).max() <= S + tol)


def bbox_overlap(a, b, tol=1e-9):
    ha, hb = core.half_extent(a[:, 2]), core.half_extent(b[:, 2])
    ax0, ax1 = (a[:, 0] - ha).min(), (a[:, 0] + ha).max()
    ay0, ay1 = (a[:, 1] - ha).min(), (a[:, 1] + ha).max()
    bx0, bx1 = (b[:, 0] - hb).min(), (b[:, 0] + hb).max()
    by0, by1 = (b[:, 1] - hb).min(), (b[:, 1] + hb).max()
    return not (ax1 <= bx0 + tol or bx1 <= ax0 + tol or ay1 <= by0 + tol or by1 <= ay0 + tol)


def assemble(parts, free_xy):
    xs, ys, ts = [], [], []
    for p in parts:
        xs.append(p[:, 0]); ys.append(p[:, 1]); ts.append(p[:, 2])
    if free_xy is not None and len(free_xy[0]):
        xs.append(free_xy[0]); ys.append(free_xy[1]); ts.append(np.zeros(len(free_xy[0])))
    return np.concatenate(xs), np.concatenate(ys), np.concatenate(ts)


def evaluate(name, x, y, t, cfg, timeout=300.0):
    """Protocol postprocessing (shared_polish -> official v20)."""
    t0 = time.time()
    rec = common.shared_polish(x, y, t)
    final_arr = rec.pop('_final_arr', None)
    out = dict(candidate=name, config=cfg, n=int(len(x)), n_tiles=int(len(x)),
               raw_hash=common.layout_hash(np.stack([x, y, t], axis=1)),
               eval_elapsed_s=round(time.time() - t0, 3))
    out.update(rec)
    common.classify(out, L0)
    if final_arr is not None:
        out['final_hash'] = common.layout_hash(final_arr)
    return out, final_arr


def solve_candidate(name, parts, free_xy, cfg, hits, arr_store):
    x, y, t = assemble(parts, free_xy)
    n = len(x)
    ms = float(core.min_sep(x, y, t))
    while len(x) > TARGET:
        # too many tiles: drop the free cells farthest from the centre of mass
        drop = int(np.argmax(np.hypot(x - x.mean(), y - y.mean())))
        keep = np.ones(len(x), bool); keep[drop] = False
        x, y, t = x[keep], y[keep], t[keep]
    rec, farr = evaluate(name, x, y, t, cfg)
    rec['raw_min_sep'] = ms
    hits.append(rec)
    if rec.get('certified'):
        arr_store[name] = farr if farr is not None else np.stack([x, y, t], 1)
        if rec.get('improved_certified'):
            np.save(WORK / 'mondrian2_n131.npy', arr_store[name])  # scope: lead copies to s2_n131.npy
    print(f"  HIT {name}: n={len(x)} L_raw={rec['L_raw']:.9f} L_pol={rec['L_polished']:.9f} "
          f"cert={rec['certified']} Lc={rec['L_certified']} improved={rec['improved_certified']}",
          flush=True)
    return rec


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument('--out', default=str(RESULTS / 'mondrian2_dev.json'))
    ap.add_argument('--work', default=str(WORK))
    ap.add_argument('--budget', type=float, default=240.0)
    args = ap.parse_args(argv)
    work = Path(args.work); work.mkdir(parents=True, exist_ok=True)
    out_path = Path(args.out); out_path.parent.mkdir(parents=True, exist_ok=True)
    t_start = time.time()

    subs = core.load_submission(common.BASELINE)
    donor = subs[131]
    donor_hash = common.layout_hash(donor)
    assert abs(float(core.side(donor[:, 0], donor[:, 1], donor[:, 2])) - L0) < 1e-12

    # ------------------------------------------------------------------ pool
    blocks = []
    for spec in POOL:
        cnt, w, h, src = spec
        a, c, bw, bh = mp.block_from_catalog(src, w, h)
        blocks.append(dict(name=f"{src}:{c}@{bw:.3f}x{bh:.3f}", arr=a, count=c,
                           w=bw, h=bh, spec=tuple(spec)))
    print('pool:', [(b['name'], b['count']) for b in blocks], flush=True)

    hits = []
    arr_store = {}
    exp = {}

    # ------------------------------------------------- E4 narrowing (quick)
    t4 = time.time()
    narrowing = []
    for b in blocks:
        S0 = max(b['w'], b['h'])
        try:
            S1, sx, sy, st = squeeze(b['arr'][:, 0].copy(), b['arr'][:, 1].copy(),
                                     b['arr'][:, 2].copy(), rel0=1e-5, rel_min=1e-9,
                                     max_iter=1500, max_tries=12)
        except Exception as e:  # pragma: no cover
            narrowing.append(dict(block=b['name'], side=S0, error=repr(e)))
            continue
        narrowing.append(dict(block=b['name'], count=b['count'], side_before=round(S0, 9),
                              side_after=round(float(S1), 9),
                              gain=round(S0 - float(S1), 9)))
    exp['E4_narrowing'] = dict(elapsed_s=round(time.time() - t4, 2), results=narrowing,
                               note='squeeze of each own block inside its own bbox; '
                                    'positive gain would allow a narrower block substitution')

    def run_two_blocks():
        t0 = time.time()
        best = dict(total=-1)
        trials = feas = fill_calls = 0
        for ai, A in enumerate(blocks):
            for bi, B in enumerate(blocks):
                if ai == bi:
                    continue
                csum = A['count'] + B['count']
                if csum >= TARGET:
                    continue
                for S in S_GRID:
                    if time.time() - t0 > 30.0:
                        return dict(elapsed_s=round(time.time()-t0,2), trials=trials, feasible=feas, fill_calls=fill_calls, best=best, capped=True)
                    if max(A['w'], A['h']) > S + 1e-9 or max(B['w'], B['h']) > S + 1e-9:
                        continue
                    for corner in ('tr', 'tl', 'br', 'bl'):
                        for shift in SHIFTS:
                            x0, y0 = corner_offset(corner, S, B['w'], B['h'], shift)
                            if x0 < -1e-9 or y0 < -1e-9:
                                continue
                            Bp = mp.place(B['arr'], x0, y0)
                            if not inside(Bp, S) or not inside(A['arr'], S):
                                continue
                            trials += 1
                            if bbox_overlap(A['arr'], Bp):
                                if mp.pair_min_sep(A['arr'], Bp) < -1e-8:
                                    continue
                            feas += 1
                            if time.time() - t0 > args.budget * 0.30:
                                continue
                            need = TARGET - csum
                            both = np.concatenate([A['arr'], Bp])
                            fc, off, fxy = mp.free_lattice_cells(both, S, step=0.05)
                            fill_calls += 1
                            tot = csum + fc
                            if tot > best.get('total', -1):
                                best = dict(total=tot, S=S, corner=corner, shift=shift,
                                            blocks=[A['name'], B['name']],
                                            counts=[A['count'], B['count']],
                                            fill=fc, offset=list(off))
                            if tot >= TARGET:
                                cfg = dict(template='two_noncomplement', S=S, corner=corner,
                                           shift=shift, blocks=[A['name'], B['name']],
                                           fill=fc, offset=list(off))
                                solve_candidate(f"two_{A['name']}_{B['name']}_{corner}_{S}",
                                                [A['arr'], Bp], fxy, cfg, hits, arr_store)
        return dict(elapsed_s=round(time.time() - t0, 2), trials=trials, feasible=feas,
                    fill_calls=fill_calls, best=best)

    def run_three_blocks():
        t0 = time.time()
        best = dict(total=-1)
        trials = feas = fill_calls = 0
        for ai, A in enumerate(blocks):
            for bi, B in enumerate(blocks):
                if bi == ai:
                    continue
                for ci, C in enumerate(blocks):
                    if ci in (ai, bi):
                        continue
                    csum = A['count'] + B['count'] + C['count']
                    if csum >= TARGET or csum < 55:
                        continue
                    for S in (11.99, 11.95, 11.90):
                        if time.time() - t0 > 35.0:
                            return dict(elapsed_s=round(time.time()-t0,2), trials=trials, feasible=feas, fill_calls=fill_calls, best=best, capped=True)
                        if max(A['w'], A['h'], B['w'], B['h'], C['w'], C['h']) > S + 1e-9:
                            continue
                        for cb in ('tl', 'br'):
                            x0, y0 = corner_offset(cb, S, B['w'], B['h'])
                            Bp = mp.place(B['arr'], x0, y0)
                            x1, y1 = corner_offset('tr', S, C['w'], C['h'])
                            Cp = mp.place(C['arr'], x1, y1)
                            if not inside(Bp, S) or not inside(Cp, S):
                                continue
                            trials += 1
                            if bbox_overlap(A['arr'], Bp) and mp.pair_min_sep(A['arr'], Bp) < -1e-8:
                                continue
                            if bbox_overlap(A['arr'], Cp) and mp.pair_min_sep(A['arr'], Cp) < -1e-8:
                                continue
                            if bbox_overlap(Bp, Cp) and mp.pair_min_sep(Bp, Cp) < -1e-8:
                                continue
                            feas += 1
                            if time.time() - t0 > args.budget * 0.30:
                                continue
                            both = np.concatenate([A['arr'], Bp, Cp])
                            fc, off, fxy = mp.free_lattice_cells(both, S, step=0.05)
                            fill_calls += 1
                            tot = csum + fc
                            if tot > best.get('total', -1):
                                best = dict(total=tot, S=S, corners=['bl', cb, 'tr'],
                                            blocks=[A['name'], B['name'], C['name']],
                                            counts=[A['count'], B['count'], C['count']],
                                            fill=fc, offset=list(off))
                            if tot >= TARGET:
                                cfg = dict(template='three_blocks', S=S, corners=['bl', cb, 'tr'],
                                           blocks=[A['name'], B['name'], C['name']],
                                           fill=fc, offset=list(off))
                                solve_candidate(f"three_{ai}_{bi}_{ci}_{cb}_{S}",
                                                [A['arr'], Bp, Cp], fxy, cfg, hits, arr_store)
        return dict(elapsed_s=round(time.time() - t0, 2), trials=trials, feasible=feas,
                    fill_calls=fill_calls, best=best)

    def run_interlock():
        t0 = time.time()
        dia = mp.build_diamond7()
        best = dict(total=-1)
        trials = feas = 0
        for S in S_GRID:
            if time.time() - t0 > 25.0:
                return dict(elapsed_s=round(time.time()-t0,2), trials=trials, feasible=feas, best=best, capped=True)
            for dx, dy in ((0.0, 0.0), (0.0, (S - 9.899494936611665) / 2.0),
                           ((S - 9.899494936611665) / 2.0, 0.0)):
                Ap = mp.place(dia, dx, dy)
                if not inside(Ap, S):
                    continue
                for B in blocks:
                    if 49 + B['count'] + 121 < TARGET:
                        continue
                    for corner in ('tr', 'tl', 'br', 'bl'):
                        for shift in (0.0, -0.15, -0.30):
                            x0, y0 = corner_offset(corner, S, B['w'], B['h'], shift)
                            if x0 < -1e-9 or y0 < -1e-9:
                                continue
                            Bp = mp.place(B['arr'], x0, y0)
                            if not inside(Bp, S):
                                continue
                            trials += 1
                            if bbox_overlap(Ap, Bp) and mp.pair_min_sep(Ap, Bp) < -1e-8:
                                continue
                            feas += 1
                            if time.time() - t0 > args.budget * 0.25:
                                continue
                            both = np.concatenate([Ap, Bp])
                            fc, off, fxy = mp.free_lattice_cells(both, S, step=0.05)
                            tot = 49 + B['count'] + fc
                            if tot > best.get('total', -1):
                                best = dict(total=tot, S=S, corner=corner, shift=shift,
                                            block=B['name'], fill=fc, offset=list(off),
                                            diamond_origin=(dx, dy))
                            if tot >= TARGET:
                                cfg = dict(template='interlock_diamond7', S=S, corner=corner,
                                           shift=shift, block=B['name'], fill=fc,
                                           offset=list(off), diamond_origin=(dx, dy))
                                solve_candidate(f"interlock_{B['name']}_{corner}_{S}",
                                                [Ap, Bp], fxy, cfg, hits, arr_store)
        return dict(elapsed_s=round(time.time() - t0, 2), trials=trials, feasible=feas,
                    best=best)

    def run_single_fill():
        """E0: densest own blocks + exact integer fill in a S<12 box (hole fill)."""
        t0 = time.time()
        rows = []
        for B in blocks:
            for S in (B['w'], B['h'], 11.99):
                S = float(max(B['w'], B['h'], S)) if S > 11.99 else 11.99
                if S <= max(B['w'], B['h']) + 1e-9 or S >= 12.0:
                    continue
                fc, off, fxy = mp.free_lattice_cells(B['arr'], S, step=0.05)
                tot = B['count'] + fc
                rows.append(dict(block=B['name'], count=B['count'], S=S, fill=fc,
                                 total=tot, offset=list(off)))
                if tot >= TARGET:
                    Ap = mp.place(B['arr'], 0.0, 0.0)
                    cfg = dict(template='single_block_holefill', S=S, block=B['name'],
                               fill=fc, offset=list(off))
                    solve_candidate(f"single_{B['name']}_{S}", [Ap], fxy, cfg, hits, arr_store)
        return dict(elapsed_s=round(time.time() - t0, 2),
                    best=max(rows, key=lambda r: r['total']) if rows else None, rows=rows)

    exp['E0_single_block_holefill'] = run_single_fill()
    print('E0', exp['E0_single_block_holefill'].get('best'), flush=True)
    exp['E1_two_noncomplement'] = run_two_blocks()
    print('E1', exp['E1_two_noncomplement']['best'], flush=True)
    exp['E2_three_blocks'] = run_three_blocks()
    print('E2', exp['E2_three_blocks']['best'], flush=True)
    exp['E3_interlock'] = run_interlock()
    print('E3', exp['E3_interlock']['best'], flush=True)

    payload = dict(
        direction='S2-C mondrian_v2', n=131, L0=L0, target='L_certified < 12.0',
        donor_layout_hash=donor_hash, donor_sha256=common.sha256_file(common.BASELINE),
        catalog=str(mp.CATALOG_PATH), catalog_note='bbox-only directory; tiles rebuilt '
                                                    'from own donor layouts with window_block',
        pool=[dict(name=b['name'], count=b['count'], w=round(b['w'], 6),
                   h=round(b['h'], 6), spec=list(b['spec'])) for b in blocks],
        experiments=exp,
        candidates=hits,
        improved_certified=any(r.get('improved_certified') for r in hits),
        verdict=('certified L<L0 candidate found' if any(r.get('improved_certified') for r in hits)
                 else 'no certified L<12 candidate from Mondrian v2 scans (all negative)'),
        total_elapsed_s=round(time.time() - t_start, 2),
        notes='details in research/s2/work/mondrian2_notes.md',
    )
    if hits:
        np.save(work / 'mondrian2_hits_best.npy',
                arr_store.get(hits[0]['candidate'], np.zeros((0, 3))))
    out_path.write_text(json.dumps(common.jsonable(payload), indent=1, ensure_ascii=False) + '\n')
    print('wrote', out_path, 'elapsed', payload['total_elapsed_s'], flush=True)
    return payload


if __name__ == '__main__':
    main()
