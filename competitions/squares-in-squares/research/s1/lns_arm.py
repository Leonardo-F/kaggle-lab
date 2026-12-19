"""S1 control arm A: existing LNS on the dev set (n = 131, 155).

Protocol: ``research/s1/PROTOCOL.md``.  Run from the competition directory::

    OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 ../../.venv/bin/python \
        -m research.s1.lns_arm --n 131 155

For each requested dev n this runner:

  1. loads the protocol donor (``common.load_donor``) and verifies the donor
     CSV SHA-256, array hash and L0 against the pre-registered values;
  2. calls ``research.frontier.lns.run`` with the frozen arm-A config
     (seed=1, mode='lns', all 23 kinds, probe quench, 300 s budget,
     polish_on_improve=False, deep defaults from ``common.LNS_CONFIG``);
  3. saves the raw LNS-best array (when it differs from the donor) and applies
     the shared postprocessing ``common.shared_polish`` (squeeze -> finalize ->
     unchanged official v20 ``core.certify_arrays`` literal path);
  4. writes ``research/s1/work/lns_n<n>.json`` and refreshes the dev summary
     ``research/s1/results/lns_dev.json``.

Only the dev set {131, 155} is accepted; holdout n is rejected on purpose.

Output JSON top-level keys follow the shared convention consumed by
``research/s1/summarize.py`` (L0, L_raw, L_polished, L_final, L_certified,
certified, certify_reason, raw_hash, final_hash, elapsed_s, budget_s, gain,
score_gain, improved_certified).  ``L_polished`` is the ``shared_polish``
post-squeeze field; ``L_final`` is the post-finalize side; ``L_certified`` is
the side accepted by the official v20 metric.
"""
from __future__ import annotations

# Single-threaded numerics: must be set before importing numpy/numba.
import os

for _thread_var in ('OMP_NUM_THREADS', 'OPENBLAS_NUM_THREADS',
                    'MKL_NUM_THREADS', 'NUMEXPR_NUM_THREADS'):
    os.environ.setdefault(_thread_var, '1')

import argparse
import json
import platform
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

import numpy as np

from research.frontier import core, lns
from research.s1 import common

ARM = 'A_lns'
PROTOCOL = 'research/s1/PROTOCOL.md'
SUMMARY_PATH = common.S1_DIR / 'results' / 'lns_dev.json'

# Pre-registered values from PROTOCOL.md (checked, never silently relaxed).
EXPECTED_DONOR_HASH = {131: 'd1c4e422c8a5407a', 155: 'ef56061cfaac5260'}
EXPECTED_L0 = {131: 12.0, 155: 13.0}
EXPECTED_LNS_CONFIG = dict(
    seed=1,
    mode='lns',
    quench_mode='probe',
    rel_probe=2e-6,
    probe_max_iter=2000,
    polish_on_improve=False,
    deep_rel0=1e-5,
    deep_rel_min=1e-9,
    deep_max_iter=6000,
    deep_max_tries=40,
    budget_s=300.0,
)

# Files whose bytes determine the run (recorded as evidence for FREEZE).
CODE_FILES = (
    'research/s1/lns_arm.py',
    'research/s1/common.py',
    'research/frontier/lns.py',
    'research/frontier/squeeze.py',
    'research/frontier/core.py',
    'algorithms/validation/official.py',
    'vendor/metric_v20.py',
)


def _utc_now():
    return datetime.now(timezone.utc).isoformat(timespec='seconds')


def _rel(path):
    """Path relative to the competition root, for portable records."""
    try:
        return str(Path(path).resolve().relative_to(common.COMPETITION))
    except ValueError:
        return str(path)


