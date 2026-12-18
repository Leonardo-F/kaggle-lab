"""Campaign orchestration for the general-angle tilted-block family.

Phases (all state under research/frontier/candidates/block/):

  screen   coarse anchor screen over every (K, theta, a, b, cols) design
  summary  estimate, per (K,d), the smallest f anchor reached vs baseline
  refine   bisection for the top screened designs of promising (K,d)
  build    explicit construction + squeeze + finalize + official certify
  report   assemble report.json (baseline, target, certification, gains)

Run from ``competitions/squares-in-squares``::

    ../../.venv/bin/python -m research.frontier.block_sweep screen --workers 4
    ../../.venv/bin/python -m research.frontier.block_sweep summary
    ../../.venv/bin/python -m research.frontier.block_sweep refine --workers 4
    ../../.venv/bin/python -m research.frontier.block_sweep build --workers 2
    ../../.venv/bin/python -m research.frontier.block_sweep report
"""
from __future__ import annotations

import argparse
import json
import math
import os
import time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np

from . import block_scan as B
from . import block_build as BB
from . import core

FRONTIER = Path(__file__).resolve().parent
CAND = FRONTIER / 'candidates' / 'block'
SCREEN_DIR = CAND / 'screen'
REFINED = CAND / 'refined.json'
CANDIDATES_JSON = CAND / 'candidates.json'
REPORT = CAND / 'report.json'
STATE = CAND / 'state.json'

DEFAULT_ANGLES = (15.0, 20.0, 25.0, 30.0, 35.0, 40.0, 45.0)
DEFAULT_ANCHORS = (0.50, 0.55, 0.60, 0.65, 0.70, 0.75, 0.80, 0.85,
                   0.90, 0.95, 0.99)
DEFAULT_COLS = (0, 1, 2)


def _ensure():
    SCREEN_DIR.mkdir(parents=True, exist_ok=True)


# ---------------------------------------------------------------------------
# screen
# ---------------------------------------------------------------------------

def _screen_worker(job):
    K, angles, cols, anchors, steps, E = job
    t0 = time.time()
    scr = B.screen_one(K, angles=angles, cols_list=cols, anchors=anchors,
                       steps=steps, E=E, verbose=False)
    rec = dict(scr)
    rec['seconds'] = time.time() - t0
    p = SCREEN_DIR / f'screen_K{K:02d}.json'
    p.write_text(json.dumps(rec, separators=(',', ':')))
    return K, rec['seconds'], len(rec['designs']), rec


def cmd_screen(args):
    _ensure()
    ks = list(range(args.k0, args.k1 + 1))
    anchors = tuple(args.anchors.split(',')) if args.anchors else None
    angles = tuple(float(x) for x in args.angles.split(','))
    cols = tuple(int(x) for x in args.cols.split(','))
    if anchors is not None:
        anchors = tuple(float(x) for x in anchors)
    jobs = [(K, angles, cols, anchors if anchors else DEFAULT_ANCHORS,
             args.steps, args.E) for K in ks]
    t0 = time.time()
    state = dict(phase='screen', ks=ks, angles=list(angles), cols=list(cols),
                 anchors=list(anchors if anchors else DEFAULT_ANCHORS),
                 steps=args.steps, E=args.E, t0=t0)
    (CAND / 'screen_params.json').write_text(json.dumps(state, indent=1))
    done = 0
    if args.workers <= 1:
        it = map(_screen_worker, jobs)
        for K, sec, nd, _ in it:
            done += 1
            print(f'[screen] K={K} {nd} designs {sec:.1f}s '
                  f'({done}/{len(jobs)}, {time.time()-t0:.0f}s)', flush=True)
    else:
        with ProcessPoolExecutor(max_workers=args.workers) as ex:
            for K, sec, nd, _ in ex.map(_screen_worker, jobs):
                done += 1
                print(f'[screen] K={K} {nd} designs {sec:.1f}s '
                      f'({done}/{len(jobs)}, {time.time()-t0:.0f}s)', flush=True)
    print(f'[screen] total {time.time()-t0:.1f}s', flush=True)


# ---------------------------------------------------------------------------
# summary: where does the block family look competitive?
# ---------------------------------------------------------------------------

