"""S2 direction A — deformation search around the diamond-staircase(7, 7) near-miss.

Target: a 131-tile layout with official v20 ``L_certified < 12.0``.
Budget: every formal candidate construction + repair is <= 300 s wall clock.

The search is a list of *deformation families* around the 133-tile near-miss
(``nearmiss_models.build(S0)``, four waist overlaps of 0.0502525) and around
its feasible ``S = 12.0`` sibling (S1 ``diamond7``).  All families below were
run; none produced a feasible 131-tile layout with side < 12 (see
``work/nearmiss_notes.md`` and ``results/nearmiss_dev.json``).

Usage (from ``competitions/squares-in-squares``)::

    OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 ../../.venv/bin/python \
        -m research.s2.nearmiss_search --mode all

``--mode`` selects one family: ``drop2``, ``waist``, ``bh``, ``block``,
``shift``, ``drop4``, ``slp``, ``insert``, ``best131`` or ``all``.
"""
from __future__ import annotations

import argparse
import itertools
import json
import math
import multiprocessing as mp
import time
from pathlib import Path

import numpy as np

from research.frontier import core
from research.frontier.slp import polish_info
from research.frontier.squeeze import _min_sep, relax_at, squeeze
from research.s1 import common
from research.s2 import nearmiss_models as nm

S2 = common.COMPETITION / 'research' / 's2'
WORK = S2 / 'work'
RESULTS = S2 / 'results'
S0 = nm.S0
L0 = 12.0
INNER_S = 11.999
WAIST = list(nm.WAIST)

# worker globals (filled by the pool initializer, macOS fork keeps them)
_A0 = None
_A12 = None


def _init():
    global _A0, _A12
    _A0 = nm.build(S0)
    _A12 = nm.build(12.0)


def _relax(a, S, max_iter=30000, tolE=1e-22):
    ok, x, y, t, E = relax_at(a[:, 0], a[:, 1], a[:, 2], S, max_iter=max_iter, tolE=tolE)
    return dict(ok=bool(ok), E=float(E), minsep=float(_min_sep(x, y, t)),
                L=float(core.side(x, y, t))), x, y, t


def _job_drop2(pair):
    a = nm.drop(_A12, pair)
    rec, _, _, _ = _relax(a, INNER_S)
    return rec['E'], rec['minsep'], rec['L'], pair


def _job_waist(args):
    src, drop, S = args
    a = nm.drop(_A0 if src == 'S0' else _A12, drop)
    rec, _, _, _ = _relax(a, S)
    return rec['E'], rec['minsep'], rec['L'], src, drop, S


def _job_bh(args):
    seed, sig, sigt = args
    rng = np.random.default_rng(seed)
    a = nm.drop(_A12, (0, 1))  # the S1 diamond7 131 candidate
    x, y, t = a[:, 0].copy(), a[:, 1].copy(), a[:, 2].copy()
    x += rng.normal(0, sig, len(x))
    y += rng.normal(0, sig, len(y))
    t += rng.normal(0, sigt, len(t))
    ok, xx, yy, tt, E = relax_at(x, y, t, INNER_S, max_iter=30000, tolE=1e-22)
    return float(E), float(_min_sep(xx, yy, tt)), float(core.side(xx, yy, tt)), seed, sig, sigt


def _job_block(args):
    seed, sig, sigr, drops = args
    rng = np.random.default_rng(seed)
    a = _A12
    x, y, t = a[:, 0].copy(), a[:, 1].copy(), a[:, 2].copy()
    groups = (np.arange(0, 49),) + nm.STAIR_GROUPS
    for g in groups:
        dx, dy = rng.normal(0, sig, 2)
        ang = rng.normal(0, sigr)
        cx, cy = x[g].mean(), y[g].mean()
        c, s = math.cos(ang), math.sin(ang)
        xx, yy = x[g] - cx, y[g] - cy
        x[g] = cx + xx * c - yy * s + dx
        y[g] = cy + xx * s + yy * c + dy
        t[g] = t[g] + ang
    msk = np.ones(len(a), bool)
    if drops:
        msk[list(drops)] = False
    ok, xx, yy, tt, E = relax_at(x[msk], y[msk], t[msk], INNER_S,
                                 max_iter=30000, tolE=1e-22)
    return float(E), float(_min_sep(xx, yy, tt)), float(core.side(xx, yy, tt)), seed, sig, sigr


