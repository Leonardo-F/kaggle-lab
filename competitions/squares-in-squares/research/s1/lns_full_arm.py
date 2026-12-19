"""S1 dev-only diagnostic: full-quench LNS on n = 131, 155 (task-4).

The pre-registered arm A uses ``quench_mode='probe'``.  On these two donors the
three-stage probe (``tolE=1e-22``) accepted 0 trials in 300 s, so the control is
weak.  This supplementary *diagnostic* keeps every other pre-registered setting
(seed=1, mode='lns', kinds=None, polish_on_improve=False, budget_s=300,
single-thread) and only switches ``quench_mode`` to ``'full'``.

It is **dev-only and not pre-registered**: only n in {131, 155} are accepted,
the protocol arm-A files (``work/lns_n*.json``, ``results/lns_dev.json``) are
never modified, and no holdout n is read.

Run from the competition directory::

    OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 ../../.venv/bin/python \
        -m research.s1.lns_full_arm --n 131 155

Writes ``work/lns_full_n<n>.json``, optional ``work/lns_full_n<n>*.npy`` and
``results/lns_full_dev.json``.
"""
from __future__ import annotations

# Single-threaded numerics: must be set before importing numpy/numba.
import os

for _thread_var in ('OMP_NUM_THREADS', 'OPENBLAS_NUM_THREADS',
                    'MKL_NUM_THREADS', 'NUMEXPR_NUM_THREADS'):
    os.environ.setdefault(_thread_var, '1')

import argparse
import inspect
import json
import time

import numpy as np

from research.frontier import core, lns
from research.s1 import common
from research.s1 import lns_arm as arm_a

ARM = 'A_lns_full'
PROTOCOL = arm_a.PROTOCOL
SUMMARY_PATH = common.S1_DIR / 'results' / 'lns_full_dev.json'

# Frozen arm-A config with the single diagnostic deviation (quench_mode).
EXPECTED_FULL_CONFIG = dict(arm_a.EXPECTED_LNS_CONFIG, quench_mode='full')

# Both the new runner and the arm-A helper module it imports determine the run.
FULL_CODE_FILES = ('research/s1/lns_full_arm.py',) + arm_a.CODE_FILES

DIAGNOSTIC_NOTE = (
    "Dev-only supplementary diagnostic (task-4): identical to preregistered "
    "arm A except quench_mode='full'. Not a pre-registered result and does "
    "not modify or replace work/lns_n*.json or results/lns_dev.json."
)


def _quench_defaults():
    """Defaults ``lns.run`` uses when it calls ``lns.quench`` in full mode."""
    sig = inspect.signature(lns.quench)
    out = {}
    for name in ('max_iter_big', 'max_iter_small', 'tol_e'):
        p = sig.parameters.get(name)
        out[name] = (None if p is None or p.default is inspect.Parameter.empty
                     else p.default)
    return out


def _code_hashes():
    out = {}
    for rel in FULL_CODE_FILES:
        p = common.COMPETITION / rel
        if p.is_file():
            out[rel] = common.sha256_file(p)
    return out


def _search_config(budget_s):
    """Recorded effective configuration of the full-quench diagnostic run."""
    cfg = dict(arm_a._search_config(budget_s))
    cfg['quench_mode'] = 'full'
    cfg['diagnostic_only'] = True
    cfg['preregistered_arm'] = False
    cfg['deviation_from_protocol'] = "quench_mode='full' (task-4 dev-only diagnostic)"
    cfg['ignored_in_full_mode'] = {
        'rel_probe': cfg['rel_probe'],
        'probe_max_iter': cfg['probe_max_iter'],
    }
    cfg['quench_defaults_used'] = _quench_defaults()
    return cfg


def _full_run_kwargs(budget_s):
    """common.LNS_CONFIG with only quench_mode switched to 'full'."""
    kw = dict(common.LNS_CONFIG)
    kw['quench_mode'] = 'full'
    kw['budget_s'] = float(budget_s)
    return kw


