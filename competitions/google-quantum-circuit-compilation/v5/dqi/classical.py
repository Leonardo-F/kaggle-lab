"""Clean-room classical DQI Reed--Solomon decoder and preimage readout model.

Syndrome convention (official verifier):

    S_i = sum_j e_j * alpha^((i + 1) * j),   i = 0 .. n-1.

The official decoder must implement the phase

    (-1) ** sum_j popcount(e_j & M_j)

for every valid error word of weight <= l = n // 2.  This module computes the
error word with Berlekamp--Massey + Chien/Forney and validates the amortized
readout:

    P = Omega * (Lambda')^{-1}  (mod Lambda)

which satisfies P(alpha^{-j}) = e_j on every error position j.  After the
one-time precomputation the per-position readout needs only a root test and
linear evaluations.
"""

from __future__ import annotations

from .field import BinaryField
from .poly import (
    poly_derivative, poly_eval, poly_inverse_mod, poly_mod, poly_mul,
)


def bm_locator(sequence: list[int], field: BinaryField,
               counter: dict | None = None) -> tuple[list[int], int]:
    """Berlekamp--Massey on ``S_0 .. S_{n-1}``.

    Returns ``C`` (C[0] = 1, deg C = L) and ``L``.  ``C`` is the error
    locator in the variable z with roots at ``alpha^{-j}`` for error positions
    j.  The implementation follows the classical scalar recurrence directly;
    it is not intended to be a reversible circuit.
    """
    n = len(sequence)
    C = [0] * (n + 1)
    B = [0] * (n + 1)
    C[0] = 1
    B[0] = 1
    L = 0
    m = 1
    b = 1
    for t in range(n):
        d = sequence[t]
        for i in range(1, L + 1):
            if C[i]:
                d ^= field.mul(C[i], sequence[t - i])
                if counter is not None:
                    counter['bm_mul'] = counter.get('bm_mul', 0) + 1
        if d == 0:
            m += 1
            continue
        save = C[:]
        inverse_b = field.inv(b)
        coefficient = field.mul(d, inverse_b)
        if counter is not None:
            counter['bm_inv'] = counter.get('bm_inv', 0) + 1
        for i in range(0, n - m + 1):
            if B[i]:
                C[i + m] ^= field.mul(coefficient, B[i])
                if counter is not None:
                    counter['bm_mul'] = counter.get('bm_mul', 0) + 1
        if 2 * L <= t:
            L = t + 1 - L
            B = save
            b = d
            m = 1
        else:
            m += 1
    return C[:L + 1], L


def omega_from_locator(locator: list[int], sequence: list[int],
                       field: BinaryField) -> list[int]:
    """Omega = (Lambda * S) mod z^n."""
    product = poly_mul(locator, sequence, field)
    return product[:len(sequence)]


def chien_forney(locator: list[int], omega: list[int], m: int,
                 field: BinaryField) -> tuple[list[int], list[int]]:
    """Return error positions and values by scanning z = alpha^{-j}."""
    alpha = field.primitive
    order = field.order
    derivative = poly_derivative(locator)
    positions: list[int] = []
    values: list[int] = []
    for j in range(m):
        z = field.pow(alpha, (-j) % order)
        if poly_eval(locator, z, field) != 0:
            continue
        numerator = poly_eval(omega, z, field)
        denominator = poly_eval(derivative, z, field)
        # For a simple (valid) RS root the derivative is nonzero.
        value = field.mul(numerator, field.inv(denominator))
        positions.append(j)
        values.append(value)
    return positions, values


def preimage_polynomial(locator: list[int], omega: list[int],
                        field: BinaryField) -> list[int]:
    """P = Omega * (Lambda')^{-1} mod Lambda (zero-safe for deg Lambda = 0)."""
    locator = list(locator)
    if len(locator) <= 1:
        return [0]
    derivative = poly_derivative(locator)
    inverse_derivative = poly_inverse_mod(derivative, locator, field)
    product = poly_mul(omega, inverse_derivative, field)
    return poly_mod(product, locator, field)


def readout_phase(locator: list[int], preimage: list[int], masks: list[int],
                  m: int, field: BinaryField) -> int:
    """Evaluate the root-gated, mask-linear readout at all m field points."""
    alpha = field.primitive
    order = field.order
    phase = 0
    for j in range(m):
        z = field.pow(alpha, (-j) % order)
        if poly_eval(locator, z, field) != 0:
            continue
        value = poly_eval(preimage, z, field)
        phase ^= (value & int(masks[j])).bit_count() & 1
    return phase


def syndrome_from_error(error: dict[int, int], n: int,
                        field: BinaryField) -> list[int]:
    alpha = field.primitive
    order = field.order
    out = [0] * n
    for i in range(n):
        value = 0
        for position, error_value in error.items():
            value ^= field.mul(error_value,
                               field.pow(alpha, ((i + 1) * position) % order))
        out[i] = value
    return out


def phase_from_error(error: dict[int, int], masks: list[int]) -> int:
    phase = 0
    for position, error_value in error.items():
        phase ^= (int(error_value) & int(masks[position])).bit_count() & 1
    return phase


def decode_and_check(syndromes: list[int], masks: list[int], m: int,
                     field: BinaryField, *, counter: dict | None = None) -> dict:
    """Decode one shot and compare the preimage readout with direct decoding.

    Returns a JSON-friendly record.  ``exact`` requires:
      * Forney values reproduce the syndromes,
      * P evaluated at every Chien root equals the Forney value,
      * the root-gated/mask-linear readout equals the direct phase from the
        recovered error word.
    """
    locator, degree = bm_locator(syndromes, field, counter)
    omega = omega_from_locator(locator, syndromes, field)
    positions, values = chien_forney(locator, omega, m, field)
    error = dict(zip(positions, values))
    syndrome_ok = syndrome_from_error(error, len(syndromes), field) == list(syndromes)
    preimage = preimage_polynomial(locator, omega, field)
    preimage_values = [
        poly_eval(preimage, field.pow(field.primitive, (-j) % field.order), field)
        for j in positions
    ]
    preimage_ok = preimage_values == values
    phase_direct = phase_from_error(error, masks)
    phase_readout = readout_phase(locator, preimage, masks, m, field)
    return {
        'degree': degree,
        'positions': positions,
        'values': values,
        'syndrome_ok': syndrome_ok,
        'preimage_ok': preimage_ok,
        'phase_direct': phase_direct,
        'phase_readout': phase_readout,
        'phase_ok': phase_direct == phase_readout,
        'preimage_degree': max(0, len(preimage) - 1),
        'exact': bool(syndrome_ok and preimage_ok and
                      phase_direct == phase_readout),
    }