def _job_shift(args):
    drops, gi, dx, dy = args
    a = _A12
    x, y, t = a[:, 0].copy(), a[:, 1].copy(), a[:, 2].copy()
    g = nm.STAIR_GROUPS[gi]
    x[g] += dx
    y[g] += dy
    msk = np.ones(len(a), bool)
    msk[list(drops)] = False
    ok, xx, yy, tt, E = relax_at(x[msk], y[msk], t[msk], INNER_S,
                                 max_iter=30000, tolE=1e-22)
    return float(E), float(_min_sep(xx, yy, tt)), float(core.side(xx, yy, tt)), drops, gi, dx, dy


def _job_drop4(args):
    src, drops, S = args
    a = nm.drop(_A0 if src == 'S0' else _A12, drops)
    rec, _, _, _ = _relax(a, S)
    return rec['E'], rec['minsep'], rec['L'], src, drops, S


# ---------------------------------------------------------------------------
# families
# ---------------------------------------------------------------------------

def run_drop2(pool):
    """All C(133, 2) = 8778 drop pairs from the S=12 template at S=11.999."""
    pairs = [(i, j) for i in range(nm.N133) for j in range(i + 1, nm.N133)]
    res = pool.map(_job_drop2, pairs, chunksize=32)
    res.sort()
    rec = dict(name='drop2_relax_scan', trials=len(res),
               S_start=12.0, S_relax=INNER_S,
               feasible=sum(1 for r in res if r[0] < 1e-20),
               best=dict(E=res[0][0], minsep=res[0][1], L=res[0][2], pair=res[0][3]),
               top5=[dict(E=r[0], minsep=r[1], L=r[2], pair=list(r[3])) for r in res[:5]])
    return rec, res


def run_waist(pool):
    """Drop subsets of the 8 waist tiles, from S0 and S12 starts, around S0."""
    jobs = []
    for src in ('S0', 'S12'):
        for i in range(len(WAIST)):
            for j in range(i + 1, len(WAIST)):
                for S in (S0, 11.955, 11.96, 11.97, 11.98, 11.99, INNER_S):
                    jobs.append((src, (WAIST[i], WAIST[j]), S))
        for i in WAIST:
            for S in (S0, 11.96, 11.98, INNER_S):
                jobs.append((src, (i,), S))
    res = sorted(pool.map(_job_waist, jobs, chunksize=8))
    return dict(name='waist_drop_relax', trials=len(res),
                feasible=sum(1 for r in res if r[0] < 1e-20),
                best=dict(E=res[0][0], minsep=res[0][1], L=res[0][2],
                          src=res[0][3], drop=list(res[0][4]), S=res[0][5])), res


def run_bh(pool):
    """Random position+angle kicks of the 131@12 layout, relax at S=11.999."""
    jobs = []
    for seed in range(600):
        for sig, sigt in ((0.01, 0.003), (0.03, 0.01), (0.06, 0.02),
                          (0.15, 0.05), (0.3, 0.1)):
            jobs.append((seed, sig, sigt))
    res = sorted(pool.map(_job_bh, jobs, chunksize=16))
    return dict(name='basin_hop_kicks', trials=len(res),
                feasible=sum(1 for r in res if r[0] < 1e-20),
                best=dict(E=res[0][0], minsep=res[0][1], L=res[0][2],
                          seed=res[0][3], sig=res[0][4], sigt=res[0][5]),
                top5=[dict(E=r[0], minsep=r[1], L=r[2], seed=r[3], sig=r[4], sigt=r[5])
                      for r in res[:5]]), res


def run_block(pool):
    """Rigid-motion kicks of diamond + 4 staircases (optionally 2 waist drops)."""
    jobs = []
    for seed in range(120):
        for sig, sigr in ((0.02, 0.003), (0.05, 0.01), (0.12, 0.025),
                          (0.25, 0.05), (0.5, 0.1)):
            drops = None if seed % 3 else tuple(
                int(v) for v in np.random.default_rng(seed + 9000).choice(WAIST, 2, replace=False))
            jobs.append((seed, sig, sigr, drops))
    res = sorted(pool.map(_job_block, jobs, chunksize=8))
    return dict(name='staircase_block_kicks', trials=len(res),
                feasible=sum(1 for r in res if r[0] < 1e-20),
                best=dict(E=res[0][0], minsep=res[0][1], L=res[0][2],
                          seed=res[0][3], sig=res[0][4], sigr=res[0][5]),
                top5=[dict(E=r[0], minsep=r[1], L=r[2], seed=r[3])
                      for r in res[:5]]), res


