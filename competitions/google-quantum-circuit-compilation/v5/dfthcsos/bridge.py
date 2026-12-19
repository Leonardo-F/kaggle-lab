"""Thin adapters over the frozen, unmodified official DFTHCSOS verifier.

This module only loads official reference integrals, fixed symmetry shifts,
official metric functions and official cost-model functions.  It never reads or
imports the legacy implementation.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
import sys
from typing import Any

import numpy as np

from v5.spec import DFTHCSOS, check_verifier_hashes, official_root


@dataclass(frozen=True)
class Official:
    """The official module objects and benchmark inputs used by E1."""

    root: Path
    verify: Any
    dfthc_math: Any
    reference: Any
    ref: dict[str, Any]
    S: np.ndarray
    beta_1: float
    energy_upper: float
    verifier_hashes: dict[str, dict]


def load_official() -> Official:
    """Import the official verifier's scoreinfra and load FCIDUMP + fixed shifts."""
    root = official_root()
    hashes = check_verifier_hashes(root)
    if not hashes["dfthcsos"]["matches"]:
        raise RuntimeError(f"official DFTHCSOS verifier hash mismatch: {hashes['dfthcsos']}")
    verifiers = root / "verifiers"
    if str(verifiers) not in sys.path:
        sys.path.insert(0, str(verifiers))
    import dfthcsos.verify as verify  # type: ignore[import-not-found]
    from dfthcsos.scoreinfra import dfthc_math, reference  # type: ignore[import-not-found]

    ref = reference.load_reference(reference.check_fcidump())
    fixed = reference.load_fixed_shifts()
    S = np.asarray(
        dfthc_math.symmetric_from_lower(fixed["Hsym_lower"], DFTHCSOS["N"]),
        dtype=np.float64,
    )
    beta_1 = float(fixed["H1_I"]) - 0.5 * float(np.trace(S))
    return Official(
        root=root,
        verify=verify,
        dfthc_math=dfthc_math,
        reference=reference,
        ref=ref,
        S=S,
        beta_1=beta_1,
        energy_upper=float(reference.UPPER_ENERGY),
        verifier_hashes=hashes,
    )


def load_sample_inputs(official: Official) -> Any:
    """Load the official starter-kit arrays only as a baseline/diagnostic."""
    path = official.root / "sample_submission" / "dfthcsos" / "submission.npz"
    return official.verify.load_inputs(path)


def threshold_summary(official: Official) -> dict[str, float]:
    """Official strict gates, copied from the unmodified verifier module."""
    return {
        "error_1_threshold": float(official.verify.ERROR_1_THRESHOLD),
        "error_2_threshold": float(official.verify.ERROR_2_THRESHOLD),
        "lambda_floor": float(official.verify.LAMBDA_FLOOR),
        "e_gap_floor": float(official.verify.E_GAP_FLOOR),
        "angle_qubit_cap": int(official.verify.QUBIT_CAP),
        "energy_upper": float(official.energy_upper),
    }
