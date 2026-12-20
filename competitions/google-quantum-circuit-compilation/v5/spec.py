"""Frozen official VQCC contract constants used by the V5 clean-room build.

The verifier files are the authority.  Their hashes are the ones recorded in the historical
docs/v3-validation.json (removed in M4; see Git history) so a V5 run can prove
it read the same official code that produced the historical receipts.
"""

from __future__ import annotations

import hashlib
import os
from pathlib import Path


VERIFIER_SHA256 = {
    'invsqrt': 'ddef520dec6b68d1cf0a6f328ddd36d79eb84570b9192cf3f7acaf073f06733a',
    'dqi': 'f14274bc0943fb9769ddb01131be6063191a15009fe1caf1d4bdd9fd25194e65',
    'dfthcsos': '0775be7a528922367caebe9e4d051d6199811f1aefeaa4b793eaaa4621b8ec9d',
}
VERIFIER_ENTRY = {
    'invsqrt': 'invsqrt/verify_submission_invsqrt.py',
    'dqi': 'dqi/verify_submission_dqi.py',
    'dfthcsos': 'dfthcsos/verify.py',
}

INVSQRT = {
    'width': 22,
    'max_x': 3_133_452,
    'shots_per_x': 64,
    'precision_bits': 24,
    'beta': 1,
}
DQI = {
    'm': 4095,
    'n': 70,
    'degree': 12,
    'r': 2016,
    'num_shots': 102_400,
    'batch_size': 256,
    'log2_delta': -128.0,
}
DFTHCSOS = {
    'N': 76,
    'eta': 113,
    'E_upper': -22140.27335,
    'lambda_floor': 49.0,
    'e_gap_floor': 3.914898,
    'error_1_threshold': 0.020,
    'error_2_threshold': 0.020,
    'angle_qubit_cap': 128,
}

# Historical docs/pilot.json local.reference_costs (removed in M4; Git history).
REFERENCE_COSTS = {
    'invsqrt': 2_076_774.233715282,
    'dqi': 24_439_463_583_672.93,
    'dfthcsos': 3_355_599_588.3155375,
}

# Historical overall scores used as gates.
V37_OVERALL = 6.432109817661555
V4_BEST_OVERALL = 7.341710432748212

# Default-budget receipt shot counts for the V5 candidates.
DEFAULT_SHOTS = {
    'invsqrt': 64 * 3_133_452,
    'dqi': 102_400,
    'dfthcsos': 64 * 3_976,
}


def official_root() -> Path:
    """Return the extracted official data root (``V5_OFFICIAL_ROOT`` or ``--data-root``)."""
    value = os.environ.get('V5_OFFICIAL_ROOT')
    if not value:
        raise RuntimeError('Set V5_OFFICIAL_ROOT to the extracted official data directory')
    root = Path(value).expanduser().resolve()
    if not (root / 'verifiers').is_dir():
        raise FileNotFoundError(f'No verifiers/ under {root}')
    return root


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with Path(path).open('rb') as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b''):
            digest.update(block)
    return digest.hexdigest()


def check_verifier_hashes(root: Path) -> dict[str, dict]:
    """Check the three official verifier entry files against the recorded hashes."""
    result = {}
    for task, relative in VERIFIER_ENTRY.items():
        path = root / 'verifiers' / relative
        actual = sha256(path) if path.is_file() else None
        result[task] = {
            'path': str(path), 'expected': VERIFIER_SHA256[task],
            'actual': actual, 'matches': actual == VERIFIER_SHA256[task],
        }
    return result