def run_shift(pool):
    """Drop a waist pair, then rigidly shift one staircase by up to 1 unit."""
    shifts = [(s, 0.0) for s in (-1.0, -0.5, 0.5, 1.0)] + \
             [(0.0, s) for s in (-1.0, -0.5, 0.5, 1.0)]
    jobs = []
    for i in range(len(WAIST)):
        for j in range(i + 1, len(WAIST)):
            for gi in range(4):
                for dx, dy in shifts:
                    jobs.append(((WAIST[i], WAIST[j]), gi, dx, dy))
    res = sorted(pool.map(_job_shift, jobs, chunksize=8))
    return dict(name='drop2_plus_staircase_shift', trials=len(res),
                feasible=sum(1 for r in res if r[0] < 1e-20),
                best=dict(E=res[0][0], minsep=res[0][1], L=res[0][2],
                          drop=list(res[0][3]), group=res[0][4],
                          dx=res[0][5], dy=res[0][6]),
                top5=[dict(E=r[0], minsep=r[1], L=r[2]) for r in res[:5]]), res


def run_drop4(pool, save=True):
    """Drop 4 waist tiles -> 129 tiles, relax near S0; then squeeze + certify."""
    jobs = []
    for drops in itertools.combinations(WAIST, 4):
        for src in ('S0', 'S12'):
            for S in (S0, 11.94, 11.99):
                jobs.append((src, drops, S))
    res = sorted(pool.map(_job_drop4, jobs, chunksize=8))
    feas = [r for r in res if r[0] < 1e-20]
    rec = dict(name='drop4_waist_to_129', trials=len(res), feasible=len(feas),
               best=dict(E=res[0][0], minsep=res[0][1], L=res[0][2],
                         src=res[0][3], drop=list(res[0][4]), S=res[0][5]),
               note='129 is not the dev target (baseline n=129 L=11.8813 is better); '
                    'this only shows the 4-drop relaxation family is feasible below 12.')
    # take the best S12-start 129 at S=11.99 and squeeze / certify
    if feas:
        cand = None
        for r in feas:
            if r[3] == 'S12' and r[5] == 11.99:
                cand = r
                break
        if cand is not None:
            a = nm.drop(nm.build(12.0), cand[4])
            rec0, x, y, t = _relax(a, 11.99)
            S_q, xq, yq, tq = squeeze(x, y, t, rel0=1e-5, rel_min=1e-11,
                                      max_iter=8000, max_tries=60)
            full = common.shared_polish(xq, yq, tq)
            final_arr = full.pop('_final_arr', None)
            rec['squeeze129'] = dict(drops=list(cand[4]), S_squeezed=float(S_q),
                                     polish=full,
                                     baseline_L0_129=11.881312483682487,
                                     improved=bool(full.get('certified') and
                                                   (full.get('L_certified') or 1e9) < 11.881312483682487))
            if save:
                np.save(WORK / 'nearmiss_raw129.npy', np.stack([xq, yq, tq], 1))
                if final_arr is not None:
                    np.save(WORK / 'nearmiss_129.npy', final_arr)
    return rec, res


def run_slp():
    """SLP polish: from 131@12 (infinitesimally jammed) and from the 129 layout."""
    out = {}
    a = nm.drop(nm.build(12.0), (0, 1))
    _, _, _, info = polish_info(a[:, 0], a[:, 1], a[:, 2], iters=60, time_limit=60,
                                r0=1e-2, certify=True)
    out['slp_131_at_12'] = {k: v for k, v in info.items() if k != 'stats'}
    out['slp_131_at_12']['stats'] = info['stats']
    p129 = WORK / 'nearmiss_raw129.npy'
    if p129.exists():
        z = np.load(p129)
        _, _, _, info2 = polish_info(z[:, 0], z[:, 1], z[:, 2], iters=120, time_limit=45,
                                     r0=1e-2, certify=False)
        out['slp_129'] = {k: v for k, v in info2.items() if k != 'stats'}
        out['slp_129']['stats'] = info2['stats']
    return dict(name='slp_polish', results=out), None


