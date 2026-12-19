"""S2 direction B CLI: staircase-fault scan, MILP packing, v20 certification.

Run from ``competitions/squares-in-squares`` (threads pinned)::

    OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 ../../.venv/bin/python \
        -m research.s2.faultline_search scan \
        --k 11 --cut-a 10 --cut-b 11 --shift 0.5 --step 0.05 --deg-step 2.5

    OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 ../../.venv/bin/python \
        -m research.s2.faultline_search pack \
        --k 11 --cut-a 9 --cut-b 11 --shift 0.5 --step 0.2 --deg-step 5 \
        --time-limit 25 --certify

``scan`` reproduces the no-go: with ``cut_a=10, cut_b=11`` (all 121 upright
squares kept) and ``shift=0.5`` the 23-cell brick ribbon contains no legal
unit square at any angle (exhaustive on the sampled lattice).

``pack`` solves a maximum non-overlapping placement set over the candidate
conflict graph with HiGHS (``scipy.optimize.milp``), then, with ``--certify``,
builds a full layout (upright blocks + chosen tilted squares), runs the
protocol postprocessing ``research.s1.common.shared_polish`` (squeeze ->
finalize -> unchanged official v20) and appends one record to
``research/s2/results/faultline_dev.json`` (or ``--out``).  A certified
improvement is saved to ``research/s2/work/faultline_n<n>.npy``.

Dev only: n in {131, 155}.  Never touches holdout 209/239.
"""
from __future__ import annotations

import argparse
import json
import math
import time
from pathlib import Path

import numpy as np

from research.frontier import core
from research.s1 import common
from research.s2 import faultline_models as fm

S2 = Path(__file__).resolve().parent
DEFAULT_OUT = S2 / 'results' / 'faultline_dev.json'
WORK = S2 / 'work'
TARGET = {11: 131, 12: 155}  # k -> n


def _degs(deg_step):
    return [d for d in np.arange(deg_step, 90.0, deg_step)]


def cmd_scan(args):
    res = dict(k=args.k, cut_a=args.cut_a, cut_b=args.cut_b, shift=args.shift,
               step=args.step, deg_step=args.deg_step, per_degree={})
    for deg in _degs(args.deg_step):
        cand, occ, lo, hi = fm.candidates(args.k, args.cut_a, args.cut_b,
                                          args.shift, [deg], step=args.step,
                                          include_axis=False)
        res['per_degree'][f'{deg:g}'] = int(len(cand))
    res['upright'] = int(len(occ))
    res['bbox_side'] = float(hi - lo)
    res['total_legal'] = int(sum(res['per_degree'].values()))
    print(json.dumps(res, indent=1))
    if args.out:
        common.write_json(args.out, res)
    return res


