"""Numerical model for the V5 Invsqrt phase oracle.

Design: parity-normalize x to y in [2**21, 2**22); an 8-bit address is
(parity << 7) | top-7-bits-of-y, leaving a 14-bit residual r.  The phase
integer (turns * 2**40) is

    q(x) = A[address] - round(D[address]*r / 2**9) + round(C[address]*r**2 / 2**24)
    phase = (q << k) mod 2**40,      k = z // 2, parity = z & 1

where z = 21 - floor(log2 x) leading zeros.  A, D and C are per-address
Chebyshev quadratic coefficients of 2**40 * 2**(parity/2) / sqrt(y).
"""

from __future__ import annotations

import math

import numpy as np


WIDTH = 22
MAX_X = 3_133_452
TOP = 21
MANTISSA_BITS = 7
RESIDUAL_BITS = 14
PHASE_BITS = 40
SCALE = 1 << PHASE_BITS
SLOPE_BITS = 9
CURVATURE_BITS = 24
TABLE_SIZE = 1 << (MANTISSA_BITS + 1)

_HALF = 1 << (RESIDUAL_BITS - 1)
_NODES_R = _HALF + _HALF * np.array(
    [math.cos((2 * j + 1) * math.pi / 6) for j in range(3)])
_NODES_X = np.array([math.cos((2 * j + 1) * math.pi / 6) for j in range(3)])
_VANDERMONDE_INV = np.linalg.inv(
    np.vstack([np.ones(3), _NODES_X, _NODES_X * _NODES_X]).T)


def fit_coefficients(*, phase_bits: int = PHASE_BITS) -> dict[str, np.ndarray]:
    """Return integer ``A, D, C`` tables and their unquantized float values."""
    scale = 1 << phase_bits
    a_float = np.empty(TABLE_SIZE)
    b_float = np.empty(TABLE_SIZE)
    c_float = np.empty(TABLE_SIZE)
    for parity in (0, 1):
        factor = 2.0 ** (parity / 2)
        for mantissa in range(1 << MANTISSA_BITS):
            lo = (1 << TOP) + (mantissa << RESIDUAL_BITS)
            values = scale * factor / np.sqrt(lo + _NODES_R)
            p0, p1, p2 = _VANDERMONDE_INV @ values
            c2 = p2 / _HALF ** 2
            c1 = p1 / _HALF - 2 * p2 / _HALF
            c0 = p0 - p1 + p2
            index = (parity << MANTISSA_BITS) | mantissa
            a_float[index], b_float[index], c_float[index] = c0, c1, c2
    a_int = np.rint(a_float).astype(np.int64)
    d_int = np.rint(-b_float * (1 << SLOPE_BITS)).astype(np.int64)
    c_int = np.rint(c_float * (1 << CURVATURE_BITS)).astype(np.int64)
    return {
        'A': a_int, 'D': d_int, 'C': c_int,
        'a_float': a_float, 'b_float': b_float, 'c_float': c_float,
    }


MODEL = fit_coefficients()


def normalize(x: np.ndarray) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    """Return address, residual, exponent k, parity for integer x (1..MAX_X)."""
    x = np.asarray(x, dtype=np.int64)
    z = TOP - np.floor(np.log2(x.astype(np.float64))).astype(np.int64)
    parity = z & 1
    k = z >> 1
    y = x << z
    mantissa = (y >> RESIDUAL_BITS) & ((1 << MANTISSA_BITS) - 1)
    address = (parity << MANTISSA_BITS) | mantissa
    residual = y & ((1 << RESIDUAL_BITS) - 1)
    return address, residual, k, parity


def phase_integers(x: np.ndarray, model: dict | None = None) -> np.ndarray:
    """Return the approximate phase in turns scaled by 2**PHASE_BITS (mod 1)."""
    model = MODEL if model is None else model
    address, residual, k, _ = normalize(x)
    a = model['A'][address]
    d = model['D'][address]
    c = model['C'][address]
    slope = (d * residual + (1 << (SLOPE_BITS - 1))) >> SLOPE_BITS
    curvature = (c * residual * residual + (1 << (CURVATURE_BITS - 1))) >> CURVATURE_BITS
    q = a - slope + curvature
    return (q << k) % SCALE


def reference_phase_integers(x: np.ndarray) -> np.ndarray:
    """Nearest integer to 2**PHASE_BITS / sqrt(x), reduced modulo one turn."""
    values = SCALE / np.sqrt(np.asarray(x, dtype=np.float64))
    return np.rint(values).astype(np.int64) % SCALE


def classical_check(points: np.ndarray | None = None) -> dict:
    """Compare the model with the exact target over ``points`` (all legal x by default)."""
    x = np.arange(1, MAX_X + 1, dtype=np.int64) if points is None else np.asarray(points)
    phase = phase_integers(x)
    target = reference_phase_integers(x)
    diff = phase - target
    diff = np.where(diff >= SCALE // 2, diff - SCALE, diff)
    tolerance = SCALE * (2.0 ** -24) / np.sqrt(x.astype(np.float64))
    ratio = np.abs(diff) / tolerance
    worst = int(np.argmax(ratio))
    return {
        'count': int(len(x)),
        'max_ratio': float(ratio.max()),
        'worst_x': int(x[worst]),
        'passes': bool(ratio.max() < 1.0),
        'bits': PHASE_BITS,
        'address_bits': MANTISSA_BITS + 1,
        'residual_bits': RESIDUAL_BITS,
        'slope_bits': SLOPE_BITS,
        'curvature_bits': CURVATURE_BITS,
    }


if __name__ == '__main__':
    import json
    print(json.dumps(classical_check(), indent=2))