def run_one_full(n, budget_s=None):
    """Run the full-quench diagnostic for one dev n; return the record."""
    n = int(n)
    if n not in common.DEV:
        raise SystemExit(f'refusing n={n}: diagnostic is for dev {common.DEV} only')
    budget_s = float(common.BUDGET_S if budget_s is None else budget_s)
    _t_run0 = time.perf_counter()

    # ---- frozen protocol sanity checks (same donor + same non-quench knobs) ----
    if common.LNS_CONFIG != arm_a.EXPECTED_LNS_CONFIG:
        raise RuntimeError('common.LNS_CONFIG drifts from the pre-registered values')
    if _full_run_kwargs(budget_s) != dict(EXPECTED_FULL_CONFIG, budget_s=budget_s):
        raise RuntimeError('full-quench diagnostic config drifts from EXPECTED_FULL_CONFIG')
    if float(common.BUDGET_S) != 300.0:
        raise RuntimeError('common.BUDGET_S is not the pre-registered 300 s')
    donor_file_sha = common.sha256_file(common.BASELINE)
    if donor_file_sha != common.DONOR_SHA256:
        raise RuntimeError('donor CSV SHA-256 does not match PROTOCOL.md')

    donor, dmeta = common.load_donor(n)
    donor_hash = dmeta['donor_sha256']
    L0 = float(dmeta['L0'])
    if donor_hash != arm_a.EXPECTED_DONOR_HASH[n]:
        raise RuntimeError(f'donor array hash {donor_hash} != preregistered {arm_a.EXPECTED_DONOR_HASH[n]}')
    if abs(L0 - arm_a.EXPECTED_L0[n]) > 1e-12:
        raise RuntimeError(f'donor L0 {L0!r} != preregistered {arm_a.EXPECTED_L0[n]!r}')
    if donor.shape != (n, 3) or not np.isfinite(donor).all():
        raise RuntimeError(f'bad donor array for n={n}: shape={donor.shape}')
    x, y, t = donor[:, 0].copy(), donor[:, 1].copy(), donor[:, 2].copy()

    protocol_run = bool(budget_s == float(common.BUDGET_S))
    print(f'[armA-full] n={n} L0={L0!r} donor={donor_hash} budget={budget_s}s '
          f'seed={common.LNS_CONFIG["seed"]} quench_mode=full '
          f'protocol_run={protocol_run}', flush=True)

    # ---- 1) LNS search: only quench_mode differs from the protocol call ----
    t0 = time.perf_counter()
    rec, bx, by, bt = lns.run(n, x, y, t, kinds=None, log=None,
                              **_full_run_kwargs(budget_s))
    search_wall_s = time.perf_counter() - t0
    search_rec = arm_a._clean_search_rec(rec)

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

    print(f'[armA-full] n={n} LNS done: trials={rec["trials"]} relaxed={rec["relaxed"]} '
          f'accepted={rec["accepted"]} improved={rec["improved"]} '
          f'Lbest={rec["Lbest"]!r} elapsed={rec["elapsed"]:.1f}s '
          f'(wall {search_wall_s:.1f}s)', flush=True)

    work_dir = common.WORK_DIR
    work_dir.mkdir(parents=True, exist_ok=True)
    raw_path = work_dir / f'lns_full_n{n}.npy'
    final_path = work_dir / f'lns_full_n{n}_final.npy'

    raw_saved = raw_hash != donor_hash
    if raw_saved:
        np.save(raw_path, raw_arr)
        if common.layout_hash(np.load(raw_path)) != raw_hash:
            raise RuntimeError('raw .npy reload hash mismatch')
    elif raw_path.exists():
        raw_path.unlink()
    print(f'[armA-full] n={n} raw_hash={raw_hash} raw_saved={raw_saved} '
          f'raw_path={arm_a._rel(raw_path) if raw_saved else None}', flush=True)

    # ---- 2) identical shared postprocessing + official v20 certification ----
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

    # ---- 3) classify with the shared protocol helper ----------------------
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
        'task': 'task-4',
        'diagnostic_only': True,
        'preregistered_arm': False,
        'note': DIAGNOSTIC_NOTE,
        'generated_at_utc': arm_a._utc_now(),
        'protocol_run': protocol_run,
        'budget_s': budget_s,
        'L0': L0,
        'donor_sha256': donor_hash,
        'donor_hash': donor_hash,
        'donor_file_sha256': donor_file_sha,
        'donor': {
            'csv': arm_a._rel(common.BASELINE),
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
        'environment': arm_a._environment(),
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
                'path': arm_a._rel(raw_path) if raw_saved else None,
                'saved': raw_saved,
                'sha256': raw_hash,
                'same_as_donor': not raw_saved,
            },
            'final': {
                'path': arm_a._rel(final_path) if final_saved else None,
                'saved': final_saved,
                'sha256': final_hash,
            },
        },
        'verdict': verdict,
    }

    arm_a._write_json(work_dir / f'lns_full_n{n}.json', record)
    print(f'[armA-full] n={n} polish: L_polished={record["L_polished"]!r} '
          f'L_final={record["L_final"]!r} L_certified={L_certified!r} '
          f'certified={certified} reason={pol.get("certify_reason")!r} '
          f'improved_certified={improved_certified} '
          f'gain={gain!r} score_gain={score_gain!r}', flush=True)
    if improved_certified:
        print(f'[armA-full] CERTIFIED_IMPROVEMENT n={n} L_certified={L_certified!r} '
              f'final_hash={final_hash} final_path={arm_a._rel(final_path)}', flush=True)
    print(f'[armA-full] n={n} total_wall={total_wall_s:.1f}s record='
          f'{arm_a._rel(work_dir / f"lns_full_n{n}.json")}', flush=True)
    return record


