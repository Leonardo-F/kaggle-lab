"""Official VQCC task cost formulas and the geometric-mean overall score.

These are the same expressions used by the official verifiers; V5 uses them
only for budgets / candidate ranking.  The verifier receipt stays authoritative.
"""

from __future__ import annotations

import math

from v5.spec import REFERENCE_COSTS


def invsqrt_cost(qubits: int, toffoli: float, t_gates: float) -> float:
    if qubits <= 0 or toffoli < 0 or t_gates < 0:
        raise ValueError('invalid invsqrt resource counts')
    return qubits * (toffoli + t_gates / 4)


def dqi_repetition(epsilon_upper: float) -> float:
    if not 0 <= epsilon_upper < 1 / 16:
        raise ValueError('epsilon_upper must lie in [0, 1/16)')
    return math.log(2) / -math.log(0.5 + 2 * math.sqrt(epsilon_upper))


def dqi_cost(qubits: int, toffoli: float, epsilon_upper: float) -> float:
    if qubits <= 0 or toffoli < 0:
        raise ValueError('invalid DQI resource counts')
    return dqi_repetition(epsilon_upper) * qubits ** 2 * toffoli


def dfthcsos_lambda(e_gap: float, lam: float) -> float:
    if e_gap < 0 or lam <= 0 or 2 * lam < e_gap:
        raise ValueError('invalid lambda_eff inputs')
    return math.sqrt(e_gap * (2 * lam - e_gap))


def dfthcsos_cost(e_gap: float, lam: float, toffoli: float, qubits: int) -> float:
    if toffoli < 0 or qubits <= 0:
        raise ValueError('invalid DFTHCSOS resource counts')
    return dfthcsos_lambda(e_gap, lam) * toffoli * qubits


def overall_score(candidate: dict[str, float],
                  reference: dict[str, float] = REFERENCE_COSTS) -> float:
    required = {'invsqrt', 'dqi', 'dfthcsos'}
    if set(candidate) != required:
        raise ValueError(f'candidate must have exactly {sorted(required)}')
    return math.exp(sum(math.log(reference[key] / candidate[key])
                        for key in required) / 3)