def _write_json(path, obj):
    """Atomic JSON write (two arms may refresh the summary concurrently)."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + f'.tmp{os.getpid()}')
    tmp.write_text(json.dumps(common.jsonable(obj), indent=1, ensure_ascii=False) + '\n')
    os.replace(tmp, path)


def _code_hashes():
    out = {}
    for rel in CODE_FILES:
        p = common.COMPETITION / rel
        if p.is_file():
            out[rel] = common.sha256_file(p)
    return out


def _environment():
    try:
        import numba
        numba_version = numba.__version__
    except Exception:  # pragma: no cover - only for bookkeeping
        numba_version = None
    try:
        import scipy
        scipy_version = scipy.__version__
    except Exception:  # pragma: no cover
        scipy_version = None
    return {
        'python': sys.version.split()[0],
        'numpy': np.__version__,
        'numba': numba_version,
        'scipy': scipy_version,
        'platform': platform.platform(),
        'machine': platform.machine(),
        'cpu_count': os.cpu_count(),
        'omp_num_threads': os.environ.get('OMP_NUM_THREADS'),
        'openblas_num_threads': os.environ.get('OPENBLAS_NUM_THREADS'),
        'mkl_num_threads': os.environ.get('MKL_NUM_THREADS'),
        'numexpr_num_threads': os.environ.get('NUMEXPR_NUM_THREADS'),
        'argv': list(sys.argv),
    }


def _search_config(budget_s):
    """Effective, recorded configuration of the arm-A search call."""
    return {
        'call': 'research.frontier.lns.run',
        'budget_s': float(budget_s),
        'seed': int(common.LNS_CONFIG['seed']),
        'mode': common.LNS_CONFIG['mode'],
        'kinds': None,
        'kind_catalog': list(lns.KINDS),
        'n_kinds': len(lns.KINDS),
        'quench_mode': common.LNS_CONFIG['quench_mode'],
        'rel_probe': common.LNS_CONFIG['rel_probe'],
        'probe_max_iter': common.LNS_CONFIG['probe_max_iter'],
        'polish_on_improve': common.LNS_CONFIG['polish_on_improve'],
        'deep_rel0': common.LNS_CONFIG['deep_rel0'],
        'deep_rel_min': common.LNS_CONFIG['deep_rel_min'],
        'deep_max_iter': common.LNS_CONFIG['deep_max_iter'],
        'deep_max_tries': common.LNS_CONFIG['deep_max_tries'],
        # Defaults of lns.run left untouched by the protocol call.
        'run_defaults_untouched': {
            'time_limit': None,
            'polish_time': 8.0,
            'T0': None,
            'T1': None,
            'restart_frac': 3e-3,
            'verbose_every': 0,
            'progress': None,
            'log': None,
        },
        'polish': {
            'function': 'research.s1.common.shared_polish',
            'squeeze': dict(common.POLISH_KW),
            'finalize_tol': common.FINALIZE_TOL,
            'certifier': 'research.frontier.core.certify_arrays (unchanged official v20 literal)',
        },
    }


def _clean_search_rec(rec):
    """Copy of the lns.run record without the (large) best_history list."""
    out = {k: v for k, v in rec.items() if k != 'best_history'}
    hist = rec.get('best_history') or []
    out['best_history_len'] = len(hist)
    out['best_history_omitted'] = True
    if hist:
        out['first_improve'] = {'t_s': float(hist[0][0]), 'L': float(hist[0][1])}
        out['last_improve'] = {'t_s': float(hist[-1][0]), 'L': float(hist[-1][1])}
    else:
        out['first_improve'] = None
        out['last_improve'] = None
    return out


def run_one(n, budget_s=None):
    """Run the pre-registered arm-A pipeline for one dev n; return the record."""
    n = int(n)
    if n not in common.DEV:
        raise SystemExit(f'refusing n={n}: arm A is preregistered for dev {common.DEV} only')
    budget_s = float(common.BUDGET_S if budget_s is None else budget_s)
    _t_run0 = time.perf_counter()

    # ---- frozen protocol sanity checks ----------------------------------
    if common.LNS_CONFIG != EXPECTED_LNS_CONFIG:
        raise RuntimeError('common.LNS_CONFIG drifts from the pre-registered values')
    if float(common.BUDGET_S) != 300.0:
        raise RuntimeError('common.BUDGET_S is not the pre-registered 300 s')
    donor_file_sha = common.sha256_file(common.BASELINE)
    if donor_file_sha != common.DONOR_SHA256:
        raise RuntimeError('donor CSV SHA-256 does not match PROTOCOL.md')

    donor, dmeta = common.load_donor(n)
    donor_hash = dmeta['donor_sha256']
    L0 = float(dmeta['L0'])
    if donor_hash != EXPECTED_DONOR_HASH[n]:
        raise RuntimeError(f'donor array hash {donor_hash} != preregistered {EXPECTED_DONOR_HASH[n]}')
    if abs(L0 - EXPECTED_L0[n]) > 1e-12:
        raise RuntimeError(f'donor L0 {L0!r} != preregistered {EXPECTED_L0[n]!r}')
    if donor.shape != (n, 3) or not np.isfinite(donor).all():
        raise RuntimeError(f'bad donor array for n={n}: shape={donor.shape}')
    x, y, t = donor[:, 0].copy(), donor[:, 1].copy(), donor[:, 2].copy()

    protocol_run = bool(budget_s == float(common.BUDGET_S))
    print(f'[armA] n={n} L0={L0!r} donor={donor_hash} budget={budget_s}s '
          f'seed={common.LNS_CONFIG["seed"]} protocol_run={protocol_run}', flush=True)

    # ---- 1) LNS search (frozen arm-A call) ------------------------------
    run_kwargs = dict(common.LNS_CONFIG)
    run_kwargs['budget_s'] = budget_s
    t0 = time.perf_counter()
    rec, bx, by, bt = lns.run(n, x, y, t, kinds=None, log=None, **run_kwargs)
    search_wall_s = time.perf_counter() - t0
    search_rec = _clean_search_rec(rec)

    raw_arr = np.ascontiguousarray(
        np.stack([np.asarray(bx, np.float64), np.asarray(by, np.float64),
                  np.asarray(bt, np.float64)], axis=1), dtype=np.float64)
    if raw_arr.shape != (n, 3) or not np.isfinite(raw_arr).all():
        raise RuntimeError(f'bad raw LNS-best array for n={n}: {raw_arr.shape}')
    raw_hash = common.layout_hash(raw_arr)
    raw_L = float(core.side(raw_arr[:, 0], raw_arr[:, 1], raw_arr[:, 2]))
    if abs(raw_L - float(rec['Lbest'])) > 1e-12:
        raise RuntimeError(f'raw side {raw_L!r} != lns.run Lbest {rec["Lbest"]!r}')
    if abs(float(rec['L0']) - L0) > 1e-12:
        raise RuntimeError(f'lns.run L0 {rec["L0"]!r} != donor L0 {L0!r}')

    print(f'[armA] n={n} LNS done: trials={rec["trials"]} relaxed={rec["relaxed"]} '
          f'accepted={rec["accepted"]} improved={rec["improved"]} '
          f'Lbest={rec["Lbest"]!r} elapsed={rec["elapsed"]:.1f}s '
          f'(wall {search_wall_s:.1f}s)', flush=True)

    work_dir = common.WORK_DIR
    work_dir.mkdir(parents=True, exist_ok=True)
    raw_path = work_dir / f'lns_n{n}.npy'
    final_path = work_dir / f'lns_n{n}_final.npy'

    raw_saved = raw_hash != donor_hash
    if raw_saved:
        np.save(raw_path, raw_arr)
        if common.layout_hash(np.load(raw_path)) != raw_hash:
            raise RuntimeError('raw .npy reload hash mismatch')
    elif raw_path.exists():
        # A previous run may have left an array that the new record does not claim.
        raw_path.unlink()
    print(f'[armA] n={n} raw_hash={raw_hash} raw_saved={raw_saved} '
          f'raw_path={_rel(raw_path) if raw_saved else None}', flush=True)

    # ---- 2) shared postprocessing + official v20 certification ---------
    t1 = time.perf_counter()
    pol = common.shared_polish(raw_arr[:, 0], raw_arr[:, 1], raw_arr[:, 2])
    polish_wall_s = time.perf_counter() - t1
    final_arr = pol.pop('_final_arr', None)
    pol_public = dict(pol)
    pol_public['wall_elapsed_s'] = round(polish_wall_s, 3)

    certified = bool(pol.get('certified', False))
    L_certified = pol.get('L_certified')
    final_hash = pol.get('final_hash')
    final_saved = False
    if certified:
        if final_arr is None or final_hash is None:
            raise RuntimeError('shared_polish reported certified without final array/hash')
        final_arr = np.ascontiguousarray(np.asarray(final_arr, np.float64), dtype=np.float64)
        if final_arr.shape != (n, 3) or common.layout_hash(final_arr) != final_hash:
            raise RuntimeError('certified final array hash mismatch')
        np.save(final_path, final_arr)
        if common.layout_hash(np.load(final_path)) != final_hash:
            raise RuntimeError('final .npy reload hash mismatch')
        final_saved = True
    elif final_path.exists():
        final_path.unlink()

    # ---- 3) classify with the shared protocol helper -------------------
    verdict = common.classify(
        {'n': n, 'certified': certified, 'L_certified': L_certified}, L0)
    improved_certified = bool(verdict['improved_certified'])
    gain = float(verdict['gain'])
    score_gain = float(verdict['score_gain'])

    total_wall_s = time.perf_counter() - _t_run0

    record = {
        'arm': ARM,
        'n': n,
        'protocol': PROTOCOL,
        'generated_at_utc': _utc_now(),
        'protocol_run': protocol_run,
        'budget_s': budget_s,
        'L0': L0,
        'donor_sha256': donor_hash,
        'donor_hash': donor_hash,
        'donor_file_sha256': donor_file_sha,
        'donor': {
            'csv': _rel(common.BASELINE),
            'csv_sha256': donor_file_sha,
            'array_sha256': donor_hash,
            'L0': L0,
            'n': n,
        },
        'config': {
            **_search_config(budget_s),
            'threads': {k: os.environ.get(k) for k in (
                'OMP_NUM_THREADS', 'OPENBLAS_NUM_THREADS',
                'MKL_NUM_THREADS', 'NUMEXPR_NUM_THREADS')},
        },
        'environment': _environment(),
        'code_sha256': _code_hashes(),
        'search': search_rec,
        'polish': pol_public,
        'raw_hash': raw_hash,
        'L_raw': raw_L,
        'L_polished': pol.get('L_polished'),
        'L_final': pol.get('L_final'),
        'L_certified': L_certified,
        'certified': certified,
        'certify_reason': pol.get('certify_reason'),
        'final_hash': final_hash,
        'improved_certified': improved_certified,
        'gain': gain,
        'score_gain': score_gain,
        'trials': int(rec['trials']),
        'relaxed': int(rec['relaxed']),
        'accepted': int(rec['accepted']),
        'improved': int(rec['improved']),
        'kind_wins': rec['kind_wins'],
        'kind_trials': rec['kind_trials'],
        'elapsed_s': total_wall_s,
        'elapsed': {
            'search_s': round(search_wall_s, 3),
            'search_internal_elapsed_s': float(rec['elapsed']),
            'polish_s': round(polish_wall_s, 3),
            'total_s': round(total_wall_s, 3),
        },
        'wall_elapsed_s': round(total_wall_s, 3),
        'arrays': {
            'raw': {
                'path': _rel(raw_path) if raw_saved else None,
                'saved': raw_saved,
                'sha256': raw_hash,
                'same_as_donor': not raw_saved,
            },
            'final': {
                'path': _rel(final_path) if final_saved else None,
                'saved': final_saved,
                'sha256': final_hash,
            },
        },
        'verdict': verdict,
    }

    _write_json(work_dir / f'lns_n{n}.json', record)
    print(f'[armA] n={n} polish: L_polished={record["L_polished"]!r} '
          f'L_final={record["L_final"]!r} L_certified={L_certified!r} '
          f'certified={certified} reason={pol.get("certify_reason")!r} '
          f'improved_certified={improved_certified} '
          f'gain={gain!r} score_gain={score_gain!r}', flush=True)
    if improved_certified:
        print(f'[armA] CERTIFIED_IMPROVEMENT n={n} L_certified={L_certified!r} '
              f'final_hash={final_hash} final_path={_rel(final_path)}', flush=True)
    print(f'[armA] n={n} total_wall={total_wall_s:.1f}s record='
          f'{_rel(work_dir / f"lns_n{n}.json")}', flush=True)
    return record


def _summary_row(rec, path):
    arrays = rec.get('arrays', {})
    return {
        'n': int(rec['n']),
        'work_json': _rel(path),
        'L0': rec.get('L0'),
        'L_raw': rec.get('L_raw'),
        'L_polished': rec.get('L_polished'),
        'L_final': rec.get('L_final'),
        'L_certified': rec.get('L_certified'),
        'certified': rec.get('certified'),
        'certify_reason': rec.get('certify_reason'),
        'improved_certified': rec.get('improved_certified'),
        'gain': rec.get('gain'),
        'score_gain': rec.get('score_gain'),
        'trials': rec.get('trials'),
        'relaxed': rec.get('relaxed'),
        'accepted': rec.get('accepted'),
        'improved': rec.get('improved'),
        'kind_wins': rec.get('kind_wins'),
        'raw_hash': rec.get('raw_hash'),
        'final_hash': rec.get('final_hash'),
        'raw_npy': arrays.get('raw', {}).get('path'),
        'final_npy': arrays.get('final', {}).get('path'),
        'donor_sha256': rec.get('donor_sha256'),
        'budget_s': rec.get('budget_s'),
        'search_elapsed_s': rec.get('elapsed', {}).get('search_s'),
        'polish_elapsed_s': rec.get('elapsed', {}).get('polish_s'),
        'elapsed_s': rec.get('elapsed_s'),
    }


def write_summary():
    """Refresh ``results/lns_dev.json`` from whatever dev records exist."""
    runs = []
    missing = []
    for n in common.DEV:
        path = common.WORK_DIR / f'lns_n{n}.json'
        if not path.is_file():
            missing.append(n)
            continue
        rec = json.loads(path.read_text())
        runs.append(_summary_row(rec, path))
    payload = {
        'arm': ARM,
        'protocol': PROTOCOL,
        'donor_csv': _rel(common.BASELINE),
        'donor_file_sha256': common.DONOR_SHA256,
        'dev': list(common.DEV),
        'budget_s': float(common.BUDGET_S),
        'seed': int(common.LNS_CONFIG['seed']),
        'generated_at_utc': _utc_now(),
        'complete': not missing,
        'missing_n': missing,
        'count': len(runs),
        'runs': runs,
        'dev_improved': any(bool(r['improved_certified']) for r in runs),
        'improved_ns': [r['n'] for r in runs if r['improved_certified']],
        'certified_ns': [r['n'] for r in runs if r['certified']],
        'total_certified_score_gain': sum(
            float(r['score_gain'] or 0.0) for r in runs if r['improved_certified']),
        'all_protocol_budget': all(r['budget_s'] == float(common.BUDGET_S) for r in runs),
        'code_sha256': _code_hashes(),
        'field_notes': {
            'L_polished': 'shared_polish post-squeeze side (before finalize dilation)',
            'L_final': 'shared_polish post-finalize side before official certification',
            'L_certified': 'official v20 literal-path side, null unless certified',
            'certified': 'unchanged official v20 core.certify_arrays returned ok',
            'improved_certified': 'certified and L_certified < L0 - 1e-9 (common.classify)',
            'score_gain': '(L0 - L_certified)/sqrt(n) when certified, else 0.0',
        },
    }
    _write_json(SUMMARY_PATH, payload)
    return payload


def _print_table(payload):
    print(f"{'n':>4} {'L0':>8} {'L_raw':>14} {'L_pol':>14} {'L_final':>14} "
          f"{'L_cert':>14} {'cert':>5} {'improved':>8} {'trials':>7} "
          f"{'elapsed_s':>9}", flush=True)
    for r in payload['runs']:
        def f(v):
            return format(v, '.9f') if isinstance(v, (int, float)) else '-'
        print(f"{r['n']:>4} {f(r['L0']):>8} {f(r['L_raw']):>14} "
              f"{f(r['L_polished']):>14} {f(r['L_final']):>14} "
              f"{f(r['L_certified']):>14} {str(r['certified']):>5} "
              f"{str(r['improved_certified']):>8} {str(r['trials']):>7} "
              f"{f(r['elapsed_s']):>9}", flush=True)


def main(argv=None):
    ap = argparse.ArgumentParser(
        description='S1 arm A (existing LNS control) for dev n=131,155')
    ap.add_argument('--n', nargs='+', type=int, default=list(common.DEV),
                    help='dev puzzle n values (only 131 and 155 are allowed)')
    ap.add_argument('--budget-s', type=float, default=None,
                    help='override the 300 s search budget (debug only; '
                         'non-protocol runs are marked protocol_run=false)')
    ap.add_argument('--summarize-only', action='store_true',
                    help='rebuild results/lns_dev.json from existing work JSONs')
    args = ap.parse_args(argv)

    ns = list(dict.fromkeys(int(v) for v in args.n))
    bad = [v for v in ns if v not in common.DEV]
    if bad:
        ap.error(f'refusing non-dev n={bad}; arm A is preregistered for {list(common.DEV)} only')

    if args.summarize_only:
        payload = write_summary()
        _print_table(payload)
        return 0

    for n in ns:
        run_one(n, budget_s=args.budget_s)
    payload = write_summary()
    _print_table(payload)
    if payload['dev_improved']:
        print('[armA] DEV IMPROVED: n=' + ','.join(map(str, payload['improved_ns'])),
              flush=True)
    else:
        print('[armA] no certified dev improvement', flush=True)
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