def cmd_pack(args):
    t0 = time.time()
    degs = _degs(args.deg_step)
    cand, occ, lo, hi = fm.candidates(args.k, args.cut_a, args.cut_b,
                                      args.shift, degs, step=args.step,
                                      include_axis=not args.no_axis)
    rec = dict(kind='pack', k=args.k, cut_a=args.cut_a, cut_b=args.cut_b,
               shift=args.shift, step=args.step, degrees=degs,
               bbox_side=float(hi - lo), upright=int(len(occ)),
               n_candidates=int(len(cand)),
               graph_elapsed_s=round(time.time() - t0, 2))
    print(f'candidates={len(cand)} upright={len(occ)} side={hi - lo:.4f}', flush=True)
    sel = fm.max_packing(cand, time_limit=args.time_limit)
    rec['pack_elapsed_s'] = round(time.time() - t0, 2)
    if sel is None:
        rec.update(milp_status='no_incumbent', n_tilted=None,
                   certified=False, note='MILP hit the time limit before an incumbent')
        print('MILP: no incumbent', flush=True)
        _write(args, rec)
        return rec
    tilted = cand[sel]
    rec['n_tilted'] = int(len(tilted))
    rec['n_total'] = int(len(occ) + len(tilted))
    rec['angle_hist'] = {}
    for ang in np.round(np.degrees(tilted[:, 2]), 6):
        rec['angle_hist'][str(float(ang))] = rec['angle_hist'].get(str(float(ang)), 0) + 1
    print(f'MILP: tilted={len(tilted)} total={rec["n_total"]} '
          f't={rec["pack_elapsed_s"]}s', flush=True)

    if not args.certify:
        rec['certified'] = False
        _write(args, rec)
        return rec

    n = TARGET[args.k]
    need = n - int(len(occ))
    if need < 0 or len(tilted) < need:
        rec.update(certified=False, improved_certified=False,
                   note=f'need {need} tilted squares for n={n}, got {len(tilted)}')
        print(rec['note'], flush=True)
        _write(args, rec)
        return rec
    # keep exactly `need` tilted squares (symmetric selection: x+y ascending)
    order = np.argsort(tilted[:, 0] + tilted[:, 1])
    chosen = tilted[order][:need]
    x, y, t = fm.build_layout(args.k, args.cut_a, args.cut_b, args.shift, chosen)
    d = fm.describe(x, y, t)
    rec.update(n=int(n), chosen_describe=d)
    print('pre-polish:', d, flush=True)
    if not (d['L'] < args.L0 + 1e-9 and d['min_sep'] > -1e-6):
        rec.update(certified=False, improved_certified=False,
                   note='layout invalid before polish (overlap or side too big)')
        _write(args, rec)
        return rec
    pol = common.shared_polish(x, y, t)
    rec['polish'] = pol
    common.classify(rec, args.L0)
    rec['n'] = int(n)
    rec['ok'] = bool(pol.get('certified'))
    print('polish: L_raw=%.6f L_polished=%.6f L_certified=%s certified=%s' % (
        pol['L_raw'], pol['L_polished'], pol.get('L_certified'), pol.get('certified')),
        flush=True)
    if pol.get('certified') and pol.get('_final_arr') is not None:
        arr = np.asarray(pol['_final_arr'], float)
        if pol['L_certified'] < args.L0 - 1e-9:
            out = WORK / f'faultline_n{n}.npy'
            np.save(out, arr)
            rec['saved_npy'] = str(out)
            rec['final_hash'] = pol.get('final_hash')
            print('IMPROVED: saved', out, flush=True)
    _write(args, rec)
    return rec


def _write(args, rec):
    path = Path(args.out) if args.out else DEFAULT_OUT
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists():
        try:
            obj = json.loads(path.read_text())
        except Exception:
            obj = {}
    else:
        obj = {}
    obj.setdefault('direction', 'B_staircase_fault')
    obj.setdefault('protocol', 'research/s2/PLAN.md')
    obj.setdefault('dev', [131, 155])
    obj.setdefault('runs', [])
    obj['runs'].append(common.jsonable(rec))
    obj['updated_at_utc'] = time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime())
    common.write_json(path, obj)
    print('wrote', path, flush=True)


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    sub = p.add_subparsers(dest='cmd', required=True)

    s = sub.add_parser('scan')
    s.add_argument('--k', type=int, default=11)
    s.add_argument('--cut-a', type=int, default=10)
    s.add_argument('--cut-b', type=int, default=11)
    s.add_argument('--shift', type=float, default=0.5)
    s.add_argument('--step', type=float, default=0.05)
    s.add_argument('--deg-step', type=float, default=2.5)
    s.add_argument('--out', default=None)
    s.set_defaults(func=cmd_scan)

    q = sub.add_parser('pack')
    q.add_argument('--k', type=int, default=11)
    q.add_argument('--cut-a', type=int, default=9)
    q.add_argument('--cut-b', type=int, default=11)
    q.add_argument('--shift', type=float, default=0.5)
    q.add_argument('--step', type=float, default=0.2)
    q.add_argument('--deg-step', type=float, default=5.0)
    q.add_argument('--time-limit', type=float, default=25.0)
    q.add_argument('--no-axis', action='store_true')
    q.add_argument('--certify', action='store_true')
    q.add_argument('--L0', type=float, default=12.0)
    q.add_argument('--out', default=None)
    q.set_defaults(func=cmd_pack)

    args = p.parse_args(argv)
    return args.func(args)


if __name__ == '__main__':
    main()
