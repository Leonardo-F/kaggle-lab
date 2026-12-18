"""Small-n (<=324) directed search at the public per-puzzle target sides.

Baseline: ``research/frontier/round1/merged_round1.csv``.
Targets:  ``research/frontier/reference/small_targets_2026-12-19.json``
          ([[n, L], ...], 105 entries, sorted by weighted gap; target values
          only -- no public coordinates are read).

Attempt factories (all run at the fixed target side L = target for that n):

  grid    random grid start (target_repair style) -> pressure L-BFGS-B at L
  shrink  baseline layout scaled to L + noise (optionally cluster rotation)
          -> numba L-BFGS (``squeeze.relax_at``) at L
  lns     one ``lns.perturb`` perturbation of the baseline -> relax_at at L
  grow    lns.perturb -> relax at L*(1+g) -> relax at L

After a batch the best (most feasible) pose is run through the fixed-angle LP
``contact.repair`` chain (trust 0.6, 0.4, 0.2, 0.1); any valid layout whose
side is below the baseline is finalized, certified with
``core.certify_arrays`` and saved as a ``(n,3)`` float64 npy in
``research/frontier/candidates/small/``.

Run from ``competitions/squares-in-squares``::

    OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 ../../.venv/bin/python \
        -m research.frontier.small_targets run --workers 8 --ns top20 \
        --grid 400 --shrink 400 --lns 400 --seconds 600
"""
from __future__ import annotations

import argparse
import ctypes
import hashlib
import json
import math
import time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np

from . import core
from .squeeze import relax_at

COMP = core.COMPETITION
BASE_CSV = COMP / 'research' / 'frontier' / 'round1' / 'merged_round1.csv'
TARGETS_JSON = COMP / 'research' / 'frontier' / 'reference' / 'small_targets_2026-12-19.json'
OUT = COMP / 'research' / 'frontier' / 'candidates' / 'small'
REPORT = OUT / 'report.json'
STATE = OUT / 'state.json'
LIB = Path('/tmp/packing-pressure.so')

LOSS = None
_BASE = None
_TGT = None


# ---------------------------------------------------------------------------
# process-local init / helpers
# ---------------------------------------------------------------------------

def _init_worker(lib):
    global LOSS
    native = ctypes.CDLL(str(lib))
    fn = native.pressure_loss
    arr = np.ctypeslib.ndpointer(dtype=np.float64, flags='C_CONTIGUOUS')
    fn.argtypes = (ctypes.c_int, ctypes.c_double, arr, arr)
    fn.restype = ctypes.c_double
    LOSS = fn


def _pressure_loss(x, n, side):
    g = np.empty_like(x)
    return LOSS(n, side, x, g), g


def _sep(P):
    return core.min_sep(P[:, 0], P[:, 1], P[:, 2])


def _side(P):
    return core.side(P[:, 0], P[:, 1], P[:, 2])


