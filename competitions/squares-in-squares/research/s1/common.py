"""Shared S1 harness: donor loading, shared postprocessing and certification.

Protocol: ``research/s1/PROTOCOL.md``.  Everything here is arm-independent so
that the LNS control (A) and the topology construction (B) can be compared with
identical bookkeeping and identical postprocessing.
"""
from __future__ import annotations

import hashlib
import json
import math
import time
from pathlib import Path

import numpy as np

from research.frontier import core
from research.frontier.squeeze import finalize, squeeze

COMPETITION = core.COMPETITION
S1_DIR = COMPETITION / 'research' / 's1'
WORK_DIR = S1_DIR / 'work'
BASELINE = COMPETITION / 'submissions' / 'rectangular_core-score-22.691862509.csv'
DONOR_SHA256 = 'e9675b84b4bf79d7197131c02fe0ac1a0c66cecd068e628a8419fe683e68fb08'

DEV = (131, 155)
HOLDOUT = (209, 239)
RESERVED = (341, 379)

# Shared postprocessing quota (identical for both arms; protocol section).
POLISH_KW = dict(rel0=1e-5, rel_min=1e-9, max_iter=6000, max_tries=40)
FINALIZE_TOL = 2e-12

BUDGET_S = 300.0
LNS_CONFIG = dict(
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
    budget_s=BUDGET_S,
)


def sha256_file(path):
    h = hashlib.sha256()
    with Path(path).open('rb') as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b''):
            h.update(chunk)
    return h.hexdigest()


def layout_hash(a):
    """SHA-256 prefix of a contiguous float64 (n, 3) layout array."""
    a = np.ascontiguousarray(np.asarray(a, dtype=np.float64))
    return hashlib.sha256(a.tobytes()).hexdigest()[:16]


def load_donor(n):
    """Return the protocol donor layout for ``n`` and its bookkeeping."""
    assert n in DEV or n in HOLDOUT or n in RESERVED
    subs = core.load_submission(BASELINE)
    a = np.asarray(subs[n], dtype=np.float64).copy()
    L0 = float(core.side(a[:, 0], a[:, 1], a[:, 2]))
    return a, dict(n=int(n), donor_sha256=layout_hash(a), L0=L0)


def shared_polish(x, y, t, paint=None):
    """Protocol postprocessing: fixed squeeze -> finalize -> official v20.

    Returns a JSON-friendly dict.  ``certified`` is True only when the
    unchanged official v20 literal-text metric accepted the final decimal rows
    and the certified side is strictly below the donor L0 supplied via
    ``L0`` in the returned record (the caller fills L0 in).
    """
    x = np.asarray(x, float)
    y = np.asarray(y, float)
    t = np.asarray(t, float)
    L_raw = float(core.side(x, y, t))
    t0 = time.time()
    with np.errstate(all='ignore'):
        S, sx, sy, st = squeeze(x, y, t, **POLISH_KW)
    L_polished = float(core.side(sx, sy, st))
    Lf, fx, fy, ft, fok = finalize(sx, sy, st, tol=FINALIZE_TOL)
    rec = dict(
        L_raw=L_raw,
        L_polished=L_polished,
        squeeze_elapsed_s=round(time.time() - t0, 3),
        finalize_ok=bool(fok),
        L_final=float(Lf) if fok else None,
        triage_ok=False,
        certified=False,
        L_certified=None,
        certify_reason=None,
        final_hash=None,
        polish_kw=dict(POLISH_KW),
    )
    if fok and np.isfinite(Lf):
        rec['triage_ok'] = bool(core.triage_ok(fx, fy, ft))
        ok, Lc, why = core.certify_arrays(fx, fy, ft)
        rec['certified'] = bool(ok)
        rec['L_certified'] = float(Lc) if ok else None
        rec['certify_reason'] = why
        if ok:
            rec['final_hash'] = layout_hash(np.stack([fx, fy, ft], axis=1))
            rec['_final_arr'] = np.stack([fx, fy, ft], axis=1)
    return rec


def jsonable(obj):
    """Recursively drop private ndarray values for JSON output."""
    if isinstance(obj, dict):
        return {k: jsonable(v) for k, v in obj.items() if not str(k).startswith('_')}
    if isinstance(obj, (list, tuple)):
        return [jsonable(v) for v in obj]
    if isinstance(obj, (np.floating,)):
        return float(obj)
    if isinstance(obj, (np.integer,)):
        return int(obj)
    if isinstance(obj, np.bool_):
        return bool(obj)
    return obj


def write_json(path, obj):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(jsonable(obj), indent=1, ensure_ascii=False) + '\n')
    return path


def classify(rec, L0):
    """Attach the protocol verdict fields to a record."""
    Lc = rec.get('L_certified')
    rec['L0'] = float(L0)
    rec['improved_certified'] = bool(rec.get('certified') and Lc is not None and Lc < L0 - 1e-9)
    if Lc is not None:
        rec['gain'] = float(L0 - Lc)
        rec['score_gain'] = float((L0 - Lc) / math.sqrt(rec['n']))
    else:
        rec['gain'] = 0.0
        rec['score_gain'] = 0.0
    return rec