def _probe_reference():
    """Read-only pointer to the pre-registered probe-mode arm-A result."""
    out = {}
    for n in common.DEV:
        p = common.WORK_DIR / f'lns_n{n}.json'
        if p.is_file():
            r = json.loads(p.read_text())
            out[str(n)] = {
                'work_json': arm_a._rel(p),
                'trials': r.get('trials'),
                'relaxed': r.get('relaxed'),
                'L_raw': r.get('L_raw'),
                'L_certified': r.get('L_certified'),
                'certified': r.get('certified'),
                'improved_certified': r.get('improved_certified'),
            }
    return out


def write_summary():
    """Refresh ``results/lns_full_dev.json`` from dev full-quench records."""
    runs = []
    missing = []
    for n in common.DEV:
        path = common.WORK_DIR / f'lns_full_n{n}.json'
        if not path.is_file():
            missing.append(n)
            continue
        rec = json.loads(path.read_text())
        runs.append(arm_a._summary_row(rec, path))
    payload = {
        'arm': ARM,
        'task': 'task-4',
        'diagnostic_only': True,
        'preregistered_arm': False,
        'note': DIAGNOSTIC_NOTE,
        'protocol': PROTOCOL,
        'donor_csv': arm_a._rel(common.BASELINE),
        'donor_file_sha256': common.DONOR_SHA256,
        'dev': list(common.DEV),
        'budget_s': float(common.BUDGET_S),
        'seed': int(common.LNS_CONFIG['seed']),
        'generated_at_utc': arm_a._utc_now(),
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
        'probe_reference': _probe_reference(),
        'code_sha256': _code_hashes(),
        'field_notes': {
            'diagnostic_only': 'true: dev-only task-4 supplement, not pre-registered arm A',
            'L_polished': 'shared_polish post-squeeze side (before finalize dilation)',
            'L_final': 'shared_polish post-finalize side before official certification',
            'L_certified': 'official v20 literal-path side, null unless certified',
            'certified': 'unchanged official v20 core.certify_arrays returned ok',
            'improved_certified': 'certified and L_certified < L0 - 1e-9 (common.classify)',
            'score_gain': '(L0 - L_certified)/sqrt(n) when certified, else 0.0',
        },
    }
    arm_a._write_json(SUMMARY_PATH, payload)
    return payload


def main(argv=None):
    ap = argparse.ArgumentParser(
        description='S1 dev-only full-quench LNS diagnostic for n=131,155')
    ap.add_argument('--n', nargs='+', type=int, default=list(common.DEV),
                    help='dev puzzle n values (only 131 and 155 are allowed)')
    ap.add_argument('--budget-s', type=float, default=None,
                    help='override the 300 s search budget (debug only; '
                         'non-protocol runs are marked protocol_run=false)')
    ap.add_argument('--summarize-only', action='store_true',
                    help='rebuild results/lns_full_dev.json from existing work JSONs')
    args = ap.parse_args(argv)

    ns = list(dict.fromkeys(int(v) for v in args.n))
    bad = [v for v in ns if v not in common.DEV]
    if bad:
        ap.error(f'refusing non-dev n={bad}; diagnostic is for {list(common.DEV)} only')

    if args.summarize_only:
        payload = write_summary()
        arm_a._print_table(payload)
        return 0

    for n in ns:
        run_one_full(n, budget_s=args.budget_s)
    payload = write_summary()
    arm_a._print_table(payload)
    if payload['dev_improved']:
        print('[armA-full] DEV IMPROVED: n=' + ','.join(map(str, payload['improved_ns'])),
              flush=True)
    else:
        print('[armA-full] no certified dev improvement', flush=True)
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