def _grid_seed(n, Lt, rng):
    m = int(math.ceil(math.sqrt(n)))
    idx = rng.choice(m * m, n, replace=False)
    pts = np.array([(i % m + .5, i // m + .5) for i in idx], float) * (Lt / m)
    x = np.zeros((n, 3))
    x[:, 0], x[:, 1] = pts[:, 0], pts[:, 1]
    x[:, :2] += rng.normal(scale=Lt / m * .25, size=(n, 2))
    x[:, 2] = rng.choice([0., np.pi / 4, rng.uniform(0, np.pi / 2)], n)
    x[:, :2] = np.clip(x[:, :2], .55, Lt - .55)
    return x


def _scaled_base(base_arr, Lt, rng, noise):
    x, y, t = core.normalize(base_arr[:, 0].copy(), base_arr[:, 1].copy(),
                             base_arr[:, 2].copy())
    L0 = core.side(x, y, t)
    f = Lt / L0
    x = (x - .5 * x.max()) * f + .5 * Lt
    y = (y - .5 * y.max()) * f + .5 * Lt
    if noise > 0:
        x = x + rng.normal(scale=noise, size=len(x))
        y = y + rng.normal(scale=noise, size=len(y))
    return x, y, t


# ---------------------------------------------------------------------------
# attempt at fixed target side
# ---------------------------------------------------------------------------

def _do_attempt(method, base_arr, n, Lt, rng, maxiter):
    if method == 'grid':
        from scipy.optimize import minimize
        x = _grid_seed(n, Lt, rng)
        r = minimize(_pressure_loss, x.ravel(), args=(n, Lt), jac=True,
                     method='L-BFGS-B',
                     options={'maxiter': maxiter, 'ftol': 2e-15, 'gtol': 1e-9})
        return r.x.reshape(n, 3)
    if method == 'shrink':
        noise = float(rng.choice([0.005, 0.01, 0.02, 0.04, 0.08]))
        x, y, t = _scaled_base(base_arr, Lt, rng, noise)
        if rng.random() < .5:
            c = int(rng.integers(n))
            near = np.hypot(x - x[c], y - y[c]) < rng.uniform(1.0, 3.0)
            t = t.copy()
            t[near] += float(rng.choice([-1, 1]) * rng.uniform(.1, .4))
        ok, x1, y1, t1, E = relax_at(x, y, t, Lt, max_iter=maxiter)
        return np.stack([x1, y1, t1], 1)
    if method == 'lns':
        from . import lns
        x, y, t = core.normalize(base_arr[:, 0].copy(), base_arr[:, 1].copy(),
                                 base_arr[:, 2].copy())
        L0 = core.side(x, y, t)
        px, py, pt, kind, pinned = lns.perturb(x, y, t, rng, L0)
        ok, x1, y1, t1, E = relax_at(px, py, pt, Lt, max_iter=maxiter)
        return np.stack([x1, y1, t1], 1)
    if method == 'grow':
        from . import lns
        x, y, t = core.normalize(base_arr[:, 0].copy(), base_arr[:, 1].copy(),
                                 base_arr[:, 2].copy())
        L0 = core.side(x, y, t)
        px, py, pt, kind, pinned = lns.perturb(x, y, t, rng, L0)
        g = float(rng.choice([.005, .01, .02, .04]))
        ok, x1, y1, t1, E = relax_at(px, py, pt, Lt * (1 + g),
                                     max_iter=min(maxiter, 4000))
        ok, x1, y1, t1, E = relax_at(x1, y1, t1, Lt, max_iter=maxiter)
        return np.stack([x1, y1, t1], 1)
    raise ValueError(method)


def _repair_chain(P, Lt, base_L, rng=None, try_squeeze=True):
    """Try to turn an infeasible pose into a valid layout with side < base_L.

    Returns (array, side, how) or None.
    """
    from algorithms.continuous.contact import repair as contact_repair
    P = P.copy()
    sep = _sep(P)
    if sep >= -1e-11:
        side = _side(P)
        if side < base_L - 1e-10:
            return P, side, 'raw'
    Q = P.copy()
    for trust in (.6, .4, .2, .1):
        try:
            rep = contact_repair(Q, trust)
        except Exception:
            rep = None
        if rep is None:
            break
        Q, side = rep
        sep = _sep(Q)
        if sep >= -1e-11:
            break
    if _sep(Q) >= -1e-11 and _side(Q) < base_L - 1e-10:
        return Q, _side(Q), 'repair'
    # final fallback: the frontier squeeze from the repaired state
    if try_squeeze:
        try:
            from .squeeze import squeeze
            S1, x1, y1, t1 = squeeze(Q[:, 0].copy(), Q[:, 1].copy(), Q[:, 2].copy(),
                                     rel0=1e-4, max_tries=30, max_iter=4000)
            if np.isfinite(S1) and S1 < base_L:
                R = np.stack([x1, y1, t1], 1)
                if _sep(R) >= -1e-11:
                    return R, _side(R), 'repair+squeeze'
        except Exception:
            pass
    return None


# ---------------------------------------------------------------------------
# worker: one (n, method) batch
# ---------------------------------------------------------------------------

def _run_batch(args):
    """Worker entry: run ``attempts`` of one method for one n."""
    job = args
    n, Lt, Lb, method, seed, attempts, seconds, maxiter = (
        job['n'], job['Lt'], job['Lb'], job['method'], job['seed'],
        job['attempts'], job['seconds'], job['maxiter'])
    base_arr = np.asarray(job['base'], float)
    rng = np.random.default_rng(seed)
    t0 = time.time()
    best_sep = -1e9
    best_P = None
    tried = 0
    hit = None
    for k in range(attempts):
        if time.time() - t0 > seconds:
            break
        try:
            P = _do_attempt(method, base_arr, n, Lt, rng, maxiter)
        except Exception:
            continue
        tried += 1
        sep = _sep(P)
        if sep > best_sep:
            best_sep = sep
            best_P = P.copy()
        if sep >= -1e-11:
            cand = _repair_chain(P, Lt, Lb, try_squeeze=False)
            if cand is not None:
                hit = (cand[0], cand[1], cand[2], k + 1)
                break
    if hit is None and best_P is not None:
        # one repair pass on the best pose of the batch
        cand = _repair_chain(best_P, Lt, Lb)
        if cand is not None:
            hit = (cand[0], cand[1], cand[2], tried)
    rec = dict(n=int(n), target=float(Lt), base=float(Lb), method=method,
               seed=int(seed), attempts=tried, seconds=time.time() - t0,
               maxiter=int(maxiter), best_sep=float(best_sep))
    if hit is not None:
        arr, side, how, at = hit
        rec.update(hit=True, hit_how=how, hit_at=int(at), side=float(side))
    else:
        rec['hit'] = False
    return rec, (hit[0] if hit is not None else None)


# ---------------------------------------------------------------------------
# driver
# ---------------------------------------------------------------------------

def _set_paths(baseline=None, out=None):
    """Override the module paths for another baseline / candidate directory."""
    global BASE_CSV, OUT, REPORT, STATE
    if baseline:
        BASE_CSV = Path(baseline).resolve()
    if out:
        OUT = Path(out).resolve()
        REPORT = OUT / 'report.json'
        STATE = OUT / 'state.json'
        OUT.mkdir(parents=True, exist_ok=True)


def _load():
    base = core.load_submission(BASE_CSV)
    targets = json.loads(TARGETS_JSON.read_text())
    return base, targets


def cmd_run(args):
    global OUT
    _set_paths(getattr(args, 'baseline', None), getattr(args, 'out', None))
    OUT.mkdir(parents=True, exist_ok=True)
    base, targets = _load()
    tgt = dict((int(a), float(b)) for a, b in targets)
    if args.ns == 'all':
        ns = [int(a) for a, _ in targets]
    elif args.ns.startswith('top'):
        ns = [int(a) for a, _ in targets[: int(args.ns[3:])]]
    else:
        ns = [int(x) for x in args.ns.split(',') if x]
    methods = [m for m in ('grid', 'shrink', 'lns', 'grow')
               if getattr(args, m) not in (None, 0, '0')]
    jobs = []
    for i, n in enumerate(ns):
        Lb = core.side(*base[n].T)
        for j, m in enumerate(methods):
            jobs.append(dict(n=n, Lt=tgt[n], Lb=Lb, method=m,
                             seed=args.seed + 1000 * i + j,
                             attempts=getattr(args, m),
                             seconds=args.seconds,
                             maxiter=args.maxiter,
                             base=base[n].tolist()))
    print(f'[small] {len(jobs)} jobs: ns={ns} methods={methods} '
          f'attempts={ {m: getattr(args, m) for m in methods} } '
          f'seconds/job={args.seconds}', flush=True)
    t0 = time.time()
    recs = []
    hits = []
    with ProcessPoolExecutor(max_workers=args.workers,
                             initializer=_init_worker,
                             initargs=(str(LIB),)) as ex:
        for rec, arr in ex.map(_run_batch, jobs, chunksize=1):
            recs.append(rec)
            msg = (f"[small] n={rec['n']:3d} {rec['method']:6s} "
                   f"tries={rec['attempts']:4d} t={rec['seconds']:.1f}s "
                   f"best_sep={rec['best_sep']:.2e}")
            if rec['hit']:
                msg += f"  HIT side={rec['side']:.9f} ({rec['hit_how']})"
                hits.append((rec, arr))
                # certify immediately
                ok, Lc, why = core.certify_arrays(arr[:, 0], arr[:, 1], arr[:, 2])
                rec['certified'] = bool(ok)
                rec['L_certified'] = float(Lc) if ok else None
                rec['why'] = why
                if ok and Lc < rec['base'] - 1e-10:
                    arr64 = np.ascontiguousarray(arr, np.float64)
                    h = hashlib.sha256(arr64.tobytes()).hexdigest()[:12]
                    tag = f"n{rec['n']:04d}__{rec['method']}__{h}"
                    p = OUT / (tag + '.npy')
                    np.save(p, arr64)
                    rec['path'] = str(p)
                    rec['gain'] = (rec['base'] - Lc) / math.sqrt(rec['n'])
                    msg += f" CERT ok L={Lc:.9f} gain={rec['gain']:.6f}"
            print(msg, flush=True)
            STATE.write_text(json.dumps(dict(
                elapsed=time.time() - t0, jobs=len(jobs), done=len(recs),
                methods=methods, ns=ns, attempts={m: getattr(args, m) for m in methods},
                seconds=args.seconds, maxiter=args.maxiter, seed=args.seed,
                records=recs), indent=1))
    # ---------------- summary / report ----------------
    elapsed = time.time() - t0
    certified = [r for r in recs if r.get('path')]
    for r in certified:
        r['gain'] = (r['base'] - r['L_certified']) / math.sqrt(r['n'])
    best_by_n = {}
    for r in recs:
        k = (r['n'], r['method'])
        best_by_n.setdefault(r['n'], []).append(
            dict(method=r['method'], attempts=r['attempts'], seconds=r['seconds'],
                 best_sep=r['best_sep'], hit=r['hit'],
                 side=r.get('side'), how=r.get('hit_how')))
    report = dict(
        task='small n (<=324) target-side directed search',
        baseline_csv=str(BASE_CSV),
        targets_json=str(TARGETS_JSON),
        config=dict(ns=ns, methods=methods,
                    attempts={m: getattr(args, m) for m in methods},
                    seconds_per_job=args.seconds, maxiter=args.maxiter,
                    seed=args.seed, workers=args.workers),
        elapsed=elapsed,
        n_jobs=len(jobs),
        total_attempts=sum(r['attempts'] for r in recs),
        hits=[r for r in recs if r['hit']],
        certified=certified,
        n_improved=len(certified),
        weighted_gain=sum(r['gain'] for r in certified),
        per_n=best_by_n,
        records=recs,
        notes=[
            'Every accepted layout is certified by core.certify_arrays on the '
            'exact repr(float) text; only certified layouts with L < baseline '
            'are saved to candidates/small/.',
            'best_sep is the largest per-batch core.min_sep (>= -1e-11 is legal).',
        ],
    )
    REPORT.write_text(json.dumps(report, indent=1))
    print(f'[small] done in {elapsed:.0f}s: {len(recs)} job batches, '
          f'{sum(r["attempts"] for r in recs)} attempts, '
          f'{len(certified)} certified hits, '
          f'gain {report["weighted_gain"]:.9f}', flush=True)



# ---------------------------------------------------------------------------
# LNS sweep from the baseline at its own side (perturbation + quench)
# ---------------------------------------------------------------------------

def _lns_worker(job):
    from . import lns
    n = job['n']
    x = np.asarray(job['x'], float)
    y = np.asarray(job['y'], float)
    t = np.asarray(job['t'], float)
    out, bx, by, bt = lns.run(
        n, x, y, t, budget_s=job['budget'], seed=job['seed'],
        mode=job.get('mode', 'lns'), quench_mode=job.get('quench_mode', 'probe'),
        log=None, verbose_every=0)
    arr = np.stack([bx, by, bt], 1) if out['Lbest'] < out['L0'] - 1e-12 else None
    return dict(out=out, n=n, seed=job['seed'], arr=arr)


def cmd_lns(args):
    _set_paths(getattr(args, 'baseline', None), getattr(args, 'out', None))
    OUT.mkdir(parents=True, exist_ok=True)
    base, targets = _load()
    tgt = dict((int(a), float(b)) for a, b in targets)
    if args.ns == 'all':
        ns = [int(a) for a, _ in targets]
    elif args.ns.startswith('top'):
        ns = [int(a) for a, _ in targets[: int(args.ns[3:])]]
    else:
        ns = [int(x) for x in args.ns.split(',') if x]
    seeds = [int(x) for x in args.seeds.split(',')]
    jobs = []
    for i, n in enumerate(ns):
        a = base[n]
        for j, sd in enumerate(seeds):
            jobs.append(dict(n=n, x=a[:, 0].tolist(), y=a[:, 1].tolist(),
                             t=a[:, 2].tolist(), budget=args.budget,
                             seed=sd * 1000 + i,
                             mode=args.mode, quench_mode=args.quench_mode))
    print(f'[lns-small] {len(jobs)} jobs, ns={ns}, seeds={seeds}, '
          f'budget={args.budget}s', flush=True)
    t0 = time.time()
    recs = []
    saved = []
    with ProcessPoolExecutor(max_workers=args.workers) as ex:
        for r in ex.map(_lns_worker, jobs, chunksize=1):
            out = r['out']
            rec = dict(n=r['n'], seed=r['seed'], L0=out['L0'], Lbest=out['Lbest'],
                       gain=out['gain'], trials=out['trials'],
                       relaxed=out['relaxed'], accepted=out['accepted'],
                       improved=out['improved'], elapsed=out['elapsed'],
                       target=tgt.get(r['n']), base=out['L0'])
            arr = r['arr']
            if arr is not None:
                ok, Lc, why = core.certify_arrays(arr[:, 0], arr[:, 1], arr[:, 2])
                rec['certified'] = bool(ok)
                rec['L_certified'] = float(Lc) if ok else None
                rec['why'] = why
                if ok and Lc < out['L0'] - 1e-10:
                    arr64 = np.ascontiguousarray(arr, np.float64)
                    h = hashlib.sha256(arr64.tobytes()).hexdigest()[:12]
                    p = OUT / f"n{r['n']:04d}__lns_s{r['seed']}__{h}.npy"
                    np.save(p, arr64)
                    rec['path'] = str(p)
                    rec['gain'] = (out['L0'] - Lc) / math.sqrt(r['n'])
                    saved.append(rec)
                    print(f"[lns-small] WIN n={r['n']} seed={r['seed']} "
                          f"{out['L0']:.9f} -> {Lc:.9f} "
                          f"gain={rec['gain']:.6f} trials={out['trials']}", flush=True)
                else:
                    print(f"[lns-small] candidate n={r['n']} not better/cert: "
                          f"{why} Lc={Lc}", flush=True)
            else:
                print(f"[lns-small] n={r['n']} seed={r['seed']} "
                      f"Lbest={out['Lbest']:.9f} trials={out['trials']}",
                      flush=True)
            recs.append(rec)
            STATE.write_text(json.dumps(dict(
                elapsed=time.time() - t0, phase='lns', jobs=len(jobs),
                done=len(recs), records=recs), indent=1))
    elapsed = time.time() - t0
    report = dict(
        phase='lns', baseline_csv=str(BASE_CSV), ns=ns, seeds=seeds,
        budget_s=args.budget, mode=args.mode, quench_mode=args.quench_mode,
        workers=args.workers, elapsed=elapsed, n_jobs=len(jobs),
        n_improved=len(saved),
        weighted_gain=sum(r['gain'] for r in saved),
        saved=saved, records=recs,
        notes=['LNS/basin-hopping from the round1 baseline at its own side; '
               'any certified L < baseline is saved to candidates/small/.'])
    rname = f'report_lns_{args.tag}.json' if getattr(args, 'tag', '') else 'report_lns.json'
    (OUT / rname).write_text(json.dumps(report, indent=1))
    print(f'[lns-small] done {elapsed:.0f}s: {len(saved)} improvements, '
          f'gain {report["weighted_gain"]:.9f}', flush=True)



def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    sub = ap.add_subparsers(dest='cmd', required=True)
    p = sub.add_parser('run')
    p.add_argument('--workers', type=int, default=8)
    p.add_argument('--ns', default='top20')
    p.add_argument('--grid', type=int, default=0)
    p.add_argument('--shrink', type=int, default=0)
    p.add_argument('--lns', type=int, default=0)
    p.add_argument('--grow', type=int, default=0)
    p.add_argument('--seconds', type=float, default=60.0)
    p.add_argument('--maxiter', type=int, default=800)
    p.add_argument('--seed', type=int, default=20261219)
    p.add_argument('--baseline', default=None)
    p.add_argument('--out', default=None)
    p.set_defaults(func=cmd_run)

    p = sub.add_parser('lns')
    p.add_argument('--workers', type=int, default=8)
    p.add_argument('--ns', default='all')
    p.add_argument('--seeds', default='1')
    p.add_argument('--budget', type=float, default=10.0)
    p.add_argument('--mode', default='lns')
    p.add_argument('--quench-mode', dest='quench_mode', default='probe')
    p.add_argument('--baseline', default=None)
    p.add_argument('--out', default=None)
    p.add_argument('--tag', default='')
    p.set_defaults(func=cmd_lns)
    a = ap.parse_args(argv)
    a.func(a)


if __name__ == '__main__':
    main()
