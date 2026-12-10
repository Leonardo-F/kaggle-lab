"""Unconstrained PSD rank bound for the shifted two-electron tensor."""

import math
from pathlib import Path

import numpy as np
from scipy.linalg import eigvalsh

from algorithms.chemistry_research.factorization import pack_rank_target
from algorithms.submission import fingerprint
from .chemistry import official_module


def residual_bound(eigenvalues: np.ndarray, threshold: float) -> dict:
    """Best Frobenius residual attainable by each PSD matrix rank."""
    values = np.asarray(eigenvalues, dtype=float)
    if values.ndim != 1 or not len(values) or not np.isfinite(values).all():
        raise ValueError("Expected a nonempty vector of finite eigenvalues")
    if not math.isfinite(threshold) or threshold < 0:
        raise ValueError("Residual threshold must be finite and nonnegative")
    values = np.sort(values)[::-1]
    positive, negative = values[values > 0], values[values < 0]
    negative_squared = np.dot(negative, negative)
    residuals = np.sqrt(np.r_[np.cumsum(positive[::-1] ** 2)[::-1], 0.0] + negative_squared)
    satisfying = np.flatnonzero(residuals <= threshold)
    minimum = int(satisfying[0]) if satisfying.size else None
    ranks = {0, 128, 200, 256, 300, 350, 400, 405, 414, 512, 1024, 2080, len(positive)}
    if minimum is not None:
        ranks.update((minimum, max(0, minimum - 1)))
    return {
        "symmetric_dimension": len(values),
        "negative_eigenvalue_count": len(negative),
        "negative_spectrum_frobenius": float(np.sqrt(negative_squared)),
        "max_eigenvalue": float(values[0]),
        "min_eigenvalue": float(values[-1]),
        "threshold_mHa": 1000 * threshold,
        "minimum_unconstrained_psd_rank": minimum,
        "rank_vs_optimal_residual_mHa": {
            str(rank): float(1000 * residuals[min(rank, len(positive))])
            for rank in sorted(ranks) if rank <= len(values)
        },
    }


def spectrum(data_root: Path, threshold: float = 0.02) -> dict:
    """Load the original hash-checked Starter Kit and compute the relaxed PSD bound."""
    reference = official_module(data_root, "dfthcsos.scoreinfra.reference")
    official_math = official_module(data_root, "dfthcsos.scoreinfra.dfthc_math")
    path = reference.check_fcidump()
    data = reference.load_reference(path)
    orbitals = data["orbitals"]
    shifts = reference.load_fixed_shifts()
    shift = official_math.symmetric_from_lower(shifts["Hsym_lower"], orbitals)
    target = pack_rank_target(data["tei"], shift)
    del data
    if not np.allclose(target, target.T, atol=1e-10, rtol=0):
        raise ValueError("Shifted tensor does not define a symmetric matrix")
    eigenvalues = eigvalsh(target, overwrite_a=True, check_finite=False, driver="evd")
    return {
        "status": "unconstrained-psd-bound",
        "num_orbitals": orbitals,
        "fcidump_sha256": fingerprint(path),
        "fixed_shifts_sha256": fingerprint(reference.PACKAGED_FIXED_SHIFTS),
        "excludes": ["shared rank-one bases", "angle quantization", "one-electron residual", "circuit cost"],
        **residual_bound(eigenvalues, threshold),
    }