def _load_screens():
    out = {}
    for p in sorted(SCREEN_DIR.glob('screen_K*.json')):
        r = json.loads(p.read_text())
        out[int(r['K'])] = r
    return out


def _baselines():
    base = BB.load_baseline()
    tgt = BB.load_targets()
    bl = {n: core.side(*base[n].T) for n in base}
    return bl, tgt


def cmd_summary(args):
    screens = _load_screens()
    bl, tgt = _baselines()
    rows = []
    for K, scr in sorted(screens.items()):
        anchors = np.asarray(scr['anchors'], float)
        caps = np.asarray(scr['caps'], np.int64)
        for d in range(1, args.dmax + 1):
            n = K * K + d
            reached = caps >= n
            ok = reached.any(axis=1)
            if not ok.any():
                continue
            idx = np.nonzero(ok)[0]
            first = reached[idx].argmax(axis=1)
            af = anchors[first]
            # best (smallest) anchor reached, tie-break by margin at that anchor
            j = np.lexsort((-(caps[idx, first] - n), af))[0]
            est_f = float(af[j])
            i = int(idx[j])
            r = dict(K=K, d=d, n=n, est_f=est_f,
                     base_f=float(bl[n] - K), target_f=float(tgt[n] - K) if n in tgt else None,
                     top=[dict(theta=float(scr['designs'][ii][0]),
                               a=int(scr['designs'][ii][1]),
                               b=int(scr['designs'][ii][2]),
                               cols=int(scr['designs'][ii][3]),
                               first_f=float(anchors[reached[ii].argmax()]),
                               margin=int(caps[ii, reached[ii].argmax()] - n))
                          for ii in idx[np.lexsort((-(caps[idx, first] - n), af))[:args.top]]])
            rows.append(r)
    rows.sort(key=lambda r: r['base_f'] - r['est_f'], reverse=True)
    (CAND / 'summary.json').write_text(json.dumps(rows, indent=1))
    print(f'[summary] {len(rows)} reachable (K,d); '
          f'potential (base_f - est_f) > 0: {sum(1 for r in rows if r["base_f"] > r["est_f"])}')
    for r in rows[: args.show]:
        print(f"K={r['K']:2d} d={r['d']:2d} n={r['n']:3d} est_f={r['est_f']:.2f} "
              f"base_f={r['base_f']:.4f} tgt_f="
              f"{('%.4f' % r['target_f']) if r['target_f'] is not None else '  nan'} "
              f"potential={r['base_f']-r['est_f']:+.3f}")
    # weak-but-close list
    print('[summary] closest to baseline:')
    for r in sorted(rows, key=lambda r: r['base_f'] - r['est_f'])[:15]:
        print(f"  K={r['K']:2d} d={r['d']:2d} est_f={r['est_f']:.2f} "
              f"base_f={r['base_f']:.4f} gap={r['base_f']-r['est_f']:+.3f}")


# ---------------------------------------------------------------------------
# refine
# ---------------------------------------------------------------------------

def _refine_worker(job):
    K, d, theta, a, b, cols, steps, E, iters = job
    r = B.min_side(K, d, a, b, theta, cols, steps=steps, E=E, iters=iters)
    if r is not None:
        r['screen_theta'] = theta
    return r


def _select_refine_jobs(args):
    rows = json.loads((CAND / 'summary.json').read_text())
    jobs = []
    for r in rows:
        gap = r['base_f'] - r['est_f']
        if gap < args.min_potential:
            continue
        for t in r['top'][: args.top]:
            jobs.append((r['K'], r['d'], t['theta'], t['a'], t['b'], t['cols'],
                         args.steps, args.E, args.iters))
    return jobs


