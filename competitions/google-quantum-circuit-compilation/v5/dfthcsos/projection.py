"""Resource projections for the E1 shape, using the official cost model.

The ANGLE projection is the ordinary-QROM reference construction in the
official package: one circuit per batch of J words uses ``A - 2`` Toffoli-like
gates per pass on a worst-case table, plus ``n - 1`` unary-iteration ancillas
(n = ceil(log2 A)).  These are upper bounds; the actual table can only be
cheaper due to QROM early branching.  No circuits are built by E1.
"""

from __future__ import annotations

import math
from typing import Any

import numpy as np


def plain_qrom_projection(
    official: Any,
    *,
    rank_r: int,
    bases_b: int,
    ensemble_c: int,
    beta: int,
    batch_size: int,
    lambda_eff: float,
) -> dict:
    """Project Q/T/cost for an ordinary-QROM ANGLE family.

    Q_total uses the official shared-workspace formula; the ANGLE circuit width
    is the official reference-QROM width ``2*n - 1 + J*beta``.  The latter is
    checked against the 128-qubit limit, not included in Q_total separately
    because the official Q_total already combines it with the state-prep
    workspace as described in SCORING_README.md.
    """
    n_orbitals = 76
    h = official.verify.heuristic_costs(
        n_orbitals, rank_r, bases_b, ensemble_c, beta
    )
    addresses = n_orbitals + rank_r * bases_b
    num_batches = int(math.ceil(75 / batch_size))
    n = (addresses - 1).bit_length()
    angle_temp = max(0, n - 1)
    angle_persistent = batch_size * beta
    angle_qubits = n + angle_persistent + angle_temp
    angle_t = 2 * num_batches * (addresses - 2)  # worst-case ordinary QROM
    total_t = int(h["toffoli"] + angle_t)
    total_q = int(h["persistent_qubits"] + angle_persistent
                  + max(h["temporary_qubits"], angle_temp))
    result = {
        "addresses": addresses,
        "selection_qubits": n,
        "batch_size_J": batch_size,
        "num_batches_K": num_batches,
        "brot": beta,
        "angle_qubits": angle_qubits,
        "angle_within_128": angle_qubits <= 128,
        "angle_toffoli": int(angle_t),
        "heuristic_toffoli": int(h["toffoli"]),
        "heuristic_persistent_qubits": int(h["persistent_qubits"]),
        "heuristic_temporary_qubits": int(h["temporary_qubits"]),
        "T_total": total_t,
        "Q_total": total_q,
        "lambda_eff_assumed": float(lambda_eff),
        "cost": float(lambda_eff * total_t * total_q),
    }
    return result


def reference_qrom_measure(official: Any, *, addresses: int, beta: int, batch_size: int,
                           seed: int = 0) -> dict:
    """Measure the official reference ordinary-QROM width/Toffoli count.

    This builds one tiny synthetic family in memory (not a candidate circuit).
    It is an optional check that the analytic projection above matches the
    actual reference builder's qubit count and worst-case gate count.
    """
    import importlib.util
    path = (official.root / "verifiers" / "dfthcsos" / "example_submission"
            / "angle_k_reference_circuit.py")
    spec = importlib.util.spec_from_file_location("_v5_ref_qrom", path)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    rng = np.random.default_rng(seed)
    words = rng.integers(0, 1 << beta, size=(addresses, 75), dtype=np.int64)
    circuits = module.build_angle_k_family(words, beta, batch_size)
    static = [int(c.operation_statistics().num_toffoli_like) for c in circuits]
    widths = [int(c.num_qubits) for c in circuits]
    return {
        "num_circuits": len(circuits),
        "max_width": max(widths),
        "sum_static_toffoli_per_pass": sum(static),
        "two_pass_toffoli": 2 * sum(static),
        "seed": int(seed),
    }