def run_insert(pool=None):
    """Free-placement scan for adding 2 tiles to 129 / 133 layouts."""
    from research.s1.topology_mondrian import overlap_unit_cells
    out = {}
    for tag, a, S in (
        ('133_at_12', nm.build(12.0), 12.0),
        ('129_at_12_drop4', nm.drop(nm.build(12.0), nm.DROP4_129), 12.0),
    ):
        x, y, t = a[:, 0], a[:, 1], a[:, 2]
        ii, jj = np.meshgrid(np.arange(int(math.ceil(S))), np.arange(int(math.ceil(S))),
                             indexing='ij')
        cx, cy = ii.ravel() + 0.5, jj.ravel() + 0.5
        okc = ~overlap_unit_cells(x, y, t, cx, cy).any(axis=0)
        okc &= (cx + 0.5 < S + 1e-9) & (cy + 0.5 < S + 1e-9)
        out[tag] = dict(free_integer_cells=int(okc.sum()),
                        cells=[[round(float(cx[k]), 2), round(float(cy[k]), 2)]
                               for k in np.where(okc)[0][:20]])
    return dict(name='insert2_free_placement_scan', results=out), None


def run_best131():
    """Save the best near-feasible 131 state found (pair (74,131) at S=11.999)."""
    pair = (74, 131)
    rec, x, y, t = _relax(nm.drop(nm.build(12.0), pair), INNER_S)
    arr = np.stack([x, y, t], 1)
    np.save(WORK / 'nearmiss_best131.npy', arr)
    return dict(name='best_near_feasible_131', pair=list(pair), S_relax=INNER_S,
                E=rec['E'], minsep=rec['minsep'], L=rec['L'],
                array_hash=common.layout_hash(arr),
                certified=False,
                note='E ~1.5e-7 residual, 63 pairs overlap ~1e-4; not a legal layout.'), None


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--mode', default='all',
                    choices=['all', 'drop2', 'waist', 'bh', 'block', 'shift',
                             'drop4', 'slp', 'insert', 'best131'])
    ap.add_argument('--out', default=str(RESULTS / 'nearmiss_dev.json'))
    ap.add_argument('--workers', type=int, default=8)
    args = ap.parse_args(argv)

    WORK.mkdir(parents=True, exist_ok=True)
    RESULTS.mkdir(parents=True, exist_ok=True)
    np.save(WORK / 'nearmiss_raw133.npy', nm.build(S0))

    t0 = time.time()
    ctx = mp.get_context('fork')
    pool = ctx.Pool(args.workers, initializer=_init) if args.workers > 1 else None
    if args.workers <= 1:
        _init()

    out = dict(
        protocol=dict(n=131, L0=L0, target='L_certified < 12.0',
                      S0_near_miss=float(S0), S_supplied=12.0, inner_S=INNER_S,
                      official_scorer='core.certify_arrays (v20 literal text)',
                      note='dev only; holdout 209/239 untouched'),
        models='research/s2/nearmiss_models.py',
        verdict='no certified improvement for n=131',
        experiments=[],
        artifacts={},
    )
    run = {k: None for k in ('drop2', 'waist', 'bh', 'block', 'shift',
                             'drop4', 'slp', 'insert', 'best131')}

    def do(key, fn, *a):
        if args.mode not in ('all', key):
            return
        t1 = time.time()
        rec, raw = fn(*a) if a else fn()
        rec['elapsed_s'] = round(time.time() - t1, 2)
        out['experiments'].append(rec)
        print(f'[{key}] {rec.get("trials", "")} trials, feasible={rec.get("feasible", "")} '
              f'({rec["elapsed_s"]}s)', flush=True)

    do('drop2', run_drop2, pool)
    do('waist', run_waist, pool)
    do('bh', run_bh, pool)
    do('block', run_block, pool)
    do('shift', run_shift, pool)
    if args.mode in ('all', 'drop4'):
        # run_drop4 uses the pool and also writes the 129 artifact
        t1 = time.time()
        rec, raw = run_drop4(pool)
        rec['elapsed_s'] = round(time.time() - t1, 2)
        out['experiments'].append(rec)
        print(f'[drop4] {rec["trials"]} trials, feasible={rec["feasible"]} '
              f'({rec["elapsed_s"]}s)', flush=True)
        out['artifacts']['nearmiss_raw129.npy'] = str(WORK / 'nearmiss_raw129.npy')
        if 'squeeze129' in rec:
            out['spinoff_129'] = rec['squeeze129']
    do('slp', run_slp)
    do('insert', run_insert)
    do('best131', run_best131)

    if pool is not None:
        pool.close()
        pool.join()
    out['total_elapsed_s'] = round(time.time() - t0, 2)
    Path(args.out).write_text(json.dumps(common.jsonable(out), indent=1,
                                         ensure_ascii=False) + '\n')
    print('wrote', args.out, 'total', out['total_elapsed_s'], 's')
    return out


if __name__ == '__main__':
    main()