def cmd_refine(args):
    jobs = _select_refine_jobs(args)
    print(f'[refine] {len(jobs)} jobs', flush=True)
    t0 = time.time()
    results = []
    if args.workers <= 1:
        it = map(_refine_worker, jobs)
        for i, r in enumerate(it):
            if r is not None:
                results.append(r)
            if (i + 1) % 25 == 0:
                print(f'[refine] {i+1}/{len(jobs)} {time.time()-t0:.0f}s', flush=True)
    else:
        with ProcessPoolExecutor(max_workers=args.workers) as ex:
            for i, r in enumerate(ex.map(_refine_worker, jobs)):
                if r is not None:
                    results.append(r)
                if (i + 1) % 25 == 0:
                    print(f'[refine] {i+1}/{len(jobs)} {time.time()-t0:.0f}s', flush=True)
    results.sort(key=lambda r: (r['K'], r['d'], r['S']))
    (CAND / 'refined.json').write_text(json.dumps(dict(rows=results,
                                                       elapsed=time.time() - t0)))
    print(f'[refine] {len(results)} results in {time.time()-t0:.0f}s')
    bl, tgt = _baselines()
    best = {}
    for r in results:
        key = (r['K'], r['d'])
        if key not in best or r['S'] < best[key]['S']:
            best[key] = r
    improved = []
    for key, r in sorted(best.items()):
        bf = bl[r['K'] ** 2 + r['d']] - r['K']
        tf = (tgt[r['K'] ** 2 + r['d']] - r['K']) if r['K'] ** 2 + r['d'] in tgt else None
        gap = bf - r['f']
        improved.append(dict(K=key[0], d=key[1], n=r['K'] ** 2 + r['d'],
                             S=r['S'], f=r['f'], base_f=bf,
                             target_f=tf, gap=gap, design=r))
        print(f"  K={key[0]:2d} d={key[1]:2d} f={r['f']:.5f} base_f={bf:.5f} "
              f"gap={gap:+.5f} {r['a']}x{r['b']} th={r['theta']:g} c={r['cols']}")
    (CAND / 'refined_best.json').write_text(json.dumps(improved, indent=1))
    print(f'[refine] best-per-(K,d) with f < base_f: '
          f'{sum(1 for r in improved if r["gap"] > 0)} / {len(improved)}')
    return improved


# ---------------------------------------------------------------------------
# build
# ---------------------------------------------------------------------------

def _build_worker(job):
    K, d, a, b, theta, cols, steps, E, iters, max_iter, rel0 = job
    return BB.build_candidate(K, d, a, b, theta, cols, steps=steps, E=E,
                              iters=iters, squeeze_on=True, max_iter=max_iter,
                              rel0=rel0, save=True)


def cmd_build(args):
    """Pick finalist designs from refined_best.json, then squeeze+certify."""
    if args.finalists:
        finals = json.loads(Path(args.finalists).read_text())
    else:
        finals = json.loads((CAND / 'refined_best.json').read_text())
    scored = []
    for r in finals:
        if r.get('gap', 0) < args.min_gap:
            continue
        des = r['design']
        job = (des['K'], des['d'], des['a'], des['b'], des['theta'],
               des['cols'], args.steps, args.E, args.iters,
               args.max_iter, args.rel0)
        # gain potential: (base - f) / sqrt(n)
        scored.append((r.get('gap', 0.0) / math.sqrt(r['n']), job))
    scored.sort(key=lambda z: -z[0])
    if args.top and len(scored) > args.top:
        scored = scored[: args.top]
    jobs = [j for _, j in scored]
    print(f'[build] {len(jobs)} jobs', flush=True)
    t0 = time.time()
    recs = []
    state_path = CAND / 'build_state.json'
    partial = []
    if args.workers <= 1:
        it = map(_build_worker, jobs)
        for i, rec in enumerate(it):
            recs.append(rec)
            partial.append(rec)
            if (i + 1) % 5 == 0:
                state_path.write_text(json.dumps(partial, indent=1))
            print(f"[build] {i+1}/{len(jobs)} n={rec['n']} L={rec.get('L')} "
                  f"ok={rec.get('ok')} {time.time()-t0:.0f}s", flush=True)
    else:
        with ProcessPoolExecutor(max_workers=args.workers) as ex:
            for i, rec in enumerate(ex.map(_build_worker, jobs)):
                recs.append(rec)
                partial.append(rec)
                state_path.write_text(json.dumps(partial, indent=1))
                print(f"[build] {i+1}/{len(jobs)} n={rec['n']} L={rec.get('L')} "
                      f"ok={rec.get('ok')} {time.time()-t0:.0f}s", flush=True)
    state_path.write_text(json.dumps(recs, indent=1))
    print(f'[build] done {time.time()-t0:.0f}s')


# ---------------------------------------------------------------------------
# report
# ---------------------------------------------------------------------------

def cmd_report(args):
    bl, tgt = _baselines()
    recs = []
    for p in sorted(CAND.glob('build_*.json')):
        try:
            r = json.loads(p.read_text())
        except Exception:
            continue
        if isinstance(r, list):
            recs.extend(r)
        elif isinstance(r, dict):
            recs.append(r)
    # also records embedded in candidate jsonl (legacy)
    best = {}
    for r in recs:
        if r.get('ok') and r.get('path'):
            n = int(r['n'])
            if n not in best or r['L'] < best[n]['L']:
                best[n] = r
    per_n = []
    for n, r in sorted(best.items()):
        Lb = bl.get(n)
        Lt = tgt.get(n)
        per_n.append(dict(n=n, K=r['K'], d=r['d'], L=r['L'], Lc=r['Lc'],
                          base_L=Lb, target_L=Lt,
                          diff_base=(Lb - r['L']) if Lb else None,
                          diff_target=(Lt - r['L']) if Lt else None,
                          weighted_gain=((Lb - r['L']) / math.sqrt(n)) if Lb else None,
                          certified_ok=bool(r['ok']), why=r['why'],
                          params=dict(a=r['a'], b=r['b'], theta=r['theta'],
                                      cols=r['cols'], S=r['S'], steps=r['steps'],
                                      E=r['E'], px=r['px'], py=r['py']),
                          path=r['path'], elapsed=r.get('elapsed')))
    gains = [r for r in per_n if r['weighted_gain'] and r['weighted_gain'] > 0]
    report = dict(
        family='general-angle tilted block a x b + K row-offset DP + cols columns',
        baseline_csv=str(BB.BASELINE_CSV),
        n_total=len(per_n),
        n_improved=len(gains),
        weighted_gain_total=sum(r['weighted_gain'] for r in gains),
        improvement=per_n,
    )
    REPORT.write_text(json.dumps(report, indent=1))
    print(f'[report] {report["n_total"]} certified candidates, '
          f'{report["n_improved"]} beat baseline, '
          f'weighted gain {report["weighted_gain_total"]:.9f}')
    for r in gains:
        print(f"  n={r['n']} L={r['L']:.9f} base={r['base_L']:.9f} "
              f"gain={r['weighted_gain']:+.6f}")


# ---------------------------------------------------------------------------

def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    sub = ap.add_subparsers(dest='cmd', required=True)

    p = sub.add_parser('screen')
    p.add_argument('--k0', type=int, default=8)
    p.add_argument('--k1', type=int, default=31)
    p.add_argument('--angles', default=','.join(str(x) for x in DEFAULT_ANGLES))
    p.add_argument('--cols', default='0,1,2')
    p.add_argument('--anchors', default=None)
    p.add_argument('--steps', type=int, default=10)
    p.add_argument('--E', type=int, default=4)
    p.add_argument('--workers', type=int, default=4)
    p.set_defaults(func=cmd_screen)

    p = sub.add_parser('summary')
    p.add_argument('--dmax', type=int, default=30)
    p.add_argument('--top', type=int, default=12)
    p.add_argument('--show', type=int, default=40)
    p.set_defaults(func=cmd_summary)

    p = sub.add_parser('refine')
    p.add_argument('--min-potential', dest='min_potential', type=float, default=-0.035)
    p.add_argument('--top', type=int, default=6)
    p.add_argument('--steps', type=int, default=28)
    p.add_argument('--E', type=int, default=8)
    p.add_argument('--iters', type=int, default=14)
    p.add_argument('--workers', type=int, default=4)
    p.set_defaults(func=cmd_refine)

    p = sub.add_parser('build')
    p.add_argument('--finalists', default=None)
    p.add_argument('--min-gap', dest='min_gap', type=float, default=-0.02)
    p.add_argument('--top', type=int, default=0)
    p.add_argument('--steps', type=int, default=28)
    p.add_argument('--E', type=int, default=8)
    p.add_argument('--iters', type=int, default=14)
    p.add_argument('--max-iter', dest='max_iter', type=int, default=8000)
    p.add_argument('--rel0', type=float, default=1e-4)
    p.add_argument('--workers', type=int, default=2)
    p.set_defaults(func=cmd_build)

    p = sub.add_parser('report')
    p.set_defaults(func=cmd_report)

    args = ap.parse_args(argv)
    args.func(args)


if __name__ == '__main__':
    main()
